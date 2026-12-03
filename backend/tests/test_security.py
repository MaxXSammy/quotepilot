"""Rules that must hold for every route and every source of values."""

import re
from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient

from app.services import quote_values
from tests.test_review import correction, demo_login, review, send

# Everything else needs a session.
PUBLIC = {
    ("get", "/api/health"),
    ("get", "/api/config"),
    ("post", "/api/auth/login"),
    ("post", "/api/auth/demo-login"),
}
CHANGING = {"post", "put", "patch", "delete"}


@pytest.fixture
def demo(make_client: Callable[..., TestClient]) -> TestClient:
    return make_client(demo_mode=True)


def routes(client: TestClient) -> list[tuple[str, str]]:
    paths = client.app.openapi()["paths"]  # type: ignore[attr-defined]
    return [(method, path) for path, methods in paths.items() for method in methods]


def call(client: TestClient, method: str, path: str) -> int:
    return client.request(method, re.sub(r"\{[^}]+\}", "1", path)).status_code


def test_every_other_route_needs_a_session(demo: TestClient) -> None:
    guarded = [route for route in routes(demo) if route not in PUBLIC]
    assert len(guarded) > 15

    answers = {route: call(demo, *route) for route in guarded}

    assert {route: code for route, code in answers.items() if code != 401} == {}


@pytest.mark.parametrize("persona", ["buyer", "lead", "admin"])
def test_every_change_needs_the_csrf_token(demo: TestClient, persona: str) -> None:
    demo_login(demo, persona)
    changing = [r for r in routes(demo) if r[0] in CHANGING and r not in PUBLIC]

    answers = {route: call(demo, *route) for route in changing}

    assert {route: code for route, code in answers.items() if code != 403} == {}


@pytest.mark.parametrize("text", ["1000000000.01", "9" * 30, "1E+30", "Infinity", "NaN", "-1"])
def test_amounts_outside_the_bounds_are_refused(text: str) -> None:
    with pytest.raises(ValueError):
        quote_values.money(text)


def test_a_huge_price_cannot_break_the_comparison(demo: TestClient) -> None:
    headers = demo_login(demo)
    current = review(demo, "Nordwerk Komponenten GmbH")

    response = send(demo, current, headers, correction(current, "price", "1E+30", position=2))

    assert response.status_code == 422  # type: ignore[attr-defined]
    assert demo.get("/api/tenders/1/comparison").status_code == 200
