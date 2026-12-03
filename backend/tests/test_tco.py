"""One test per calculation rule and per edge case listed in docs/datenmodell.md."""

from decimal import Decimal as D

import pytest

from app.domain.tco import (
    FreightTerm,
    IssueCode,
    Offer,
    Position,
    Quote,
    QuoteCost,
    Tier,
    calculate,
)


def flat(price: str, unit: int = 1, moq: int | None = None) -> Offer:
    return Offer(unit, (Tier(1, D(price)),), moq)


def tiered(*tiers: tuple[int, str], unit: int = 1, moq: int | None = None) -> Offer:
    return Offer(unit, tuple(Tier(qty, D(price)) for qty, price in tiers), moq)


def cost(
    offer: Offer | None,
    quantity: int = 100,
    *,
    currency: str | None = "EUR",
    freight_term: FreightTerm | None = FreightTerm.FREE_HOUSE,
    freight: str | None = None,
    skonto: str | None = None,
    skonto_enabled: bool = True,
    rates: dict[str, D] | None = None,
) -> QuoteCost:
    quote = Quote(
        currency=currency,
        offers={} if offer is None else {1: offer},
        freight_term=freight_term,
        freight_amount=None if freight is None else D(freight),
        skonto_percent=None if skonto is None else D(skonto),
    )
    return calculate(
        (Position(1, quantity),), quote, rates=rates or {}, skonto_enabled=skonto_enabled
    )


def codes(result: QuoteCost) -> list[IssueCode]:
    return [issue.code for issue in result.issues]


def test_line_amount_is_quantity_times_price() -> None:
    result = cost(flat("0.42"), 2000)

    assert result.lines[0].amount == D("840.00")
    assert result.totals is not None
    assert result.totals.total_eur == D("840.00")


def test_price_per_100_with_an_odd_quantity() -> None:
    assert cost(flat("3.10", unit=100), 12345).lines[0].amount == D("382.70")


def test_line_amount_rounds_half_up() -> None:
    # 5 x 0.0010 = 0.005, which banker's rounding would turn into 0.00.
    assert cost(flat("0.0010"), 5).lines[0].amount == D("0.01")


def test_minimum_order_quantity_equal_to_need_adds_nothing() -> None:
    line = cost(flat("1.00", moq=100), 100).lines[0]

    assert (line.ordered, line.excess) == (100, 0)


def test_minimum_order_quantity_above_need_is_costed_and_shown() -> None:
    line = cost(flat("0.98", moq=2500), 1900).lines[0]

    assert (line.ordered, line.excess, line.amount) == (2500, 600, D("2450.00"))


def test_minimum_order_quantity_can_lift_into_a_higher_tier() -> None:
    line = cost(tiered((1, "5.00"), (500, "4.00"), moq=600), 400).lines[0]

    assert (line.unit_price, line.amount) == (D("4.00"), D("2400.00"))


@pytest.mark.parametrize(("quantity", "price"), [(999, "5.00"), (1000, "4.60"), (1001, "4.60")])
def test_tier_price_applies_to_every_piece_from_its_boundary(quantity: int, price: str) -> None:
    line = cost(tiered((1, "5.00"), (1000, "4.60")), quantity).lines[0]

    assert line.unit_price == D(price)
    assert line.amount == quantity * D(price)


def test_cheaper_higher_tier_is_only_a_hint() -> None:
    line = cost(tiered((1, "5.00"), (1000, "4.60")), 950).lines[0]

    assert (line.ordered, line.amount) == (950, D("4750.00"))
    assert [(h.min_qty, h.amount, h.saving) for h in line.hints] == [
        (1000, D("4600.00"), D("150.00"))
    ]


def test_every_cheaper_higher_tier_is_listed_and_dearer_ones_are_not() -> None:
    offer = tiered((1, "5.00"), (1000, "4.60"), (1010, "4.50"), (5000, "4.00"))

    hints = cost(offer, 950).lines[0].hints

    assert [hint.min_qty for hint in hints] == [1000, 1010]


def test_quantity_below_the_smallest_tier_needs_review() -> None:
    result = cost(tiered((500, "4.00")), 100)

    assert codes(result) == [IssueCode.BELOW_SMALLEST_TIER]
    assert result.totals is None


