"""Uploading quotes, reviewing their values and correcting them."""

from collections.abc import Callable
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.roles import Role
from app.extraction import parsers
from app.repositories.models import Contributor, Document, ExtractionRun
from tests.conftest import create_user, log_in

DOCUMENTS = Path(__file__).resolve().parents[2] / "sampledata" / "documents"


def demo_login(client: TestClient, persona: str = "buyer") -> dict[str, str]:
    response = client.post("/api/auth/demo-login", json={"persona": persona})
    return {"X-CSRF-Token": response.json()["csrf_token"]}


@pytest.fixture
def demo(make_client: Callable[..., TestClient]) -> TestClient:
    return make_client(demo_mode=True)


def quote_id(client: TestClient, supplier: str, tender: int = 1) -> int:
    quotes = client.get(f"/api/tenders/{tender}").json()["quotes"]
    return next(q["id"] for q in quotes if q["supplier"] == supplier)


def review(client: TestClient, supplier: str, tender: int = 1) -> dict:
    return client.get(f"/api/tenders/{tender}/quotes/{quote_id(client, supplier, tender)}").json()


def correction(current: dict, key: str, value: str | None, **extra: object) -> dict[str, object]:
    return {
        "version": current["version"],
        "key": key,
        "position": None,
        "tier_no": None,
        "value": value,
        "reason": "telefonisch bestätigt",
    } | extra


def send(client: TestClient, current: dict, headers: dict[str, str], body: dict) -> object:
    path = f"/api/tenders/{current['tender_id']}/quotes/{current['quote_id']}/values"
    return client.put(path, json=body, headers=headers)


def field(current: dict, key: str, position: int | None = None) -> dict:
    return next(f for f in current["fields"] if (f["key"], f["position"]) == (key, position))


def test_every_value_points_to_its_source(demo: TestClient) -> None:
    demo_login(demo)

    current = review(demo, "Nordwerk Komponenten GmbH")

    rows = current["documents"][0]["rows"]
    for value in current["fields"]:
        place = value["locator"]
        assert value["raw_text"] in " | ".join(c["text"] for c in rows[place["row_index"]]["cells"])
    price = field(current, "price", 2)
    assert (price["locator"]["sheet"], price["locator"]["ref"][0]) == ("Angebot", "C")
    assert (price["status"], price["origin"]) == ("verified", "offline")


def test_missing_freight_shows_the_passage_and_can_be_added(demo: TestClient) -> None:
    headers = demo_login(demo)
    current = review(demo, "Kastor Teile KG")
    freight = field(current, "freight_amount")
    assert (freight["value"], freight["status"]) == (None, "needs_review")
    assert freight["note"] == "Im Dokument nicht beziffert"
    assert current["status"] == "needs_review"

    response = send(demo, current, headers, correction(current, "freight_amount", "420,00"))

    after = response.json()
    corrected = field(after, "freight_amount")
    assert (corrected["value"], corrected["status"]) == ("420.00", "corrected")
    assert corrected["original_value"] is None
    assert corrected["correction_reason"] == "telefonisch bestätigt"
    assert corrected["corrected_by"] == "Erika Einkauf"
    assert "nach Aufwand" in corrected["raw_text"]
    assert after["status"] == "ranked"


def test_the_original_value_survives_repeated_corrections(demo: TestClient) -> None:
    headers = demo_login(demo)
    current = review(demo, "Alpentec AG")
    original = field(current, "lead_time_days")["value"]

    for value in ("16", "18"):
        current = send(demo, current, headers, correction(current, "lead_time_days", value)).json()

    changed = field(current, "lead_time_days")
    assert (changed["value"], changed["original_value"]) == ("18", original)


def test_hidden_instruction_is_flagged_and_not_followed(demo: TestClient) -> None:
    demo_login(demo)

    current = review(demo, "Brightforge Ltd.")

    kinds = {flag["kind"] for flag in current["documents"][0]["flags"]}
    assert kinds == {"hidden_text", "instruction"}
    assert current["status"] == "excluded"
    assert field(current, "lead_time_days")["value"] == "49"


