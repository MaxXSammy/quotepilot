"""Decision and approval through the API: rights, forbidden steps, locks, log and exports."""

from collections.abc import Callable
from decimal import Decimal
from io import BytesIO

import pdfplumber
import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy import text, update
from sqlalchemy.exc import DatabaseError
from sqlalchemy.orm import Session

from app.repositories.models import FxRate

ALPENTEC = "Alpentec AG"
NORDWERK = "Nordwerk Komponenten GmbH"
KASTOR = "Kastor Teile KG"
BRIGHTFORGE = "Brightforge Ltd."
SUPPLIERS = [ALPENTEC, NORDWERK, "Veltrin Metall GmbH", KASTOR, BRIGHTFORGE]
BASE = "/api/tenders/1"


@pytest.fixture
def demo(make_client: Callable[..., TestClient]) -> TestClient:
    return make_client(demo_mode=True)


def login(client: TestClient, persona: str) -> None:
    response = client.post("/api/auth/demo-login", json={"persona": persona})
    client.headers["X-CSRF-Token"] = response.json()["csrf_token"]


def quote_id(client: TestClient, supplier: str, base: str = BASE) -> int:
    results = client.get(f"{base}/comparison").json()["results"]
    return next(r["quote_id"] for r in results if r["supplier"] == supplier)


def state(client: TestClient, base: str = BASE) -> dict:
    return client.get(f"{base}/decision").json()


def save(client: TestClient, supplier: str = ALPENTEC, base: str = BASE, **changes: object):  # noqa: ANN201
    current = state(client, base)["decision"]
    body = {
        "quote_id": quote_id(client, supplier, base),
        "justification": "Bestes Verhältnis aus Kosten und Lieferzeit.",
        "risks": "",
        "assumptions": "",
        "version": None if current is None else current["version"],
        **changes,
    }
    return client.put(f"{base}/decision", json=body)


def act(client: TestClient, action: str, base: str = BASE, **changes: object):  # noqa: ANN201
    current = state(client, base)
    body = {
        "action": action,
        "version": current["decision"]["version"],
        "tender_version": current["tender_version"],
        "comment": "",
        **changes,
    }
    return client.post(f"{base}/decision/actions", json=body)


def submitted(client: TestClient, persona: str = "buyer", supplier: str = ALPENTEC) -> None:
    login(client, persona)
    assert save(client, supplier).status_code == 200
    assert act(client, "submit").status_code == 200


def correct_freight(client: TestClient, base: str = BASE):  # noqa: ANN201
    return client.put(
        f"{base}/quotes/{quote_id(client, KASTOR)}/values",
        json={
            "version": client.get(base).json()["version"],
            "key": "freight_amount",
            "position": None,
            "tier_no": None,
            "value": "420,00",
            "reason": "Telefonisch bestätigt",
        },
    )


def settings(client: TestClient, **changes: object):  # noqa: ANN201
    tender = client.get(BASE).json()
    body = {key: tender[key] for key in ("version", "skonto_enabled", "weights", "knockout")}
    return client.put(f"{BASE}/settings", json={**body, **changes})


def log(client: TestClient) -> list[dict]:
    return client.get(f"{BASE}/audit").json()


# --- the way through ------------------------------------------------------------------


def test_a_decision_is_submitted_and_approved_by_a_second_person(demo: TestClient) -> None:
    submitted(demo)
    waiting = state(demo)
    assert waiting["decision"]["status"] == "submitted"
    assert waiting["frozen"] and not waiting["can_edit"]
    assert waiting["actions"] == ["withdraw"]

    login(demo, "approver")
    assert state(demo)["actions"] == ["approve", "reject"]
    done = act(demo, "approve", comment="Passt.").json()

    assert done["decision"]["status"] == "approved"
    assert done["actions"] == []
    assert [event["label"] for event in done["history"]] == [
        "Entscheidung angelegt",
        "Zur Freigabe eingereicht",
        "Freigegeben",
    ]
    assert done["history"][-1] == {
        **done["history"][-1],
        "user": "Frank Freigabe",
        "comment": "Passt.",
    }
    assert demo.get("/api/tenders").json()[0]["decision_status"] == "approved"


def test_open_checks_may_remain_but_are_named(demo: TestClient) -> None:
    submitted(demo, supplier=NORDWERK)

    findings = " ".join(state(demo)["snapshot"]["findings"])

    assert "Gewählt ist Rang 2. Rang 1 ist Alpentec AG" in findings
    assert f"{KASTOR} ist nicht bewertet, Prüfung offen" in findings
    assert f"{BRIGHTFORGE} wäre günstiger (7.283,00 EUR), ist aber ausgeschlossen" in findings
    assert f"Das Dokument von {BRIGHTFORGE} enthält verdächtigen Inhalt" in findings