@pytest.mark.parametrize("offer", [None, Offer(1)])
def test_missing_price_needs_review(offer: Offer | None) -> None:
    assert codes(cost(offer)) == [IssueCode.MISSING_PRICE]


@pytest.mark.parametrize("unit", [None, 10])
def test_unclear_price_unit_needs_review(unit: int | None) -> None:
    result = cost(Offer(unit, (Tier(1, D("1")),)))

    assert codes(result) == [IssueCode.UNCLEAR_PRICE_UNIT]


def test_skonto_is_taken_from_goods_value_only_and_rounded_half_up() -> None:
    # 2 % of 100.25 is 2.005.
    totals = cost(
        flat("100.25"), 1, skonto="2", freight_term=FreightTerm.AMOUNT, freight="10.00"
    ).totals

    assert totals is not None
    assert totals.skonto_amount == D("2.01")
    assert totals.total_with_skonto == D("108.24")
    assert totals.total_without_skonto == D("110.25")


@pytest.mark.parametrize(("enabled", "expected"), [(True, "98.00"), (False, "100.00")])
def test_skonto_switch_selects_the_total_but_both_stay_visible(
    enabled: bool, expected: str
) -> None:
    totals = cost(flat("1.00"), skonto="2", skonto_enabled=enabled).totals

    assert totals is not None
    assert totals.total_eur == D(expected)
    assert (totals.total_eur_with_skonto, totals.total_eur_without_skonto) == (D("98.00"), D(100))


def test_no_skonto_offered_counts_as_zero() -> None:
    totals = cost(flat("1.00")).totals

    assert totals is not None
    assert totals.skonto_amount == 0


@pytest.mark.parametrize("freight", [None, "0"])
def test_free_house_means_zero_freight(freight: str | None) -> None:
    totals = cost(flat("1.00"), freight=freight).totals

    assert totals is not None
    assert totals.freight == 0


@pytest.mark.parametrize("term", [None, FreightTerm.AMOUNT])
def test_missing_freight_is_never_counted_as_zero(term: FreightTerm | None) -> None:
    result = cost(flat("1.00"), freight_term=term)

    assert codes(result) == [IssueCode.MISSING_FREIGHT]
    assert result.totals is None
    assert result.lines[0].amount == D("100.00")


def test_free_house_with_a_freight_amount_is_a_conflict() -> None:
    assert codes(cost(flat("1.00"), freight="25")) == [IssueCode.FREIGHT_CONFLICT]


def test_foreign_currency_converts_goods_and_freight_at_the_end() -> None:
    totals = cost(
        flat("4.55"),
        950,
        currency="CHF",
        freight_term=FreightTerm.AMOUNT,
        freight="350",
        rates={"CHF": D("0.9400")},
    ).totals

    assert totals is not None
    assert totals.total_with_skonto == D("4672.50")
    assert totals.total_eur == D("4970.74")


@pytest.mark.parametrize(
    ("currency", "code"), [(None, IssueCode.MISSING_CURRENCY), ("USD", IssueCode.MISSING_RATE)]
)
def test_currency_without_a_rate_needs_review(currency: str | None, code: IssueCode) -> None:
    assert codes(cost(flat("1.00"), currency=currency)) == [code]


@pytest.mark.parametrize("rate", ["0", "-1"])
def test_impossible_rates_are_rejected(rate: str) -> None:
    with pytest.raises(ValueError, match="rate"):
        cost(flat("1.00"), currency="CHF", rates={"CHF": D(rate)})


@pytest.mark.parametrize("quantity", [0, -5])
def test_impossible_quantities_are_rejected(quantity: int) -> None:
    with pytest.raises(ValueError, match="quantity"):
        Position(1, quantity)


def test_impossible_values_are_rejected() -> None:
    with pytest.raises(ValueError, match="price"):
        Tier(1, D("-1"))
    with pytest.raises(ValueError, match="freight"):
        Quote(currency="EUR", freight_amount=D("-1"))
    with pytest.raises(ValueError, match="discount"):
        Quote(currency="EUR", skonto_percent=D("101"))
    with pytest.raises(ValueError, match="same quantity"):
        tiered((1, "2"), (1, "3"))