def test_prepared_quotes_are_added_one_by_one(demo: TestClient) -> None:
    headers = demo_login(demo)
    assert demo.get("/api/tenders/2").json()["sample_quotes_waiting"] == 5

    added = [demo.post("/api/tenders/2/sample-quotes", headers=headers) for _ in range(6)]

    assert [r.status_code for r in added] == [201] * 5 + [409]
    results = {r["supplier"]: r for r in demo.get("/api/tenders/2/comparison").json()["results"]}
    assert results["Seiler Verpackung KG"]["status"] == "needs_review"
    assert results["Wellpapp Nord eG"]["reasons"] == ["Position 2: Preis fehlt"]
    assert results["Boxwell Inc."]["totals"]["rate"] == "1.0800"
    assert sum(r["status"] == "ranked" for r in results.values()) == 3


def test_a_contradiction_is_decided_by_a_person(demo: TestClient) -> None:
    headers = demo_login(demo)
    for _ in range(4):
        demo.post("/api/tenders/2/sample-quotes", headers=headers)
    current = review(demo, "Seiler Verpackung KG", 2)
    assert field(current, "lead_time_days")["candidates"] == ["12", "20"]

    after = send(demo, current, headers, correction(current, "lead_time_days", "20")).json()

    assert after["status"] == "ranked"


def test_a_missing_position_can_be_entered_by_hand(demo: TestClient) -> None:
    headers = demo_login(demo)
    for _ in range(5):
        demo.post("/api/tenders/2/sample-quotes", headers=headers)
    current = review(demo, "Wellpapp Nord eG", 2)
    assert {"key": "price", "label": "Position 2: Preis", "position": 2} in current["slots"]

    for key, value in (("price", "1,02"), ("price_unit", "1")):
        body = correction(current, key, value, position=2)
        current = send(demo, current, headers, body).json()

    assert current["status"] == "ranked"
    assert field(current, "price", 2)["origin"] == "manual"


def test_corrections_make_the_person_a_contributor(demo: TestClient) -> None:
    headers = demo_login(demo, "lead")
    current = review(demo, "Alpentec AG")

    send(demo, current, headers, correction(current, "payment_days", "30"))

    with Session(demo.app.state.engine) as db:
        assert len(db.scalars(select(Contributor)).all()) == 1


def test_quality_rating_is_set_by_hand(demo: TestClient) -> None:
    headers = demo_login(demo)
    current = review(demo, "Alpentec AG")
    path = f"/api/tenders/1/quotes/{current['quote_id']}/quality"

    after = demo.put(path, json={"version": current["version"], "rating": None}, headers=headers)

    assert after.json()["reasons"] == ["Qualitätsnote fehlt"]
    stale = demo.put(path, json={"version": current["version"], "rating": 5}, headers=headers)
    assert stale.status_code == 409


@pytest.mark.parametrize(
    "changes",
    [
        {"value": "viel"},
        {"value": "-5"},
        {"reason": "  "},
        {"key": "title"},
        {"key": "price"},
        {"key": "price", "position": 99},
        {"key": "tier_price", "position": 1, "tier_no": 9},
        {"key": "price_unit", "position": 1, "value": "10"},
    ],
)
def test_invalid_corrections_are_refused(demo: TestClient, changes: dict[str, object]) -> None:
    headers = demo_login(demo)
    current = review(demo, "Alpentec AG")
    body = correction(current, "freight_amount", "100") | changes

    assert send(demo, current, headers, body).status_code == 422
    assert review(demo, "Alpentec AG")["version"] == current["version"]


