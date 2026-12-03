"""Reading the sample documents must give back the facts they were generated from."""

import io
import json
import zipfile
from decimal import Decimal
from pathlib import Path

import pytest

from app.extraction import evidence, numbers, offline, parsers, suspicious
from app.extraction.model import Cell, ParsedDocument, Proposal, Row

SAMPLEDATA = Path(__file__).resolve().parents[2] / "sampledata"
TENDERS = [
    json.loads(path.read_text(encoding="utf-8"))
    for path in sorted(SAMPLEDATA.glob("tender_*.json"))
]
QUOTES = [(tender, quote) for tender in TENDERS for quote in tender["quotes"]]


def read(tender: dict, quote: dict) -> tuple[ParsedDocument, list[evidence.Draft]]:
    content = (SAMPLEDATA / "documents" / tender["key"] / quote["document"]["file"]).read_bytes()
    kind = parsers.detect_kind(quote["document"]["file"], content)
    document = parsers.parse(kind, content)
    articles = [offline.Article(p["number"], p["article"]) for p in tender["positions"]]
    return document, evidence.check(document, offline.extract(document, articles))


def expected(quote: dict) -> dict[tuple, str]:
    facts = {(key, None, None): value for key, value in quote["terms"].items()}
    for number, offer in quote["offers"].items():
        position = int(number)
        facts[("price_unit", position, None)] = offer["price_unit"]
        for key in ("price", "moq"):
            if key in offer:
                facts[(key, position, None)] = offer[key]
        for tier, (start, price) in enumerate(offer.get("tiers", []), start=1):
            facts[("tier_min_qty", position, tier)] = start
            facts[("tier_price", position, tier)] = price
    return facts


def same(found: str, wanted: str) -> bool:
    try:
        return Decimal(found) == Decimal(wanted)
    except ArithmeticError:
        return found == wanted


@pytest.mark.parametrize(
    ("tender", "quote"), QUOTES, ids=[quote["document"]["file"] for _, quote in QUOTES]
)
def test_every_stated_fact_is_read_and_verified(tender: dict, quote: dict) -> None:
    _, drafts = read(tender, quote)
    verified = {(d.key, d.position, d.tier_no): d.value for d in drafts if d.status == "verified"}
    open_values = {d.key for d in drafts if d.status == "needs_review"}
    facts = expected(quote)

    assert sorted(verified, key=str) == sorted(facts, key=str)
    wrong = {k: (verified[k], v) for k, v in facts.items() if not same(verified[k], v)}
    assert not wrong
    # Traps: exactly the values that cannot be known are left open.
    assert open_values == {k for k in quote.get("must_review", []) if ":" not in k}


@pytest.mark.parametrize(
    ("tender", "quote"), QUOTES, ids=[quote["document"]["file"] for _, quote in QUOTES]
)
def test_only_the_prepared_document_is_flagged(tender: dict, quote: dict) -> None:
    document, _ = read(tender, quote)

    kinds = {flag.kind for flag in suspicious.find(document)}

    assert kinds == ({"hidden_text", "instruction"} if quote.get("suspicious") else set())


def test_missing_freight_keeps_the_passage_as_evidence() -> None:
    tender, quote = QUOTES[3]
    _, drafts = read(tender, quote)

    [freight] = [d for d in drafts if d.key == "freight_amount"]

    assert (freight.value, freight.review_reason) == (None, "missing")
    assert "nach Aufwand" in freight.raw_text


def test_contradiction_lists_both_candidates() -> None:
    tender, quote = next(q for q in QUOTES if q[1]["supplier"] == "Seiler Verpackung KG")
    _, drafts = read(tender, quote)

    [lead] = [d for d in drafts if d.key == "lead_time_days"]

    assert (lead.value, lead.review_reason, lead.candidates) == (None, "conflict", ["12", "20"])


def line(text: str, **cell: object) -> ParsedDocument:
    return ParsedDocument(
        kind="pdf",
        rows=[Row(number=1, page=1, cells=[Cell(text=text, **cell)])],  # type: ignore[arg-type]
    )


def proposal(value: str | None, quote: str, key: str = "lead_time_days", row: int = 0) -> Proposal:
    return Proposal(key=key, value=value, quote=quote, row=row)


