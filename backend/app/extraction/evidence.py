"""Check every proposal against its source. The same check applies to any extractor.

It proves that a value is written at the claimed place, not that it is meant that way.
That is why a person still reviews the quotes.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

from app.extraction import numbers
from app.extraction.model import Locator, ParsedDocument, Proposal
from app.extraction.offline import Article

WHOLE_QUOTE_KEYS = {
    "currency",
    "freight_term",
    "freight_amount",
    "skonto_percent",
    "skonto_days",
    "payment_days",
    "lead_time_days",
    "iso9001",
}
CURRENCY_WORDS = {"EUR": r"eur|€", "CHF": r"chf", "USD": r"usd|\$", "GBP": r"gbp|£"}


def _says(pattern: str, text: str) -> bool:
    return re.search(pattern, text, re.IGNORECASE) is not None


def _supported(proposal: Proposal, quote_numbers: list[Decimal], quote: str) -> bool:
    key, value = proposal.key, proposal.value or ""
    if key == "currency":
        return value in CURRENCY_WORDS and _says(CURRENCY_WORDS[value], quote)
    if key == "freight_term":
        if value == "free_house":
            return _says(r"frei\s+haus|free\s+(?:house|delivery)|kostenfrei|frachtfrei", quote)
        return value == "amount" and bool(quote_numbers)
    if key == "iso9001":
        negated = _says(r"\b(?:nein|no|nicht|not|keine?)\b", quote)
        return _says(r"iso\s*9001", quote) and value == ("false" if negated else "true")
    try:
        number = Decimal(value)
    except InvalidOperation:
        return False
    if number in quote_numbers:
        return True
    if key == "lead_time_days" and _says("woche|week", quote):
        return number / 7 in quote_numbers
    if key == "skonto_percent" and number == 0:
        return _says(r"\b(?:kein\w*|no|nein)\b", quote)
    # "per piece" states the unit 1 without writing it; a first tier starts at 1.
    if key == "price_unit" and number == 1:
        return _says(r"(?:je|pro|per|/)\s*(?:stk|stück|rolle|pc|piece)", quote)
    return key == "tier_min_qty" and number == 1 and proposal.tier_no == 1


@dataclass
class Draft:
    """A value ready to be stored, with its status."""

    key: str
    position: int | None
    tier_no: int | None
    value: str | None
    status: str
    review_reason: str | None
    raw_text: str
    locator: Locator
    candidates: list[str] = field(default_factory=list)


def _locate(document: ParsedDocument, proposal: Proposal) -> Locator:
    row = document.rows[proposal.row]
    cell = None if proposal.cell is None else row.cells[proposal.cell]
    return Locator(
        row_index=proposal.row,
        cell_index=proposal.cell,
        sheet=row.sheet,
        ref=cell.ref if cell else None,
        page=row.page,
        row=row.number,
        column=cell.column if cell else None,
    )


def _belongs(document: ParsedDocument, proposal: Proposal, articles: Sequence[Article]) -> bool:
    """The claimed line, or the nearest article named above it, is the claimed position."""
    for row in range(proposal.row, -1, -1):
        named = {a.number for a in articles if a.matches(document.rows[row].text)}
        if named:
            return proposal.position in named
    return False


def problem(
    document: ParsedDocument,
    proposal: Proposal,
    decimal_comma: bool,
    articles: Sequence[Article] = (),
) -> str | None:
    """Why the proposal cannot be trusted, or None if the source supports it."""
    if not 0 <= proposal.row < len(document.rows):
        return "not_found_in_source"
    row = document.rows[proposal.row]
    if proposal.cell is None:
        cells = row.cells
    elif 0 <= proposal.cell < len(row.cells):
        cells = [row.cells[proposal.cell]]
    else:
        return "not_found_in_source"
    source = " | ".join(cell.text for cell in cells)
    if not proposal.quote or proposal.quote not in source:
        return "not_found_in_source"
    if any(cell.hidden for cell in cells):
        return "hidden_text"
    if proposal.value is None:
        return "missing"
    if len(cells) == 1 and cells[0].numeric:
        found = numbers.in_cell(cells[0], decimal_comma)
    else:
        found = [n for cell in cells for n in numbers.in_cell(cell, decimal_comma)]
    if not _supported(proposal, found, proposal.quote):
        return "not_found_in_source"
    if proposal.position is not None and articles and not _belongs(document, proposal, articles):
        return "wrong_article"
    return None


def _same(value: str) -> str:
    try:
        return format(Decimal(value).normalize(), "f")
    except InvalidOperation:
        return value


def check(
    document: ParsedDocument, proposals: list[Proposal], articles: Sequence[Article] = ()
) -> list[Draft]:
    """One draft per field. Contradicting statements are never resolved by guessing."""
    decimal_comma = numbers.uses_decimal_comma(document)
    groups: dict[tuple[str, int | None, int | None], list[Proposal]] = {}
    for proposal in proposals:
        groups.setdefault((proposal.key, proposal.position, proposal.tier_no), []).append(proposal)

    drafts = []
    for (key, position, tier_no), group in groups.items():
        stated = [p for p in group if p.value is not None] or group
        distinct = list(dict.fromkeys(_same(p.value) for p in stated if p.value is not None))
        problems = [problem(document, p, decimal_comma, articles) for p in stated]
        # Prefer a statement the source supports as the one to show.
        best = next((p for p, why in zip(stated, problems, strict=True) if why is None), stated[0])
        reason = problem(document, best, decimal_comma, articles)
        value = best.value
        candidates: list[str] = []
        if len(distinct) > 1:
            value, reason, candidates = None, "conflict", distinct
        drafts.append(
            Draft(
                key=key,
                position=position,
                tier_no=tier_no,
                value=value,
                status="verified" if reason is None else "needs_review",
                review_reason=reason,
                raw_text=" / ".join(dict.fromkeys(p.quote for p in stated)),
                locator=_locate(document, best),
                candidates=candidates,
            )
        )
    return drafts