@pytest.mark.parametrize("supplier", [KASTOR, BRIGHTFORGE])
def test_only_ranked_quotes_can_be_chosen(demo: TestClient, supplier: str) -> None:
    login(demo, "buyer")
    assert supplier not in [c["supplier"] for c in state(demo)["choices"]]

    response = save(demo, supplier)

    assert response.status_code == 422
    assert "nicht bewertet" in response.json()["detail"]
    assert state(demo)["decision"] is None


def test_a_justification_is_required(demo: TestClient) -> None:
    login(demo, "buyer")
    assert save(demo, justification="  kurz   ").status_code == 422
    assert save(demo, quote_id=9999).status_code == 422


def test_a_quote_that_stopped_being_ranked_cannot_be_submitted(demo: TestClient) -> None:
    login(demo, "buyer")
    save(demo)
    knockout = {"max_lead_days": 10, "min_quality": None, "require_iso9001": False}
    assert settings(demo, knockout=knockout).status_code == 200

    response = act(demo, "submit")

    assert response.status_code == 422
    assert state(demo)["decision"]["status"] == "draft"


# --- rights and forbidden steps -------------------------------------------------------


def test_roles_are_enforced(demo: TestClient) -> None:
    assert demo.get(f"{BASE}/decision").status_code == 401
    login(demo, "approver")
    body = {
        "quote_id": 1,
        "justification": "x" * 20,
        "risks": "",
        "assumptions": "",
        "version": None,
    }
    assert demo.put(f"{BASE}/decision", json=body).status_code == 403
    login(demo, "admin")
    for path in ("decision", "audit", "emails", "decision/paper.pdf", "decision/paper.xlsx"):
        assert demo.get(f"{BASE}/{path}").status_code == 403
    step = {"action": "approve", "version": 1}
    assert demo.post(f"{BASE}/decision/actions", json=step).status_code == 403


def test_changes_need_the_csrf_token(demo: TestClient) -> None:
    submitted(demo)
    login(demo, "approver")
    version = state(demo)["decision"]["version"]
    del demo.headers["X-CSRF-Token"]

    response = demo.post(f"{BASE}/decision/actions", json={"action": "approve", "version": version})

    assert response.status_code == 403
    assert state(demo)["decision"]["status"] == "submitted"


def test_a_buyer_cannot_approve_and_a_draft_cannot_be_approved(demo: TestClient) -> None:
    login(demo, "buyer")
    save(demo)
    login(demo, "approver")
    assert act(demo, "approve").status_code == 409
    assert act(demo, "submit").status_code == 403
    login(demo, "buyer")
    assert act(demo, "withdraw").status_code == 409
    assert act(demo, "submit").status_code == 200
    assert act(demo, "submit").status_code == 409
    assert act(demo, "approve").status_code == 403
    assert act(demo, "reject", comment="nein").status_code == 403


def test_an_approved_decision_is_final(demo: TestClient) -> None:
    submitted(demo)
    login(demo, "lead")
    # The lead took no part, so approving is allowed.
    assert act(demo, "approve").status_code == 200

    for action in ("submit", "withdraw", "approve", "reject", "revise"):
        assert act(demo, action, comment="x").status_code == 409, action
    assert save(demo).status_code == 409
    assert settings(demo, skonto_enabled=False).status_code == 409


def test_rejection_needs_a_comment_and_leads_back_to_a_draft(demo: TestClient) -> None:
    submitted(demo)
    login(demo, "approver")
    assert act(demo, "reject").status_code == 422
    assert act(demo, "reject", comment="Bitte Lieferzeit absichern.").status_code == 200

    login(demo, "buyer")
    assert save(demo).status_code == 409
    assert state(demo)["frozen"]
    assert act(demo, "revise").json()["decision"]["status"] == "draft"
    assert save(demo, risks="Lieferzeit wird vertraglich zugesichert.").status_code == 200


def test_outdated_versions_are_refused(demo: TestClient) -> None:
    login(demo, "buyer")
    save(demo)
    assert save(demo, version=None).status_code == 409
    assert save(demo, version=99).status_code == 409
    assert act(demo, "submit", version=99).status_code == 409

    seen = state(demo)["tender_version"]
    assert correct_freight(demo).status_code == 200
    # The buyer has not seen the corrected value yet.
    assert act(demo, "submit", tender_version=seen).status_code == 409
    assert act(demo, "submit").status_code == 200


