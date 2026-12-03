from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.config import Settings
from app.domain.roles import Role
from app.main import create_app
from app.services import accounts

BACKEND = Path(__file__).resolve().parents[1]
PASSWORD = "correct-horse-battery"


def migrate(url: str) -> None:
    config = Config(BACKEND / "alembic.ini")
    config.set_main_option("sqlalchemy.url", url)
    command.upgrade(config, "head")


@pytest.fixture
def database_url(tmp_path: Path) -> str:
    url = f"sqlite:///{(tmp_path / 'test.db').as_posix()}"
    migrate(url)
    return url


@pytest.fixture
def make_client(database_url: str) -> Iterator[Callable[..., TestClient]]:
    clients: list[TestClient] = []

    def factory(**overrides: object) -> TestClient:
        overrides.setdefault("isolate_parser", False)
        settings = Settings(database_url=database_url, **overrides)  # type: ignore[arg-type]
        # HTTPS, because the session cookie is marked as Secure.
        client = TestClient(create_app(settings), base_url="https://testserver")
        client.__enter__()
        clients.append(client)
        return client

    yield factory
    for client in clients:
        client.__exit__(None, None, None)


@pytest.fixture
def client(make_client: Callable[..., TestClient]) -> TestClient:
    return make_client()


def create_user(client: TestClient, email: str, *roles: Role) -> int:
    with Session(client.app.state.engine) as db:  # type: ignore[attr-defined]
        user = accounts.create_user(
            db, email=email, display_name=email, password=PASSWORD, roles=roles
        )
        return user.id


def log_in(client: TestClient, email: str, password: str = PASSWORD):  # noqa: ANN201
    return client.post("/api/auth/login", json={"email": email, "password": password})
