from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.domain.roles import Role
from app.repositories.models import UserRole
from tests.conftest import create_user, log_in

# Routes that work without a session. Every other API route must demand one.
PUBLIC = {
    ("GET", "/api/health"),
    ("GET", "/api/config"),
    ("POST", "/api/auth/login"),
    ("POST", "/api/auth/demo-login"),
}


def test_every_other_route_requires_a_session(client: TestClient) -> None:
    schema = client.get("/api/openapi.json").json()
    routes = {(method.upper(), path) for path, item in schema["paths"].items() for method in item}
    protected = routes - PUBLIC

    assert protected
    for method, path in protected:
        assert client.request(method, path).status_code == 401, f"{method} {path}"


@pytest.mark.parametrize(
    ("roles", "expected"),
    [
        ((Role.BUYER,), 403),
        ((Role.APPROVER,), 403),
        ((Role.BUYER, Role.APPROVER), 403),
        ((Role.ADMIN,), 200),
        ((Role.BUYER, Role.ADMIN), 200),
    ],
)
def test_only_admins_list_users(client: TestClient, roles: tuple[Role, ...], expected: int) -> None:
    create_user(client, "someone@test.example", *roles)
    log_in(client, "someone@test.example")

    response = client.get("/api/users")

    assert response.status_code == expected
    assert "password" not in response.text


def test_removed_role_takes_effect_immediately(client: TestClient) -> None:
    create_user(client, "admin@test.example", Role.ADMIN, Role.BUYER)
    log_in(client, "admin@test.example")
    with Session(client.app.state.engine) as db:
        db.execute(delete(UserRole).where(UserRole.role == Role.ADMIN.value))
        db.commit()

    assert client.get("/api/users").status_code == 403


def test_demo_login_does_not_exist_outside_demo_mode(client: TestClient) -> None:
    response = client.post("/api/auth/demo-login", json={"persona": "admin"})

    assert response.status_code == 404
    assert client.get("/api/config").json()["demo_mode"] is False


@pytest.mark.parametrize(
    ("persona", "roles"),
    [
        ("buyer", ["buyer"]),
        ("approver", ["approver"]),
        ("admin", ["admin"]),
        ("lead", ["approver", "buyer"]),
    ],
)
def test_demo_login_per_persona(
    make_client: Callable[..., TestClient], persona: str, roles: list[str]
) -> None:
    client = make_client(demo_mode=True)

    response = client.post("/api/auth/demo-login", json={"persona": persona})

    assert response.status_code == 200
    assert response.json()["user"]["roles"] == roles


def test_demo_accounts_disappear_from_demo_login_when_mode_is_off(
    make_client: Callable[..., TestClient],
) -> None:
    make_client(demo_mode=True)
    normal = make_client(demo_mode=False)

    response = normal.post("/api/auth/demo-login", json={"persona": "admin"})

    assert response.status_code == 404