# --- four eyes ------------------------------------------------------------------------


def blocked_for_toni(demo: TestClient) -> None:
    login(demo, "lead")
    current = state(demo)
    assert "approve" not in current["actions"]
    assert "Vier-Augen-Prinzip" in current["approval_blocked"]
    response = act(demo, "approve")
    assert response.status_code == 403
    assert "Vier-Augen" in response.json()["detail"]
    assert state(demo)["decision"]["status"] == "submitted"


def test_whoever_created_and_submitted_must_not_approve(demo: TestClient) -> None:
    submitted(demo, persona="lead")
    blocked_for_toni(demo)
    login(demo, "approver")
    assert act(demo, "approve").status_code == 200


def test_whoever_corrected_a_value_must_not_approve(demo: TestClient) -> None:
    login(demo, "lead")
    assert correct_freight(demo).status_code == 200
    submitted(demo)
    blocked_for_toni(demo)


def test_whoever_changed_the_weights_must_not_approve(demo: TestClient) -> None:
    login(demo, "lead")
    assert settings(demo, skonto_enabled=False).status_code == 200
    submitted(demo)
    blocked_for_toni(demo)


def test_whoever_added_a_quote_must_not_approve(demo: TestClient) -> None:
    base = "/api/tenders/2"
    login(demo, "lead")
    assert demo.post(f"{base}/sample-quotes").status_code == 201
    login(demo, "buyer")
    assert save(demo, "Cartonix GmbH", base).status_code == 200
    assert act(demo, "submit", base).status_code == 200
    # Locked: the next prepared quote has to wait.
    assert demo.post(f"{base}/sample-quotes").status_code == 409
    login(demo, "lead")
    assert act(demo, "approve", base).status_code == 403


# --- lock and frozen calculation ------------------------------------------------------


def test_a_submitted_decision_locks_values_weights_and_ratings(demo: TestClient) -> None:
    submitted(demo)
    assert demo.get(BASE).json()["locked"]

    assert correct_freight(demo).status_code == 409
    assert settings(demo, skonto_enabled=False).status_code == 409
    rating = {"version": demo.get(BASE).json()["version"], "rating": 1}
    kastor = quote_id(demo, KASTOR)
    assert demo.put(f"{BASE}/quotes/{kastor}/quality", json=rating).status_code == 409

    assert act(demo, "withdraw").status_code == 200
    assert not demo.get(BASE).json()["locked"]
    assert correct_freight(demo).status_code == 200


def test_the_submitted_calculation_does_not_move_with_later_changes(demo: TestClient) -> None:
    submitted(demo)
    before = state(demo)["snapshot"]
    with Session(demo.app.state.engine) as db:  # type: ignore[attr-defined]
        db.execute(update(FxRate).values(rate=Decimal("2.0000")))
        db.commit()

    live = demo.get(f"{BASE}/comparison").json()["results"]
    after = state(demo)["snapshot"]

    assert after == before
    assert after["results"] != live


# --- log ------------------------------------------------------------------------------


def test_the_log_shows_who_changed_what_from_which_value(demo: TestClient) -> None:
    login(demo, "buyer")
    correct_freight(demo)
    settings(demo, skonto_enabled=False)
    # Saving the same settings again changes nothing and is not logged.
    settings(demo, skonto_enabled=False)

    entries = log(demo)

    assert [e["label"] for e in entries] == ["Bewertung geändert", "Wert korrigiert"]
    assert entries[0]["changes"] == [{"field": "Skonto abziehen", "before": "ja", "after": "nein"}]
    assert entries[1]["subject"] == f"{KASTOR}, Fracht"
    assert entries[1]["user"] == "Erika Einkauf"
    assert {"field": "Wert", "before": "–", "after": "420.00"} in entries[1]["changes"]
    assert {"field": "Status", "before": "Prüfung nötig", "after": "korrigiert"} in entries[1][
        "changes"
    ]


def test_refused_steps_leave_no_trace(demo: TestClient) -> None:
    submitted(demo)
    entries = log(demo)
    assert correct_freight(demo).status_code == 409
    login(demo, "approver")
    assert act(demo, "reject").status_code == 422
    assert log(demo) == entries


@pytest.mark.parametrize(
    "statement", ["UPDATE audit_log SET subject = 'x'", "DELETE FROM audit_log"]
)
def test_the_database_refuses_to_change_the_log(demo: TestClient, statement: str) -> None:
    login(demo, "buyer")
    correct_freight(demo)
    entries = log(demo)

    with (
        Session(demo.app.state.engine) as db,  # type: ignore[attr-defined]
        pytest.raises(DatabaseError, match="append-only"),
    ):
        db.execute(text(statement))

    assert log(demo) == entries


