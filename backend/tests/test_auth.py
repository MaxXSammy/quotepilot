from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.domain.roles import Role
from app.repositories.models import User, UserSession
from tests.conftest import create_user, log_in

EMAIL = "buyer@test.example"


def test_login_sets_protected_cookie_and_returns_csrf_token(client: TestClient) -> None:
    create_user(client, EMAIL, Role.BUYER)

    response = log_in(client, "  BUYER@test.example ")

    assert response.status_code == 200
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie
    assert "secure" in cookie
    assert "samesite=lax" in cookie
    assert response.json()["csrf_token"]
    assert response.json()["user"]["roles"] == ["buyer"]
    assert "password" not in response.text


def test_only_the_token_hash_is_stored(client: TestClient) -> None:
    create_user(client, EMAIL, Role.BUYER)
    log_in(client, EMAIL)

    with Session(client.app.state.engine) as db:
        stored = db.scalars(select(UserSession.token_hash)).one()

    assert stored != client.cookies["qp_session"]


def test_wrong_password_and_unknown_account_look_the_same(client: TestClient) -> None:
    create_user(client, EMAIL, Role.BUYER)

    wrong = log_in(client, EMAIL, "wrong-password-123")
    unknown = log_in(client, "nobody@test.example")

    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()
    assert "qp_session" not in client.cookies


def test_inactive_account_cannot_log_in_and_loses_its_session(client: TestClient) -> None:
    create_user(client, EMAIL, Role.BUYER)
    log_in(client, EMAIL)
    with Session(client.app.state.engine) as db:
        db.execute(update(User).values(active=False))
        db.commit()

    assert client.get("/api/auth/me").status_code == 401
    assert log_in(client, EMAIL).status_code == 401


def test_expired_session_is_rejected(client: TestClient) -> None:
    create_user(client, EMAIL, Role.BUYER)
    log_in(client, EMAIL)
    with Session(client.app.state.engine) as db:
        db.execute(update(UserSession).values(expires_at=datetime.now(UTC) - timedelta(seconds=1)))
        db.commit()

    assert client.get("/api/auth/me").status_code == 401


def test_logout_requires_the_csrf_token(client: TestClient) -> None:
    create_user(client, EMAIL, Role.BUYER)
    csrf = log_in(client, EMAIL).json()["csrf_token"]

    assert client.post("/api/auth/logout").status_code == 403
    assert client.post("/api/auth/logout", headers={"X-CSRF-Token": "wrong"}).status_code == 403
    assert client.get("/api/auth/me").status_code == 200

    assert client.post("/api/auth/logout", headers={"X-CSRF-Token": csrf}).status_code == 204
    assert client.get("/api/auth/me").status_code == 401


def test_logout_revokes_the_session_on_the_server(client: TestClient) -> None:
    create_user(client, EMAIL, Role.BUYER)
    csrf = log_in(client, EMAIL).json()["csrf_token"]
    stolen = client.cookies["qp_session"]
    client.post("/api/auth/logout", headers={"X-CSRF-Token": csrf})

    client.cookies.set("qp_session", stolen)

    assert client.get("/api/auth/me").status_code == 401


def test_new_login_replaces_the_previous_session(client: TestClient) -> None:
    create_user(client, EMAIL, Role.BUYER)
    log_in(client, EMAIL)
    log_in(client, EMAIL)

    with Session(client.app.state.engine) as db:
        assert len(db.scalars(select(UserSession)).all()) == 1


def test_cross_site_login_is_rejected(client: TestClient) -> None:
    create_user(client, EMAIL, Role.BUYER)
    body = {"email": EMAIL, "password": "correct-horse-battery"}

    foreign = client.post("/api/auth/login", json=body, headers={"Origin": "https://evil.example"})
    fetch = client.post("/api/auth/login", json=body, headers={"Sec-Fetch-Site": "cross-site"})
    own = client.post("/api/auth/login", json=body, headers={"Origin": "https://testserver"})

    assert foreign.status_code == fetch.status_code == 403
    assert own.status_code == 200


def test_form_encoded_login_is_not_accepted(client: TestClient) -> None:
    create_user(client, EMAIL, Role.BUYER)

    response = client.post(
        "/api/auth/login", data={"email": EMAIL, "password": "correct-horse-battery"}
    )

    assert response.status_code == 422
