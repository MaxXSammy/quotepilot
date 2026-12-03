"""Turn stored field values into the input of the calculation.

Anything unverified, contradictory or unreadable is reported instead of guessed.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from app.domain.tco import FreightTerm, Issue, IssueCode, Offer, Quote, Tier
from app.repositories.models import FieldValue, Position

UNVERIFIED = "needs_review"
MAX_DECIMALS = 4
# Far above any real price or freight. Larger numbers would overflow the cent rounding.
MAX_AMOUNT = Decimal(1_000_000_000)


def money(text: str) -> Decimal:
    try:
        value = Decimal(text)
    except InvalidOperation as error:
        raise ValueError("not a number") from error
    if not value.is_finite() or not 0 <= value <= MAX_AMOUNT:
        raise ValueError("not a valid amount")
    if -int(value.as_tuple().exponent) > MAX_DECIMALS:
        raise ValueError("not a valid amount")
    return value


def percent(text: str) -> Decimal:
    value = money(text)
    if value > 100:
        raise ValueError("more than 100 percent")
    return value


def whole(text: str) -> int:
    if not re.fullmatch(r"[0-9]{1,9}", text):
        raise ValueError("not a whole number")
    return int(text)


def positive(text: str) -> int:
    value = whole(text)
    if value < 1:
        raise ValueError("must be at least 1")
    return value


def boolean(text: str) -> bool:
    if text not in ("true", "false"):
        raise ValueError("not a yes/no value")
    return text == "true"


def currency_code(text: str) -> str:
    if not re.fullmatch(r"[A-Z]{3}", text):
        raise ValueError("not a currency code")
    return text


@dataclass(frozen=True)
class QuoteInput:
    quote: Quote
    lead_time_days: int | None
    payment_days: int | None
    iso9001: bool | None
    # Ranking values that exist but cannot be trusted yet.
    unverified: frozenset[str]


class _Reader:
    def __init__(self, rows: list[FieldValue]) -> None:
        self.rows: dict[tuple[int | None, int | None, str], list[FieldValue]] = {}
        for row in rows:
            self.rows.setdefault((row.position_id, row.tier_no, row.key), []).append(row)
        self.issues: list[Issue] = []

    def read[T](
        self,
        key: str,
        parse: Callable[[str], T],
        position: Position | None = None,
        tier_no: int | None = None,
    ) -> T | None:
        matches = self.rows.get((position.id if position else None, tier_no, key), [])
        if not matches:
            return None
        number = position.number if position else None
        if len(matches) > 1:
            self.issues.append(Issue(IssueCode.CONFLICTING_VALUES, number, key))
            return None
        row = matches[0]
        if row.status == UNVERIFIED:
            if row.review_reason == "conflict":
                self.issues.append(Issue(IssueCode.CONFLICTING_VALUES, number, key))
            # A value the document does not state is simply missing.
            elif not (row.value is None and row.review_reason == "missing"):
                self.issues.append(Issue(IssueCode.UNVERIFIED_VALUE, number, key))
        if row.value is None:
            return None
        try:
            return parse(row.value)
        except ValueError:
            self.issues.append(Issue(IssueCode.INVALID_VALUE, number, key))
            return None

    def tier_numbers(self, position: Position) -> list[int]:
        return sorted(
            {tier for pos, tier, _ in self.rows if pos == position.id and tier is not None}
        )

    def offer(self, position: Position) -> Offer | None:
        price = self.read("price", money, position)
        price_unit = self.read("price_unit", positive, position)
        moq = self.read("moq", whole, position)
        tiers = [] if price is None else [Tier(1, price)]
        numbers = self.tier_numbers(position)
        if numbers and price is not None:
            self.issues.append(Issue(IssueCode.CONFLICTING_VALUES, position.number, "price"))
            return None
        for number in numbers:
            min_qty = self.read("tier_min_qty", positive, position, number)
            tier_price = self.read("tier_price", money, position, number)
            if min_qty is None or tier_price is None:
                self.issues.append(Issue(IssueCode.INVALID_VALUE, position.number, "tier_price"))
                return None
            tiers.append(Tier(min_qty, tier_price))
        if len({tier.min_qty for tier in tiers}) != len(tiers):
            self.issues.append(Issue(IssueCode.CONFLICTING_VALUES, position.number, "tier_price"))
            return None
        return Offer(price_unit, tuple(tiers), moq)


def build(rows: list[FieldValue], positions: list[Position]) -> QuoteInput:
    reader = _Reader(rows)
    offers = {}
    for position in positions:
        offer = reader.offer(position)
        if offer is not None:
            offers[position.number] = offer
    currency = reader.read("currency", currency_code)
    freight_term = reader.read("freight_term", FreightTerm)
    freight_amount = reader.read("freight_amount", money)
    skonto = reader.read("skonto_percent", percent)
    cost_issues = tuple(reader.issues)

    # Ranking values never block the cost calculation, only the ranking.
    reader.issues = []
    lead = reader.read("lead_time_days", whole)
    payment = reader.read("payment_days", whole)
    iso9001 = reader.read("iso9001", boolean)
    unverified = frozenset(issue.field for issue in reader.issues if issue.field)

    quote = Quote(
        currency=currency,
        offers=offers,
        freight_term=freight_term,
        freight_amount=freight_amount,
        skonto_percent=skonto,
        open_issues=cost_issues,
    )
    return QuoteInput(quote, lead, payment, iso9001, unverified)
