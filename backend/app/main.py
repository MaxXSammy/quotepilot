import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from functools import partial

from fastapi import APIRouter, FastAPI
from sqlalchemy.orm import Session

from app.api import auth, decisions, review, system, tenders, users
from app.api.body_limit import BodyLimit
from app.api.frontend import serve_frontend
from app.api.middleware import protect
from app.config import Settings
from app.repositories.database import make_engine
from app.security.rate_limit import SlidingWindowLimiter
from app.services import demo_reset, sample_data
from app.services.demo import ensure_demo_users


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        resets: asyncio.Task[None] | None = None
        if settings.demo_reset_hours:
            reset = partial(demo_reset.reset, settings)
            reset()
            resets = asyncio.create_task(demo_reset.repeat(settings.demo_reset_hours * 3600, reset))
        elif settings.demo_mode:
            with Session(app.state.engine) as db:
                ensure_demo_users(db)
                sample_data.load(db, settings.sample_data_dir, isolate=settings.isolate_parser)
        yield
        if resets:
            resets.cancel()
            with suppress(asyncio.CancelledError):
                await resets
        app.state.engine.dispose()

    app = FastAPI(
        title="QuotePilot API",
        version="0.1.0",
        lifespan=lifespan,
        # The interactive docs load scripts from a CDN, which the CSP forbids.
        docs_url=None,
        redoc_url=None,
        openapi_url="/api/openapi.json",
    )
    app.state.settings = settings
    app.state.engine = make_engine(settings.database_url)
    app.state.login_limiter = SlidingWindowLimiter(settings.login_window_seconds)
    # Added first, so that the security headers also reach its refusals.
    app.add_middleware(BodyLimit)
    app.middleware("http")(protect)

    api = APIRouter(prefix="/api")
    for router in (
        system.router,
        auth.router,
        users.router,
        tenders.router,
        review.router,
        decisions.router,
    ):
        api.include_router(router)
    app.include_router(api)

    if settings.static_dir is not None:
        serve_frontend(app, settings.static_dir)
    return app
