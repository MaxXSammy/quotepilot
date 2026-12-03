"""The scheduled reset of the public demo and the limit for ordinary requests."""

import asyncio
from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.api.body_limit import MAX_REQUEST_BYTES
from app.config import Settings
from app.services import demo_reset
from tests.test_review import correction, demo_login, field, review, send

SUPPLIER = "Nordwerk Komponenten GmbH"


@pytest.fixture
def demo(make_client: Callable[..., TestClient]) -> TestClient:
    return make_client(demo_mode=True, demo_reset_hours=6)


def test_a_reset_restores_the_sample_data_and_ends_all_sessions(demo: TestClient) -> None:
    headers = demo_login(demo)
    current = review(demo, SUPPLIER)
    send(demo, current, headers, correction(current, "payment_days", "90"))
    assert field(review(demo, SUPPLIER), "payment_days")["status"] == "corrected"

    demo_reset.reset(demo.app.state.settings)  # type: ignore[attr-defined]

    assert demo.get("/api/tenders").status_code == 401
    demo_login(demo)
    assert field(review(demo, SUPPLIER), "payment_days")["status"] == "verified"
    assert demo.get("/api/tenders/1/audit").json() == []


def test_changes_survive_without_a_schedule(make_client: Callable[..., TestClient]) -> None:
    first = make_client(demo_mode=True)
    headers = demo_login(first)
    current = review(first, SUPPLIER)
    send(first, current, headers, correction(current, "payment_days", "90"))

    second = make_client(demo_mode=True)
    demo_login(second)

    assert field(review(second, SUPPLIER), "payment_days")["value"] == "90"


@pytest.mark.parametrize(
    "overrides",
    [
        {"demo_mode": False, "demo_reset_hours": 6},
        {"demo_mode": True, "demo_reset_hours": 6, "database_url": "sqlite://"},
        {"demo_mode": True, "demo_reset_hours": -1},
    ],
)
def test_a_reset_cannot_be_set_up_by_accident(overrides: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        Settings(**overrides)  # type: ignore[arg-type]


def test_the_schedule_goes_on_after_a_failed_reset() -> None:
    calls: list[int] = []

    async def run() -> None:
        done = asyncio.Event()
        loop = asyncio.get_running_loop()

        def action() -> None:
            calls.append(1)
            if len(calls) == 1:
                raise OSError("disk full")
            loop.call_soon_threadsafe(done.set)

        task = asyncio.create_task(demo_reset.repeat(0.01, action))
        await asyncio.wait_for(done.wait(), timeout=5)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(run())

    assert len(calls) >= 2


@pytest.mark.parametrize("chunked", [False, True])
def test_an_oversized_request_is_refused_before_it_is_read(demo: TestClient, chunked: bool) -> None:
    body = b'{"persona": "' + b"x" * MAX_REQUEST_BYTES + b'"}'

    response = demo.post(
        "/api/auth/demo-login",
        content=iter([body[:1000], body[1000:]]) if chunked else body,
        headers={"Content-Type": "application/json"},
    )

    assert response.status_code == 413
    assert "content-security-policy" in response.headers
