"""Total cost of one quote. Pure functions: no database, no HTTP.

Rules and rounding are documented in docs/datenmodell.md. Money is rounded half up to
cents in exactly three places: line amount, cash discount and the final EUR amount.
EUR amounts per line exist for display only.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from enum import StrEnum

BASE_CURRENCY = "EUR"
PRICE_UNITS = (1, 100, 1000)
CENT = Decimal("0.01")
ZERO = Decimal(0)


def round_money(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


class IssueCode(StrEnum):
    """Why a quote needs a human check before it can be calculated or ranked."""

    MISSING_PRICE = "missing_price"
    UNCLEAR_PRICE_UNIT = "unclear_price_unit"
    BELOW_SMALLEST_TIER = "below_smallest_tier"
    MISSING_FREIGHT = "missing_freight"
    FREIGHT_CONFLICT = "freight_conflict"
    MISSING_CURRENCY = "missing_currency"
    MISSING_RATE = "missing_rate"
    UNVERIFIED_VALUE = "unverified_value"
    CONFLICTING_VALUES = "conflicting_values"
    INVALID_VALUE = "invalid_value"
    MISSING_LEAD_TIME = "missing_lead_time"
    MISSING_PAYMENT_TERM = "missing_payment_term"
    MISSING_QUALITY = "missing_quality"
    MISSING_ISO9001 = "missing_iso9001"


@dataclass(frozen=True)
class Issue:
    code: IssueCode
    position: int | None = None
    field: str | None = None


class FreightTerm(StrEnum):
    FREE_HOUSE = "free_house"
    AMOUNT = "amount"


@dataclass(frozen=True)
class Position:
    number: int
    quantity: int

    def __post_init__(self) -> None:
        if self.quantity <= 0:
            raise ValueError("quantity must be positive")


@dataclass(frozen=True)
class Tier:
    """``price`` applies to every piece once ``min_qty`` is reached. A flat price starts at 1."""

    min_qty: int
    price: Decimal

    def __post_init__(self) -> None:
        if self.min_qty < 1:
            raise ValueError("tier quantity must be at least 1")
        if self.price < 0:
            raise ValueError("price must not be negative")


@dataclass(frozen=True)
class Offer:
    """What a quote says about one position."""

    price_unit: int | None
    tiers: tuple[Tier, ...] = ()
    moq: int | None = None

    def __post_init__(self) -> None:
        if self.moq is not None and self.moq < 0:
            raise ValueError("minimum order quantity must not be negative")
        quantities = [tier.min_qty for tier in self.tiers]
        if len(quantities) != len(set(quantities)):
            raise ValueError("two tiers start at the same quantity")


@dataclass(frozen=True)
class Quote:
    currency: str | None
    offers: Mapping[int, Offer] = field(default_factory=dict)
    freight_term: FreightTerm | None = None
    freight_amount: Decimal | None = None
    # No cash discount offered counts as 0 %: the cautious direction.
    skonto_percent: Decimal | None = None
    # Found while reading the values, for example a value that is not verified yet.
    open_issues: tuple[Issue, ...] = ()

    def __post_init__(self) -> None:
        if self.freight_amount is not None and self.freight_amount < 0:
            raise ValueError("freight must not be negative")
        if self.skonto_percent is not None and not 0 <= self.skonto_percent <= 100:
            raise ValueError("cash discount must be between 0 and 100 percent")


@dataclass(frozen=True)
class TierHint:
    """Ordering more would be cheaper. The quantity is never changed automatically."""

    min_qty: int
    price: Decimal
    amount: Decimal
    saving: Decimal


@dataclass(frozen=True)
class Line:
    position: int
    needed: int
    ordered: int
    unit_price: Decimal
    price_unit: int
    amount: Decimal
    hints: tuple[TierHint, ...]

    @property
    def excess(self) -> int:
        return self.ordered - self.needed


@dataclass(frozen=True)
class Totals:
    goods_value: Decimal
    skonto_percent: Decimal
    skonto_amount: Decimal
    freight: Decimal
    rate: Decimal
    total_with_skonto: Decimal
    total_without_skonto: Decimal
    total_eur_with_skonto: Decimal
    total_eur_without_skonto: Decimal
    skonto_enabled: bool

    @property
    def total_eur(self) -> Decimal:
        return self.total_eur_with_skonto if self.skonto_enabled else self.total_eur_without_skonto


@dataclass(frozen=True)
class QuoteCost:
    lines: tuple[Line, ...]
    issues: tuple[Issue, ...]
    # None as long as there is any issue: an incomplete quote never gets a total.
    totals: Totals | None


def _line(position: Position, offer: Offer | None) -> Line | Issue:
    if offer is None or not offer.tiers:
        return Issue(IssueCode.MISSING_PRICE, position.number)
    if offer.price_unit not in PRICE_UNITS:
        return Issue(IssueCode.UNCLEAR_PRICE_UNIT, position.number)
    price_unit = offer.price_unit
    ordered = max(position.quantity, offer.moq or 0)
    tiers = sorted(offer.tiers, key=lambda tier: tier.min_qty)
    reached = [tier for tier in tiers if tier.min_qty <= ordered]
    if not reached:
        return Issue(IssueCode.BELOW_SMALLEST_TIER, position.number)
    price = reached[-1].price
    amount = round_money(ordered * price / price_unit)

    hints = []
    for tier in tiers[len(reached) :]:
        alternative = round_money(tier.min_qty * tier.price / price_unit)
        if alternative < amount:
            hints.append(TierHint(tier.min_qty, tier.price, alternative, amount - alternative))
    return Line(
        position.number, position.quantity, ordered, price, price_unit, amount, tuple(hints)
    )


def _rate(currency: str | None, rates: Mapping[str, Decimal]) -> Decimal | Issue:
    if currency is None:
        return Issue(IssueCode.MISSING_CURRENCY, field="currency")
    if currency == BASE_CURRENCY:
        return Decimal(1)
    rate = rates.get(currency)
    if rate is None:
        return Issue(IssueCode.MISSING_RATE, field="currency")
    return rate


def _freight(quote: Quote) -> Decimal | Issue:
    """A missing freight cost is never silently counted as zero."""
    if quote.freight_term is FreightTerm.FREE_HOUSE:
        if quote.freight_amount:
            return Issue(IssueCode.FREIGHT_CONFLICT, field="freight_amount")
        return ZERO
    if quote.freight_amount is None:
        return Issue(IssueCode.MISSING_FREIGHT, field="freight_amount")
    return quote.freight_amount


def to_eur(amount: Decimal, rate: Decimal) -> Decimal:
    """``rate`` is the number of foreign units for one EUR."""
    if rate <= 0:
        raise ValueError("exchange rate must be positive")
    return round_money(amount / rate)


def calculate(
    positions: tuple[Position, ...],
    quote: Quote,
    *,
    rates: Mapping[str, Decimal],
    skonto_enabled: bool,
) -> QuoteCost:
    if any(rate <= 0 for rate in rates.values()):
        raise ValueError("exchange rate must be positive")

    lines: list[Line] = []
    issues = list(quote.open_issues)
    for position in positions:
        result = _line(position, quote.offers.get(position.number))
        if isinstance(result, Line):
            lines.append(result)
        else:
            issues.append(result)
    rate = _rate(quote.currency, rates)
    if isinstance(rate, Issue):
        issues.append(rate)
    freight = _freight(quote)
    if isinstance(freight, Issue):
        issues.append(freight)

    if issues or isinstance(rate, Issue) or isinstance(freight, Issue):
        return QuoteCost(tuple(lines), tuple(dict.fromkeys(issues)), None)

    goods = sum((line.amount for line in lines), ZERO)
    percent = quote.skonto_percent or ZERO
    skonto = round_money(goods * percent / 100)
    with_skonto = goods - skonto + freight
    without_skonto = goods + freight
    totals = Totals(
        goods_value=goods,
        skonto_percent=percent,
        skonto_amount=skonto,
        freight=freight,
        rate=rate,
        total_with_skonto=with_skonto,
        total_without_skonto=without_skonto,
        total_eur_with_skonto=to_eur(with_skonto, rate),
        total_eur_without_skonto=to_eur(without_skonto, rate),
        skonto_enabled=skonto_enabled,
    )
    return QuoteCost(tuple(lines), (), totals)