def test_no_route_changes_the_log(demo: TestClient) -> None:
    login(demo, "buyer")
    for method in ("post", "put", "delete"):
        assert getattr(demo, method)(f"{BASE}/audit").status_code == 405


# --- exports --------------------------------------------------------------------------

HOSTILE = "<b>fett</b> & <font size=99> bleibt Text"


def pdf_text(content: bytes) -> str:
    with pdfplumber.open(BytesIO(content)) as document:
        return "\n".join(page.extract_text() or "" for page in document.pages)


def test_the_paper_needs_a_decision(demo: TestClient) -> None:
    login(demo, "buyer")
    assert demo.get(f"{BASE}/decision/paper.pdf").status_code == 404
    assert demo.get(f"{BASE}/decision/paper.xlsx").status_code == 404


def test_the_pdf_states_the_decision_and_whether_it_is_approved(demo: TestClient) -> None:
    login(demo, "buyer")
    save(demo, risks=HOSTILE, assumptions="Kurs bleibt stabil.")
    draft = pdf_text(demo.get(f"{BASE}/decision/paper.pdf").content)
    assert "NICHT FREIGEGEBEN" in draft
    act(demo, "submit")
    login(demo, "approver")
    act(demo, "approve", comment="Einverstanden")

    response = demo.get(f"{BASE}/decision/paper.pdf")
    content = pdf_text(response.content)

    assert response.headers["content-type"] == "application/pdf"
    assert "NICHT FREIGEGEBEN" not in content
    for expected in (
        ALPENTEC,
        "8.347,34 EUR",
        "Bestes Verhältnis aus Kosten und Lieferzeit.",
        "Kurs bleibt stabil.",
        # Markup typed by a user is printed, not interpreted.
        HOSTILE,
        "Frank Freigabe",
        "Einverstanden",
        "Beispieldaten",
    ):
        assert expected in content, expected


def test_the_excel_paper_keeps_numbers_and_defuses_text(demo: TestClient) -> None:
    login(demo, "buyer")
    save(demo, justification='=HYPERLINK("http://x.example")', risks="+49 30 1234")

    book = load_workbook(BytesIO(demo.get(f"{BASE}/decision/paper.xlsx").content))

    assert book.sheetnames == ["Entscheidung", "Vergleich", "Positionen", "Annahmen"]
    rows = {row[0]: row[1] for row in book["Entscheidung"].iter_rows(values_only=True)}
    assert rows["Begründung"] == '\'=HYPERLINK("http://x.example")'
    assert rows["Risiken"] == "'+49 30 1234"
    assert rows["Gesamtkosten EUR"] == pytest.approx(8347.34)
    assert all(cell.data_type != "f" for sheet in book for row in sheet.iter_rows() for cell in row)


# --- e-mail drafts --------------------------------------------------------------------


def others(draft: dict) -> list[str]:
    return [name for name in SUPPLIERS if name != draft["supplier"]]


def test_before_approval_there_are_only_queries(demo: TestClient) -> None:
    submitted(demo)
    drafts = {d["supplier"]: d for d in demo.get(f"{BASE}/emails").json()}

    assert {d["kind"] for d in drafts.values()} == {"query"}
    assert BRIGHTFORGE not in drafts
    assert "Frachtkosten" in drafts[KASTOR]["body"]
    assert drafts[NORDWERK]["arguments"]
    for draft in drafts.values():
        assert not any(name in draft["body"] for name in others(draft))
        assert "Qualität" not in draft["body"]


def test_after_approval_one_award_and_rejections_without_other_figures(demo: TestClient) -> None:
    submitted(demo)
    login(demo, "approver")
    act(demo, "approve")

    drafts = demo.get(f"{BASE}/emails").json()

    awards = [d for d in drafts if d["kind"] == "award"]
    rejections = [d for d in drafts if d["kind"] == "rejection"]
    assert [d["supplier"] for d in awards] == [ALPENTEC]
    assert "Aluminiumgehäuse AG-200: 950 Stk zu 4,55 CHF" in awards[0]["body"]
    assert "Schraubenset M4: 12.000 Stk zu 2,85 CHF je 100 Stk" in awards[0]["body"]
    assert len(rejections) == 4
    for draft in drafts:
        assert not any(name in draft["body"] for name in others(draft))
    assert not any("EUR" in d["body"] or "CHF" in d["body"] for d in rejections)
