from collections.abc import Callable

from fastapi.testclient import TestClient

from app.domain.roles import Role
from app.security.rate_limit import SlidingWindowLimiter
from tests.conftest import create_user, log_in

EMAIL = "buyer@test.example"


def test_account_is_blocked_after_too_many_failures(client: TestClient) -> None:
    create_user(client, EMAIL, Role.BUYER)
    for _ in range(5):
        assert log_in(client, EMAIL, "wrong-password-123").status_code == 401

    blocked = log_in(client, EMAIL)

    assert blocked.status_code == 429
    assert int(blocked.headers["retry-after"]) > 0


def test_successful_login_resets_the_account_counter(client: TestClient) -> None:
    create_user(client, EMAIL, Role.BUYER)
    for _ in range(3):
        for _ in range(4):
            log_in(client, EMAIL, "wrong-password-123")
        assert log_in(client, EMAIL).status_code == 200


def test_one_address_cannot_try_many_accounts(make_client: Callable[..., TestClient]) -> None:
    client = make_client(login_attempts_per_ip=3)
    for number in range(3):
        assert log_in(client, f"user{number}@test.example").status_code == 401

    assert log_in(client, "another@test.example").status_code == 429


def test_window_slides() -> None:
    now = [0.0]
    limiter = SlidingWindowLimiter(60, clock=lambda: now[0])
    assert limiter.try_acquire({"a": 2}) == 0
    now[0] = 30
    assert limiter.try_acquire({"a": 2}) == 0
    assert limiter.try_acquire({"a": 2}) == 31

    now[0] = 61
    assert limiter.try_acquire({"a": 2}) == 0


def test_rejected_attempts_do_not_count_against_other_keys() -> None:
    limiter = SlidingWindowLimiter(60, clock=lambda: 0.0)
    assert limiter.try_acquire({"account": 1, "ip": 2}) == 0
    assert limiter.try_acquire({"account": 1, "ip": 2}) > 0

    assert limiter.try_acquire({"other": 1, "ip": 2}) == 0
