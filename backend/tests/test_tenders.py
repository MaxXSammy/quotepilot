import json
from collections.abc import Callable
from decimal import Decimal
from io import BytesIO
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.domain.roles import Role
from app.export.xlsx import safe_text
from app.repositories.models import FieldValue, FxRate, Quote, Supplier, Tender
from app.services import sample_data
from tests.conftest import create_user, log_in

SAMPLEDATA = Path(__file__).resolve().parents[2] / "sampledata"
GOLD = json.loads((SAMPLEDATA / "gold_tender_1.json").read_text(encoding="utf-8"))
KASTOR = "Kastor Teile KG"


@pytest.fixture
def demo(make_client: Callable[..., TestClient]) -> TestClient:
    return make_client(demo_mode=True)


def demo_login(client: TestClient, persona: str = "buyer") -> dict[str, str]:
    response = client.post("/api/auth/demo-login", json={"persona": persona})
    return {"X-CSRF-Token": response.json()["csrf_token"]}


def comparison(client: TestClient) -> dict:
    return client.get("/api/tenders/1/comparison").json()


def by_supplier(client: TestClient) -> dict[str, dict]:
    return {result["supplier"]: result for result in comparison(client)["results"]}


def set_field(client: TestClient, supplier: str, key: str, **changes: object) -> None:
    with Session(client.app.state.engine) as db:
        quote_id = db.scalar(select(Quote.id).join(Supplier).where(Supplier.name == supplier))
        db.execute(
            update(FieldValue)
            .where(FieldValue.quote_id == quote_id, FieldValue.key == key)
            .values(**changes)
        )
        db.commit()


def add_freight(client: TestClient, supplier: str, amount: str) -> None:
    headers = {"X-CSRF-Token": client.get("/api/auth/me").json()["csrf_token"]}
    quote_id = next(
        r["quote_id"] for r in comparison(client)["results"] if r["supplier"] == supplier
    )
    for key, value in (("freight_term", "amount"), ("freight_amount", amount)):
        body = {
            "version": client.get("/api/tenders/1").json()["version"],
            "key": key,
            "position": None,
            "tier_no": None,
            "value": value,
            "reason": "telefonisch bestätigt",
        }
        response = client.put(
            f"/api/tenders/1/quotes/{quote_id}/values", json=body, headers=headers
        )
        assert response.status_code == 200, response.text


def settings(version: int, **changes: object) -> dict[str, object]:
    return {
        "version": version,
        "skonto_enabled": True,
        "weights": {"price": 60, "lead_time": 20, "payment": 10, "quality": 10},
        "knockout": {"max_lead_days": 35, "min_quality": None, "require_iso9001": False},
    } | changes


def version(client: TestClient) -> int:
    # Admins may not read tenders; any number will do for their refused request.
    return client.get("/api/tenders/1").json().get("version", 1)


def money(value: str | None) -> Decimal | None:
    return None if value is None else Decimal(value)


def test_sample_tender_matches_the_gold_data(demo: TestClient) -> None:
    demo_login(demo)

    results = comparison(demo)["results"]

    assert [r["supplier"] for r in results] == [g["supplier"] for g in GOLD["ranking"]]
    for result, gold in zip(results, GOLD["ranking"], strict=True):
        totals = result["totals"] or {}
        assert result["status"] == gold["status"], gold["supplier"]
        assert money(result["score"]) == money(gold["score"]), gold["supplier"]
        assert money(totals.get("total_eur")) == money(gold["total_eur"]), gold["supplier"]
        assert money(totals.get("total_eur_without_skonto")) == money(gold["without_skonto"])


def test_traps_in_the_sample_data_are_reported(demo: TestClient) -> None:
    demo_login(demo)

    results = by_supplier(demo)

    assert any("Fracht fehlt" in reason for reason in results[KASTOR]["reasons"])
    assert results["Brightforge Ltd."]["reasons"] == ["Lieferzeit länger als 35 Tage"]
    assert results["Nordwerk Komponenten GmbH"]["lines"][0]["hints"][0]["min_qty"] == 1000
    assert results["Veltrin Metall GmbH"]["lines"][3]["excess"] == 600


def test_completing_the_missing_freight_changes_the_ranking_as_expected(demo: TestClient) -> None:
    demo_login(demo)
    add_freight(demo, KASTOR, "420.00")

    results = by_supplier(demo)

    expected = GOLD["with_kastor_freight_420"]
    assert {name: results[name]["score"] for name in expected["scores"]} == expected["scores"]
    assert results[KASTOR]["totals"]["total_eur"] == expected["total_eur"]
    assert results[KASTOR]["totals"]["total_eur_without_skonto"] == expected["without_skonto"]


@pytest.mark.parametrize(
    ("changes", "text"),
    [
        ({"status": "needs_review"}, "Fracht: Wert noch nicht geprüft"),
        ({"value": "ca. 280"}, "Fracht: Wert nicht lesbar"),
        ({"value": "-280"}, "Fracht: Wert nicht lesbar"),
    ],
)
def test_doubtful_values_block_the_total(
    demo: TestClient, changes: dict[str, str], text: str
) -> None:
    demo_login(demo)
    set_field(demo, "Nordwerk Komponenten GmbH", "freight_amount", **changes)

    result = by_supplier(demo)["Nordwerk Komponenten GmbH"]

    assert result["status"] == "needs_review"
    assert result["totals"] is None
    assert text in result["reasons"]


