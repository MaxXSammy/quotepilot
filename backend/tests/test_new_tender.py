from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.domain.roles import Role
from app.repositories import tenders as repository
from tests.conftest import create_user, log_in

BODY = {
    "title": "Eigene Ausschreibung",
    "skonto_enabled": True,
    "weights": {"price": 70, "lead_time": 30, "payment": 0, "quality": 0},
    "knockout": {"max_lead_days": None, "min_quality": None, "require_iso9001": False},
    "positions": [{"article": "Dichtung DR-45", "quantity": 100, "unit": "Stk"}],
    "fx_rates": [{"currency": "CHF", "rate": "0.94", "rate_date": "2026-12-01"}],
}

OFFER = b"Position;Artikel;Preis;Preiseinheit;Mindestmenge\n1;Dichtung DR-45;2,50;1;\n"


def sign_in(client: TestClient, email: str) -> dict[str, str]:
    return {"X-CSRF-Token": log_in(client, email).json()["csrf_token"]}


@pytest.fixture
def buyer(client: TestClient) -> dict[str, str]:
    create_user(client, "buyer@test.example", Role.BUYER, Role.APPROVER)
    return sign_in(client, "buyer@test.example")


def test_buyer_creates_a_tender_and_adds_a_quote(client: TestClient, buyer) -> None:
    response = client.post("/api/tenders", json=BODY, headers=buyer)
    assert response.status_code == 201, response.text
    tender = response.json()
    assert tender["sample"] is False
    assert tender["uploads_allowed"] is True
    assert tender["positions"] == [
        {"number": 1, "article": "Dichtung DR-45", "quantity": 100, "unit": "Stk"}
    ]
    assert tender["fx_rates"][0]["rate"] == "0.94"

    added = client.post(
        f"/api/tenders/{tender['id']}/documents",
        params={"supplier": "Muster GmbH", "filename": "angebot.csv"},
        content=OFFER,
        headers={**buyer, "Content-Type": "application/octet-stream"},
    )
    assert added.status_code == 201, added.text

    log = client.get(f"/api/tenders/{tender['id']}/audit").json()
    assert [entry["label"] for entry in log] == ["Angebot hinzugefügt", "Ausschreibung angelegt"]


def test_creating_counts_as_taking_part(client: TestClient, buyer) -> None:
    tender = client.post("/api/tenders", json=BODY, headers=buyer).json()
    decision = client.get(f"/api/tenders/{tender['id']}/decision").json()
    # The same person holds the approver role and still is a contributor.
    with Session(client.app.state.engine) as db:  # type: ignore[attr-defined]
        assert repository.is_contributor(db, tender["id"], 1)
    assert decision["decision"] is None


def test_approvers_may_not_create(client: TestClient) -> None:
    create_user(client, "approver@test.example", Role.APPROVER)
    headers = sign_in(client, "approver@test.example")
    assert client.post("/api/tenders", json=BODY, headers=headers).status_code == 403


def test_the_demo_does_not_accept_new_tenders(make_client: Callable[..., TestClient]) -> None:
    demo = make_client(demo_mode=True)
    token = demo.post("/api/auth/demo-login", json={"persona": "buyer"}).json()["csrf_token"]
    response = demo.post("/api/tenders", json=BODY, headers={"X-CSRF-Token": token})
    assert response.status_code == 403
    assert "Demo" in response.json()["detail"]


@pytest.mark.parametrize(
    "change",
    [
        {"title": "  "},
        {"title": "Zeile\numbruch"},
        {"positions": []},
        {"positions": BODY["positions"] * 2},
        {"positions": [{"article": "Teil", "quantity": 0, "unit": "Stk"}]},
        {"weights": {"price": 70, "lead_time": 20, "payment": 0, "quality": 0}},
        {"fx_rates": [{"currency": "EUR", "rate": "1", "rate_date": "2026-12-01"}]},
        {"fx_rates": [{"currency": "CHF", "rate": "0", "rate_date": "2026-12-01"}]},
        {"fx_rates": BODY["fx_rates"] * 2},
    ],
)
def test_rejects_unusable_input(client: TestClient, buyer, change: dict) -> None:
    response = client.post("/api/tenders", json={**BODY, **change}, headers=buyer)
    assert response.status_code == 422
    assert client.get("/api/tenders").json() == []


def test_weights_can_be_tried_without_saving(make_client: Callable[..., TestClient]) -> None:
    demo = make_client(demo_mode=True)
    demo.post("/api/auth/demo-login", json={"persona": "approver"})
    url = "/api/tenders/1/comparison"
    stored = demo.get(url).json()

    tried = demo.get(url, params={"price": 100, "lead_time": 0, "payment": 0, "quality": 0}).json()

    assert tried["weights"]["price"] == 100
    ranked = [r for r in tried["results"] if r["status"] == "ranked"]
    cheapest = min(ranked, key=lambda r: float(r["totals"]["total_eur"]))
    assert ranked[0]["supplier"] == cheapest["supplier"] != stored["results"][0]["supplier"]
    assert demo.get(url).json() == stored


@pytest.mark.parametrize(
    "weights",
    [{"price": 100}, {"price": 50, "lead_time": 0, "payment": 0, "quality": 0}],
)
def test_preview_needs_four_weights_adding_to_100(
    make_client: Callable[..., TestClient], weights: dict
) -> None:
    demo = make_client(demo_mode=True)
    demo.post("/api/auth/demo-login", json={"persona": "buyer"})
    assert demo.get("/api/tenders/1/comparison", params=weights).status_code == 422