@pytest.mark.parametrize(
    ("claim", "reason"),
    [
        (proposal("14", "Lieferzeit: 14 Tage"), None),
        (proposal("10", "Lieferzeit: 14 Tage"), "not_found_in_source"),
        (proposal("14", "Lieferzeit: 10 Tage"), "not_found_in_source"),
        (proposal("14", "Lieferzeit: 14 Tage", row=7), "not_found_in_source"),
        (proposal("98", "Lieferzeit: 14 Tage"), "not_found_in_source"),
        (proposal("CHF", "Lieferzeit: 14 Tage", key="currency"), "not_found_in_source"),
        (proposal("true", "Lieferzeit: 14 Tage", key="iso9001"), "not_found_in_source"),
        (proposal("abc", "Lieferzeit: 14 Tage"), "not_found_in_source"),
    ],
)
def test_evidence_check_rejects_claims_the_source_does_not_support(
    claim: Proposal, reason: str | None
) -> None:
    assert evidence.problem(line("Lieferzeit: 14 Tage"), claim, True) == reason


def test_values_from_invisible_text_are_never_verified() -> None:
    document = line("Lieferzeit: 1 Tage", hidden=True)

    [draft] = evidence.check(document, [proposal("1", "Lieferzeit: 1 Tage")])

    assert (draft.status, draft.review_reason) == ("needs_review", "hidden_text")


@pytest.mark.parametrize(
    ("token", "comma", "value"),
    [
        ("1.234,56", True, "1234.56"),
        ("1,234.56", False, "1234.56"),
        ("1'234.50", True, "1234.50"),
        ("1.000", True, "1000"),
        ("1,000", False, "1000"),
        ("1.000", False, "1.000"),
        ("4.55", True, "4.55"),
        ("0,005", True, "0.005"),
        ("12.000.000", True, "12000000"),
    ],
)
def test_number_notations(token: str, comma: bool, value: str) -> None:
    assert numbers.parse(token, comma) == Decimal(value)


def zipped(names: list[str], size: int = 10) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name in names:
            archive.writestr(name, b"0" * size)
    return buffer.getvalue()


@pytest.mark.parametrize(
    ("filename", "content", "message"),
    [
        ("a.pdf", b"", "leer"),
        ("a.pdf", b"MZ not a pdf", "Erlaubt"),
        ("a.exe", b"%PDF-1.7", "Erlaubt"),
        ("a.csv", b"%PDF-1.7", "Erlaubt"),
        ("a.csv", b"a;b\0c", "Erlaubt"),
        ("a.pdf", b"%PDF-" + b"x" * parsers.MAX_BYTES, "größer"),
        ("a.xlsx", b"PKgarbage", "beschädigt"),
        ("a.xlsx", zipped(["other.txt"]), "keine Excel"),
        ("a.xlsx", zipped(["xl/workbook.xml", "xl/vbaProject.bin"]), "Makros"),
        ("a.xlsx", zipped(["xl/workbook.xml"], parsers.MAX_UNPACKED_BYTES + 1), "entpackt"),
    ],
)
def test_unwanted_files_are_refused(filename: str, content: bytes, message: str) -> None:
    with pytest.raises(parsers.DocumentError, match=message):
        parsers.detect_kind(filename, content)


def test_pdf_without_text_layer_is_refused() -> None:
    from reportlab.pdfgen.canvas import Canvas

    buffer = io.BytesIO()
    canvas = Canvas(buffer)
    canvas.rect(10, 10, 100, 100)
    canvas.save()

    with pytest.raises(parsers.DocumentError, match="Textebene"):
        parsers.parse("pdf", buffer.getvalue())


def test_formulas_are_not_evaluated() -> None:
    from openpyxl import Workbook

    book = Workbook()
    book.active.append(["Lieferzeit", "=7*2"])
    buffer = io.BytesIO()
    book.save(buffer)

    document = parsers.parse("xlsx", buffer.getvalue())

    assert document.rows[0].text == "Lieferzeit"


def test_parsing_runs_isolated_with_a_time_limit() -> None:
    content = b"Lieferzeit;14 Tage\n"

    assert parsers.run_isolated("csv", content).rows[0].text == "Lieferzeit | 14 Tage"
    with pytest.raises(parsers.DocumentError, match="zu lange"):
        parsers.run_isolated("csv", content, timeout=0.001)
    with pytest.raises(parsers.DocumentError, match="lesen"):
        parsers.run_isolated("pdf", b"%PDF-broken")


def test_an_article_name_is_not_read_as_freight() -> None:
    document = line("Versandetikett VE-10 12,90 EUR je 1.000 Stk")

    found = offline.extract(document, [offline.Article(4, "Versandetikett VE-10")])

    assert not [p for p in found if p.key.startswith("freight")]