def test_unverified_lead_time_blocks_the_ranking_but_not_the_total(demo: TestClient) -> None:
    demo_login(demo)
    set_field(demo, "Alpentec AG", "lead_time_days", status="needs_review")

    result = by_supplier(demo)["Alpentec AG"]

    assert result["status"] == "needs_review"
    assert result["totals"]["total_eur"] == "8347.34"
    assert result["reasons"] == ["Lieferzeit: Wert noch nicht geprüft"]


def test_missing_exchange_rate_needs_review(demo: TestClient) -> None:
    demo_login(demo)
    with Session(demo.app.state.engine) as db:
        db.execute(delete(FxRate))
        db.commit()

    assert by_supplier(demo)["Alpentec AG"]["totals"] is None


def test_overview_counts_open_checks(demo: TestClient) -> None:
    demo_login(demo)

    summary, empty = demo.get("/api/tenders").json()
    assert empty["quote_count"] == 0

    assert (summary["quote_count"], summary["ranked_count"], summary["open_checks"]) == (5, 3, 1)


def test_sample_data_is_loaded_only_once(demo: TestClient) -> None:
    with Session(demo.app.state.engine) as db:
        assert sample_data.load(db, SAMPLEDATA, isolate=False) is False
        assert len(db.scalars(select(Tender)).all()) == 2


@pytest.mark.parametrize(
    ("persona", "read", "write"),
    [("buyer", 200, 200), ("approver", 200, 403), ("admin", 403, 403), ("lead", 200, 200)],
)
def test_rights_per_role(demo: TestClient, persona: str, read: int, write: int) -> None:
    headers = demo_login(demo, persona)

    for path in ("", "/1", "/1/comparison", "/1/export.xlsx"):
        assert demo.get(f"/api/tenders{path}").status_code == read, path
    body = settings(version(demo))
    response = demo.put("/api/tenders/1/settings", json=body, headers=headers)
    assert response.status_code == write


def test_changing_settings_needs_the_csrf_token(demo: TestClient) -> None:
    demo_login(demo)

    assert demo.put("/api/tenders/1/settings", json=settings(version(demo))).status_code == 403


def test_settings_change_the_result_and_the_version(demo: TestClient) -> None:
    headers = demo_login(demo)
    before = version(demo)

    response = demo.put(
        "/api/tenders/1/settings", json=settings(before, skonto_enabled=False), headers=headers
    )

    assert response.json()["version"] == before + 1
    assert by_supplier(demo)["Veltrin Metall GmbH"]["totals"]["total_eur"] == "8211.50"


def test_outdated_version_cannot_overwrite(demo: TestClient) -> None:
    headers = demo_login(demo)
    before = version(demo)
    demo.put(
        "/api/tenders/1/settings", json=settings(before, skonto_enabled=False), headers=headers
    )

    response = demo.put("/api/tenders/1/settings", json=settings(before), headers=headers)

    assert response.status_code == 409
    assert demo.get("/api/tenders/1").json()["skonto_enabled"] is False


@pytest.mark.parametrize(
    "changes",
    [
        {"weights": {"price": 60, "lead_time": 20, "payment": 10, "quality": 11}},
        {"weights": {"price": 110, "lead_time": -10, "payment": 0, "quality": 0}},
        {"knockout": {"max_lead_days": 0, "min_quality": None, "require_iso9001": False}},
        {"title": "not editable here"},
    ],
)
def test_invalid_settings_are_refused(demo: TestClient, changes: dict[str, object]) -> None:
    headers = demo_login(demo)

    response = demo.put(
        "/api/tenders/1/settings", json=settings(version(demo), **changes), headers=headers
    )

    assert response.status_code == 422


def test_unknown_tender(client: TestClient) -> None:
    create_user(client, "buyer@test.example", Role.BUYER)
    log_in(client, "buyer@test.example")

    assert client.get("/api/tenders").json() == []
    assert client.get("/api/tenders/99/comparison").status_code == 404


def test_export_keeps_numbers_as_numbers(demo: TestClient) -> None:
    demo_login(demo)

    response = demo.get("/api/tenders/1/export.xlsx")

    assert "attachment" in response.headers["content-disposition"]
    sheet = load_workbook(BytesIO(response.content))["Vergleich"]
    rows = {row[1].value: row for row in sheet.iter_rows() if len(row) > 4}
    assert rows["Alpentec AG"][4].data_type == "n"
    assert rows["Alpentec AG"][4].value == pytest.approx(8347.34)
    assert rows["Alpentec AG"][3].value == pytest.approx(97.25)
    assert rows[KASTOR][4].value is None


@pytest.mark.parametrize("start", ["=", "+", "-", "@", "\t", "\n"])
def test_export_never_contains_a_formula_from_text(demo: TestClient, start: str) -> None:
    demo_login(demo)
    name = f'{start}HYPERLINK("http://attacker.example")'
    with Session(demo.app.state.engine) as db:
        db.execute(update(Supplier).where(Supplier.name == KASTOR).values(name=name))
        db.commit()

    workbook = load_workbook(BytesIO(demo.get("/api/tenders/1/export.xlsx").content))

    cells = [cell for sheet in workbook for row in sheet.iter_rows() for cell in row]
    assert not [cell for cell in cells if cell.data_type == "f"]
    hostile = [str(c.value) for c in cells if "attacker.example" in str(c.value)]
    assert hostile
    assert all(value.startswith("'") for value in hostile)


def test_harmless_text_stays_unchanged() -> None:
    assert safe_text("Alpentec AG") == "Alpentec AG"
    assert safe_text("\r=1") == "'\r=1"