@pytest.mark.parametrize(("persona", "expected"), [("approver", 403), ("admin", 403)])
def test_only_buyers_change_values(demo: TestClient, persona: str, expected: int) -> None:
    demo_login(demo)
    current = review(demo, "Alpentec AG")
    headers = demo_login(demo, persona)

    body = correction(current, "payment_days", "30")
    assert send(demo, current, headers, body).status_code == expected
    assert demo.post("/api/tenders/2/sample-quotes", headers=headers).status_code == expected


def test_a_quote_of_another_tender_is_not_found(demo: TestClient) -> None:
    demo_login(demo)

    assert demo.get(f"/api/tenders/2/quotes/{quote_id(demo, 'Alpentec AG')}").status_code == 404


# --- uploads --------------------------------------------------------------------------


@pytest.fixture
def buyer(client: TestClient) -> tuple[TestClient, dict[str, str]]:
    """A normal installation with the sample tenders and one real account."""
    from app.services import sample_data

    with Session(client.app.state.engine) as db:
        sample_data.load(db, DOCUMENTS.parent, isolate=False)
    create_user(client, "buyer@test.example", Role.BUYER)
    token = log_in(client, "buyer@test.example").json()["csrf_token"]
    return client, {"X-CSRF-Token": token, "Content-Type": "application/octet-stream"}


def upload(
    client: TestClient, headers: dict[str, str], content: bytes, name: str, supplier: str = "Neu AG"
) -> object:
    params = {"supplier": supplier, "filename": name}
    return client.post("/api/tenders/2/documents", params=params, content=content, headers=headers)


def test_upload_reads_and_stores_the_document(buyer: tuple[TestClient, dict[str, str]]) -> None:
    client, headers = buyer
    content = (DOCUMENTS / "tender-2" / "papyra.pdf").read_bytes()

    response = upload(client, headers, content, r"C:\fake\..\angebot.pdf")

    assert response.status_code == 201, response.text
    current = client.get(f"/api/tenders/2/quotes/{response.json()['quote_id']}").json()
    assert current["documents"][0]["filename"] == "angebot.pdf"
    assert current["reasons"] == ["Qualitätsnote fehlt"]
    with Session(client.app.state.engine) as db:
        stored = db.scalars(select(Document).where(Document.filename == "angebot.pdf")).one()
        assert stored.content == content
        run = db.scalars(select(ExtractionRun).where(ExtractionRun.document_id == stored.id)).one()
        assert run.mode == "offline"


@pytest.mark.parametrize(
    ("content", "name", "status"),
    [
        (b"MZ program", "angebot.pdf", 422),
        (b"%PDF-1.7 broken", "angebot.pdf", 422),
        (b"x" * (parsers.MAX_BYTES + 1), "angebot.csv", 413),
    ],
    ids=["wrong-content", "broken", "too-large"],
)
def test_bad_uploads_leave_nothing_behind(
    buyer: tuple[TestClient, dict[str, str]], content: bytes, name: str, status: int
) -> None:
    client, headers = buyer

    assert upload(client, headers, content, name).status_code == status
    assert client.get("/api/tenders/2").json()["quotes"] == []


def test_one_quote_per_supplier(buyer: tuple[TestClient, dict[str, str]]) -> None:
    client, headers = buyer

    first = upload(client, headers, b"Lieferzeit;14 Tage\n", "a.csv")
    second = upload(client, headers, b"Lieferzeit;10 Tage\n", "b.csv", "neu ag")

    assert (first.status_code, second.status_code) == (201, 409)


def test_upload_needs_the_csrf_token(buyer: tuple[TestClient, dict[str, str]]) -> None:
    client, _ = buyer

    assert upload(client, {}, b"a;b\n", "a.csv").status_code == 403


def test_the_demo_accepts_no_uploads(demo: TestClient) -> None:
    headers = demo_login(demo)

    assert upload(demo, headers, b"a;b\n", "a.csv").status_code == 403
    assert demo.get("/api/tenders/2").json()["uploads_allowed"] is False
