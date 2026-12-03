"""Rule based extractor, used without any AI model.

The rules cover common German and English wording. They are written against the
invented sample documents; unfamiliar layouts will leave values open.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass

from app.extraction import numbers
from app.extraction.model import ParsedDocument, Proposal, Row

NUM = r"\d[\d.,'’]*\d|\d"
CODES = {"eur": "EUR", "€": "EUR", "chf": "CHF", "usd": "USD", "gbp": "GBP", "£": "GBP"}
CUR = r"EUR|CHF|USD|GBP|€|£"
FREE_HOUSE = r"frei\s+haus|free\s+(?:house|delivery)|versandkostenfrei|frachtfrei"
# Whole words only: an article such as "Versandetikett" is not a freight cost.
FREIGHT_LABEL = r"\b(?:fracht(?:kosten)?|versandkosten|versand|freight|shipping)\b"
NO_SKONTO = r"kein(?:en|er)?\s+skonto|skonto\W*(?:kein\w*|nein|-)(?!\w)|no\s+cash\s+discount"
PIECE = r"stk|stück|stueck|rollen?|pcs?|pieces?"


@dataclass(frozen=True)
class Article:
    number: int
    name: str

    def matches(self, text: str) -> bool:
        haystack = text.casefold()
        if self.name.casefold() in haystack:
            return True
        # Article codes such as "AG-200" survive shortened descriptions.
        codes = [part for part in self.name.split() if re.search(r"[A-Za-z]+-\d", part)]
        return any(re.search(rf"(?<!\w){re.escape(c.casefold())}(?!\w)", haystack) for c in codes)


def _canonical(token: str, decimal_comma: bool) -> str:
    return str(numbers.parse(token, decimal_comma))


def _search(pattern: str, text: str) -> re.Match[str] | None:
    return re.search(pattern, text, re.IGNORECASE)


def _terms(row: Row, index: int, decimal_comma: bool) -> list[Proposal]:
    text = row.text
    value_cell = len(row.cells) - 1 if len(row.cells) > 1 else None
    found: list[Proposal] = []

    def add(key: str, value: str | None) -> None:
        found.append(Proposal(key=key, value=value, quote=text, row=index, cell=None))

    if _search(r"lieferzeit|lieferfrist|lead\s*time|delivery\s*time", text) and (
        match := _search(rf"({NUM})\s*(tagen?|kalendertagen?|days?|wochen?|weeks?)\b", text)
    ):
        days = numbers.parse(match[1], decimal_comma)
        if _search("woche|week", match[2]):
            days *= 7
        add("lead_time_days", str(days))

    if _search(r"zahlungsziel|zahlungsbedingung|zahlbar|payment", text) and (
        match := _search(rf"({NUM})\s*(?:tagen?|days?)\s*(?:netto|net\b)", text)
    ):
        add("payment_days", _canonical(match[1], decimal_comma))

    if _search("skonto|cash discount", text):
        if _search(NO_SKONTO, text):
            add("skonto_percent", "0")
        else:
            for part in re.split(r"[,;]\s", text):
                if not _search("skonto|cash discount", part):
                    continue
                if match := _search(rf"({NUM})\s*%", part):
                    add("skonto_percent", _canonical(match[1], decimal_comma))
                if match := _search(
                    rf"(?:innerhalb(?:\s+von)?|binnen|within|\()\s*({NUM})\s*(?:tagen?|days?)", part
                ):
                    add("skonto_days", _canonical(match[1], decimal_comma))

    if _search(FREE_HOUSE, text):
        add("freight_term", "free_house")
    elif match := _search(rf"{FREIGHT_LABEL}[^\d]{{0,30}}?({NUM})", text):
        add("freight_term", "amount")
        add("freight_amount", _canonical(match[1], decimal_comma))
    elif _search(rf"{FREIGHT_LABEL}\s*(?:\||:)", text):
        add("freight_amount", None)

    if match := _search(rf"(?:währung|currency|preise\s+in|prices\s+in)\W*({CUR})", text):
        add("currency", CODES[match[1].casefold()])

    if _search(r"iso\s*9001", text):
        rest = re.sub(r"iso\s*9001(?::\d{4})?", "", text, flags=re.IGNORECASE)
        if _search(r"\b(?:nein|no|nicht|not|keine?)\b", rest):
            add("iso9001", "false")
        elif _search(r"\b(?:ja|yes|zertifiziert|certified)\b", rest):
            add("iso9001", "true")

    if value_cell is not None:
        found = [p.model_copy(update={"cell": None}) for p in found]
    return found


# --- tables (XLSX, CSV) ---------------------------------------------------------------

COLUMNS = (
    ("price_unit", r"preiseinheit|je\s+menge|^je\b|price\s*unit|per\s*qty"),
    ("tier_min_qty", r"ab\s+menge|staffel|from\s+qty"),
    ("moq", r"mindest(?:bestell)?menge|moq|minimum"),
    ("currency", r"währung|currency"),
    ("article", r"artikel|bezeichnung|item|description|material"),
    ("price", r"preis|price"),
)


def _header(row: Row) -> dict[str, int]:
    """Map column numbers of a table header to field names."""
    found: dict[str, int] = {}
    for cell in row.cells:
        for name, pattern in COLUMNS:
            if name not in found and _search(pattern, cell.text.strip()):
                found[name] = cell.column
                break
    return found if {"article", "price"} <= found.keys() else {}


@dataclass
class _TableLine:
    row: int
    cells: dict[str, int]


def _table(
    document: ParsedDocument, articles: Sequence[Article], decimal_comma: bool
) -> list[Proposal]:
    lines: dict[int, list[_TableLine]] = {}
    header: dict[str, int] = {}
    for index, row in enumerate(document.rows):
        if new := _header(row):
            header = new
            continue
        if not header:
            continue
        by_column = {cell.column: i for i, cell in enumerate(row.cells)}
        cells = {name: by_column[col] for name, col in header.items() if col in by_column}
        if "article" not in cells:
            continue
        article = next((a for a in articles if a.matches(row.cells[cells["article"]].text)), None)
        if article:
            lines.setdefault(article.number, []).append(_TableLine(index, cells))

    found: list[Proposal] = []

    def add(
        number: int | None, line: _TableLine, key: str, column: str, tier: int | None = None
    ) -> None:
        if column not in line.cells:
            return
        cell = document.rows[line.row].cells[line.cells[column]]
        if key == "currency":
            match = _search(CUR, cell.text)
            value = CODES[match[0].casefold()] if match else None
        else:
            values = numbers.in_cell(cell, decimal_comma)
            value = str(values[0]) if values else None
        if value is not None:
            found.append(
                Proposal(
                    key=key,
                    position=number,
                    tier_no=tier,
                    value=value,
                    quote=cell.text,
                    row=line.row,
                    cell=line.cells[column],
                )
            )

    for number, entries in lines.items():
        tiered = len(entries) > 1 and all("tier_min_qty" in e.cells for e in entries)
        for tier, line in enumerate(entries, start=1):
            if tiered:
                add(number, line, "tier_min_qty", "tier_min_qty", tier)
                add(number, line, "tier_price", "price", tier)
            else:
                add(number, line, "price", "price")
            add(number, line, "price_unit", "price_unit")
            add(number, line, "moq", "moq")
            add(None, line, "currency", "currency")
    return found


# --- running text (PDF) ---------------------------------------------------------------

PRICE = (
    rf"(?:(?P<before>{CUR})\s*)?(?P<price>{NUM})\s*(?P<after>{CUR})?\s*"
    rf"(?:je|pro|per|/)\s*(?P<unit>{NUM})?\s*(?:{PIECE})\b"
)
MOQ = rf"(?:mindest(?:bestell)?menge|moq|minimum\s+order(?:\s+quantity)?)\D{{0,15}}?({NUM})"
TIER = rf"(?:staffel\w*\W+)?(?:\bab|\bfrom)\s+({NUM})\s*(?:{PIECE})\b"


@dataclass
class _Price:
    row: int
    price: str
    unit: str
    tier_from: str | None = None


def _running_text(
    document: ParsedDocument, articles: Sequence[Article], decimal_comma: bool
) -> list[Proposal]:
    prices: dict[int, list[_Price]] = {}
    found: list[Proposal] = []
    current: int | None = None

    for index, row in enumerate(document.rows):
        text = row.text
        article = next((a for a in articles if a.matches(text)), None)
        if article:
            current = article.number
        if current is None:
            continue
        if moq := _search(MOQ, text):
            found.append(
                Proposal(
                    key="moq",
                    position=current,
                    value=_canonical(moq[1], decimal_comma),
                    quote=text,
                    row=index,
                )
            )
        tier = _search(TIER, text)
        match = _search(PRICE, text[tier.end() :] if tier else text)
        if not match or not (match["before"] or match["after"]):
            continue
        if not article and not tier:
            continue
        unit = _canonical(match["unit"], decimal_comma) if match["unit"] else "1"
        tier_from = _canonical(tier[1], decimal_comma) if tier else None
        prices.setdefault(current, []).append(
            _Price(index, _canonical(match["price"], decimal_comma), unit, tier_from)
        )
        code = CODES[(match["before"] or match["after"]).casefold()]
        found.append(Proposal(key="currency", value=code, quote=text, row=index))

    for number, entries in prices.items():
        found += _price_proposals(document, number, entries)
    return found


def _price_proposals(
    document: ParsedDocument, number: int, entries: list[_Price]
) -> list[Proposal]:
    tiered = any(entry.tier_from for entry in entries)
    found = []
    for place, entry in enumerate(entries, start=1):
        values: list[tuple[str, str, int | None]] = [("price_unit", entry.unit, None)]
        if tiered:
            values += [
                ("tier_min_qty", entry.tier_from or "1", place),
                ("tier_price", entry.price, place),
            ]
        else:
            values.append(("price", entry.price, None))
        found += [
            Proposal(
                key=key,
                position=number,
                tier_no=tier_no,
                value=value,
                quote=document.rows[entry.row].text,
                row=entry.row,
            )
            for key, value, tier_no in values
        ]
    return found


def extract(document: ParsedDocument, articles: Sequence[Article]) -> list[Proposal]:
    decimal_comma = numbers.uses_decimal_comma(document)
    found: list[Proposal] = []
    for index, row in enumerate(document.rows):
        if not _header(row):
            found += _terms(row, index, decimal_comma)
    positions = _running_text if document.kind == "pdf" else _table
    return found + positions(document, articles, decimal_comma)
