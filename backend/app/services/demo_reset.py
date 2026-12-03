"""Put the public demo back into its starting state.

This replaces the whole database, the audit log included. The settings only allow it in
demo mode and only if an interval was set on purpose.
"""

import asyncio
import logging
import sqlite3
from collections.abc import Callable
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from alembic import command
from alembic.config import Config
from sqlalchemy import make_url
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.config import Settings
from app.repositories.database import make_engine
from app.services import sample_data
from app.services.demo import ensure_demo_users

MIGRATIONS = Path(__file__).resolve().parents[2] / "migrations"
log = logging.getLogger("uvicorn.error")


def _build(url: str, settings: Settings) -> None:
    config = Config()
    config.set_main_option("script_location", MIGRATIONS.as_posix())
    config.set_main_option("sqlalchemy.url", url)
    command.upgrade(config, "head")
    engine = make_engine(url)
    try:
        with Session(engine) as db:
            ensure_demo_users(db)
            sample_data.load(db, settings.sample_data_dir, isolate=settings.isolate_parser)
    finally:
        engine.dispose()


def reset(settings: Settings) -> None:
    """Build a fresh database aside, then copy it over the live one in a single step.

    Open connections stay valid, and readers see either the old state or the new one.
    """
    live = make_url(settings.database_url).database
    if not live:
        raise ValueError("a reset needs a database file")
    Path(live).parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory() as directory:
        fresh = Path(directory) / "fresh.db"
        _build(f"sqlite:///{fresh.as_posix()}", settings)
        with (
            closing(sqlite3.connect(fresh)) as source,
            closing(sqlite3.connect(live, timeout=30)) as target,
        ):
            source.backup(target)


async def repeat(seconds: float, action: Callable[[], None]) -> None:
    while True:
        await asyncio.sleep(seconds)
        try:
            await run_in_threadpool(action)
            log.info("demo data reset")
        except Exception:
            # The demo keeps running on the old data; the next interval tries again.
            log.exception("demo reset failed")
