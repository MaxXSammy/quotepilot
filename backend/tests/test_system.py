from collections.abc import Callable
from pathlib import Path

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.domain.roles import Role
from app.repositories.database import Base, make_engine
from app.services import accounts


def test_health_and_security_headers(client: TestClient) -> None:
    response = client.get("/api/health")

    assert response.json() == {"status": "ok"}
    assert "default-src 'self'" in response.headers["content-security-policy"]
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["cache-control"] == "no-store"


def test_migrations_match_the_models(database_url: str) -> None:
    engine = make_engine(database_url)
    with engine.connect() as connection:
        differences = compare_metadata(MigrationContext.configure(connection), Base.metadata)
    engine.dispose()

    assert differences == []


def test_frontend_is_served_without_leaving_its_folder(
    make_client: Callable[..., TestClient], tmp_path: Path
) -> None:
    static = tmp_path / "static"
    static.mkdir()
    (static / "index.html").write_text("<title>app</title>", encoding="utf-8")
    (tmp_path / "secret.txt").write_text("secret", encoding="utf-8")
    client = make_client(static_dir=static)

    assert "app" in client.get("/vergleich").text
    assert "secret" not in client.get("/%2e%2e/secret.txt").text
    assert "secret" not in client.get("/..%2fsecret.txt").text
    assert client.get("/api/unknown").status_code == 404


@pytest.mark.parametrize(
    ("email", "password", "roles"),
    [
        ("no-address", "long-enough-password", [Role.BUYER]),
        ("a@test.example", "short", [Role.BUYER]),
        ("a@test.example", "long-enough-password", []),
    ],
)
def test_invalid_accounts_are_refused(
    client: TestClient, email: str, password: str, roles: list[Role]
) -> None:
    with Session(client.app.state.engine) as db, pytest.raises(accounts.AccountError):
        accounts.create_user(db, email=email, display_name="x", password=password, roles=roles)


def test_email_is_unique_regardless_of_case(client: TestClient) -> None:
    with Session(client.app.state.engine) as db:
        accounts.create_user(
            db,
            email="a@test.example",
            display_name="A",
            password="long-enough-password",
            roles=[Role.BUYER],
        )
        with pytest.raises(accounts.AccountError):
            accounts.create_user(
                db,
                email="A@Test.example",
                display_name="B",
                password="long-enough-password",
                roles=[Role.BUYER],
            )
