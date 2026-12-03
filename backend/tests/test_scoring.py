from decimal import Decimal as D

import pytest

from app.domain.scoring import Candidate, Exclusion, Knockout, Status, Weights, rank
from app.domain.tco import IssueCode

WEIGHTS = Weights(price=60, lead_time=20, payment=10, quality=10)
NO_KNOCKOUT = Knockout()


def candidate(
    key: int,
    total: str | None = "100",
    lead: int | None = 10,
    payment: int | None = 30,
    quality: int | None = 5,
    **extra: object,
) -> Candidate:
    return Candidate(
        key,
        None if total is None else D(total),
        lead,
        payment,
        quality,
        **extra,  # type: ignore[arg-type]
    )


def test_subscores_are_relative_to_the_best_remaining_quote() -> None:
    best, other = rank(
        [candidate(1, "100", 10, 40, 5), candidate(2, "125", 20, 20, 3)], WEIGHTS, NO_KNOCKOUT
    )

    assert (best.key, best.score, best.rank) == (1, D("100.00"), 1)
    assert other.subscores is not None
    assert (other.subscores.price, other.subscores.lead_time) == (D("80.00"), D("50.00"))
    assert (other.subscores.payment, other.subscores.quality) == (D("50.00"), D("60.00"))
    assert other.score == D("69.00")
    assert other.above_cheapest_eur == D(25)


def test_score_is_rounded_only_at_the_end() -> None:
    results = rank(
        [candidate(1, "2", 1, 3, 5), candidate(2, "3", 3, 1, 5)],
        Weights(price=34, lead_time=33, payment=33, quality=0),
        NO_KNOCKOUT,
    )

    # 34 x 2/3 + 33 / 3 + 33 / 3 = 44.666...
    assert results[1].score == D("44.67")


def test_equal_score_goes_to_the_cheaper_quote() -> None:
    weights = Weights(price=0, lead_time=100, payment=0, quality=0)

    results = rank([candidate(1, "200"), candidate(2, "150")], weights, NO_KNOCKOUT)

    assert [r.key for r in results] == [2, 1]


def test_payment_term_zero_everywhere_gives_full_points() -> None:
    results = rank([candidate(1, payment=0), candidate(2, payment=0)], WEIGHTS, NO_KNOCKOUT)

    assert all(r.subscores is not None and r.subscores.payment == 100 for r in results)


def test_lead_time_counts_as_at_least_one_day() -> None:
    results = rank([candidate(1, lead=0), candidate(2, lead=2)], WEIGHTS, NO_KNOCKOUT)

    assert results[1].subscores is not None
    assert results[1].subscores.lead_time == D("50.00")


def test_knocked_out_quote_does_not_set_the_benchmark() -> None:
    results = rank(
        [candidate(1, "100"), candidate(2, "50", lead=49)], WEIGHTS, Knockout(max_lead_days=35)
    )

    assert (results[0].key, results[0].score) == (1, D("100.00"))
    assert (results[1].status, results[1].exclusions) == (Status.EXCLUDED, (Exclusion.LEAD_TIME,))
    assert results[1].score is None


def test_knockout_limits_are_inclusive() -> None:
    knockout = Knockout(max_lead_days=10, min_quality=5, require_iso9001=True)

    [result] = rank([candidate(1, lead=10, quality=5, iso9001=True)], WEIGHTS, knockout)

    assert result.status is Status.RANKED


def test_quality_and_certificate_knockouts() -> None:
    knockout = Knockout(min_quality=4, require_iso9001=True)

    [result] = rank([candidate(1, quality=3, iso9001=False)], WEIGHTS, knockout)

    assert result.exclusions == (Exclusion.QUALITY, Exclusion.ISO9001)


def test_quote_without_total_needs_review_and_is_not_ranked() -> None:
    results = rank([candidate(1, None), candidate(2)], WEIGHTS, NO_KNOCKOUT)

    assert [(r.key, r.status) for r in results] == [(2, Status.RANKED), (1, Status.NEEDS_REVIEW)]


@pytest.mark.parametrize(
    ("changes", "code"),
    [
        ({"lead": None}, IssueCode.MISSING_LEAD_TIME),
        ({"payment": None}, IssueCode.MISSING_PAYMENT_TERM),
        ({"quality": None}, IssueCode.MISSING_QUALITY),
        ({"unverified": frozenset({"lead_time_days"})}, IssueCode.UNVERIFIED_VALUE),
    ],
)
def test_values_used_for_ranking_must_be_present_and_verified(
    changes: dict[str, object], code: IssueCode
) -> None:
    [result] = rank([candidate(1, **changes)], WEIGHTS, NO_KNOCKOUT)  # type: ignore[arg-type]

    assert result.status is Status.NEEDS_REVIEW
    assert [issue.code for issue in result.issues] == [code]


def test_unused_values_do_not_block() -> None:
    weights = Weights(price=100, lead_time=0, payment=0, quality=0)

    [result] = rank([candidate(1, lead=None, payment=None, quality=None)], weights, NO_KNOCKOUT)

    assert result.score == D("100.00")


def test_unknown_certificate_is_checked_not_excluded() -> None:
    [result] = rank([candidate(1)], WEIGHTS, Knockout(require_iso9001=True))

    assert result.status is Status.NEEDS_REVIEW


@pytest.mark.parametrize("weights", [(60, 20, 10, 11), (110, -10, 0, 0), (0, 0, 0, 0)])
def test_weights_must_sum_to_100(weights: tuple[int, int, int, int]) -> None:
    with pytest.raises(ValueError, match="100"):
        Weights(*weights)


def test_no_quotes_give_an_empty_ranking() -> None:
    assert rank([], WEIGHTS, NO_KNOCKOUT) == []
