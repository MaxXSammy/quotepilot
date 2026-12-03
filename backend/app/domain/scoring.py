"""Ranking of quotes with a score from 0 to 100. Pure functions.

Order: set incomplete quotes aside, apply knock-out criteria, then compute subscores
over the remaining quotes only. Rounding happens once, on the final score.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum

from app.domain.tco import ZERO, Issue, IssueCode, round_money

HUNDRED = Decimal(100)
MAX_QUALITY = 5


@dataclass(frozen=True)
class Weights:
    price: int
    lead_time: int
    payment: int
    quality: int

    def __post_init__(self) -> None:
        values = (self.price, self.lead_time, self.payment, self.quality)
        if any(value < 0 for value in values) or sum(values) != 100:
            raise ValueError("weights must be non-negative and sum up to 100")


@dataclass(frozen=True)
class Knockout:
    max_lead_days: int | None = None
    min_quality: int | None = None
    require_iso9001: bool = False


@dataclass(frozen=True)
class Candidate:
    key: int
    total_eur: Decimal | None
    lead_time_days: int | None = None
    payment_days: int | None = None
    quality: int | None = None
    iso9001: bool | None = None
    issues: tuple[Issue, ...] = ()
    # Fields whose value exists but has not been verified yet.
    unverified: frozenset[str] = frozenset()


class Status(StrEnum):
    RANKED = "ranked"
    NEEDS_REVIEW = "needs_review"
    EXCLUDED = "excluded"


class Exclusion(StrEnum):
    LEAD_TIME = "lead_time"
    QUALITY = "quality"
    ISO9001 = "iso9001"


@dataclass(frozen=True)
class Subscores:
    price: Decimal
    lead_time: Decimal | None
    payment: Decimal | None
    quality: Decimal | None


@dataclass(frozen=True)
class Outcome:
    key: int
    status: Status
    issues: tuple[Issue, ...] = ()
    exclusions: tuple[Exclusion, ...] = ()
    rank: int | None = None
    score: Decimal | None = None
    subscores: Subscores | None = None
    above_cheapest_eur: Decimal | None = None


def _ranking_issues(candidate: Candidate, weights: Weights, knockout: Knockout) -> list[Issue]:
    """Only values that the current settings actually use can block a quote."""
    needed = [
        (
            "lead_time_days",
            candidate.lead_time_days,
            weights.lead_time > 0 or knockout.max_lead_days is not None,
            IssueCode.MISSING_LEAD_TIME,
        ),
        (
            "payment_days",
            candidate.payment_days,
            weights.payment > 0,
            IssueCode.MISSING_PAYMENT_TERM,
        ),
        (
            "quality_rating",
            candidate.quality,
            weights.quality > 0 or knockout.min_quality is not None,
            IssueCode.MISSING_QUALITY,
        ),
        ("iso9001", candidate.iso9001, knockout.require_iso9001, IssueCode.MISSING_ISO9001),
    ]
    issues = list(candidate.issues)
    for name, value, used, missing in needed:
        if not used:
            continue
        if name in candidate.unverified:
            issues.append(Issue(IssueCode.UNVERIFIED_VALUE, field=name))
        elif value is None:
            issues.append(Issue(missing, field=name))
    return list(dict.fromkeys(issues))


def _exclusions(candidate: Candidate, knockout: Knockout) -> tuple[Exclusion, ...]:
    found = []
    if knockout.max_lead_days is not None and (candidate.lead_time_days or 0) > (
        knockout.max_lead_days
    ):
        found.append(Exclusion.LEAD_TIME)
    if knockout.min_quality is not None and (candidate.quality or 0) < knockout.min_quality:
        found.append(Exclusion.QUALITY)
    if knockout.require_iso9001 and not candidate.iso9001:
        found.append(Exclusion.ISO9001)
    return tuple(found)


def _score(
    eligible: Sequence[Candidate], weights: Weights
) -> list[tuple[Candidate, Decimal, Subscores]]:
    if not eligible:
        return []
    cheapest = min(c.total_eur for c in eligible if c.total_eur is not None)
    leads = [max(c.lead_time_days, 1) for c in eligible if c.lead_time_days is not None]
    longest_payment = max(
        (c.payment_days for c in eligible if c.payment_days is not None), default=0
    )

    scored = []
    for candidate in eligible:
        total = candidate.total_eur
        if total is None:
            raise ValueError("a ranked quote needs a total")
        price = HUNDRED if total == 0 else cheapest / total * 100
        lead = (
            None
            if candidate.lead_time_days is None
            else Decimal(min(leads)) / max(candidate.lead_time_days, 1) * 100
        )
        if candidate.payment_days is None:
            payment = None
        elif longest_payment == 0:
            payment = HUNDRED
        else:
            payment = Decimal(candidate.payment_days) / longest_payment * 100
        quality = (
            None if candidate.quality is None else Decimal(candidate.quality) / MAX_QUALITY * 100
        )
        weighted = (
            price * weights.price
            + (lead or ZERO) * weights.lead_time
            + (payment or ZERO) * weights.payment
            + (quality or ZERO) * weights.quality
        ) / 100
        subscores = Subscores(
            price=round_money(price),
            lead_time=None if lead is None else round_money(lead),
            payment=None if payment is None else round_money(payment),
            quality=None if quality is None else round_money(quality),
        )
        scored.append((candidate, round_money(weighted), subscores))
    return scored


def rank(candidates: Sequence[Candidate], weights: Weights, knockout: Knockout) -> list[Outcome]:
    """Ranked quotes first (best first), then those to be checked, then the excluded ones."""
    eligible: list[Candidate] = []
    unchecked: list[Outcome] = []
    excluded: list[Outcome] = []
    for candidate in candidates:
        if candidate.quality is not None and not 1 <= candidate.quality <= MAX_QUALITY:
            raise ValueError("quality rating must be between 1 and 5")
        issues = _ranking_issues(candidate, weights, knockout)
        if issues or candidate.total_eur is None:
            unchecked.append(Outcome(candidate.key, Status.NEEDS_REVIEW, issues=tuple(issues)))
        elif reasons := _exclusions(candidate, knockout):
            excluded.append(Outcome(candidate.key, Status.EXCLUDED, exclusions=reasons))
        else:
            eligible.append(candidate)

    scored = _score(eligible, weights)
    # Equal score: the lower total cost wins.
    scored.sort(key=lambda item: (-item[1], item[0].total_eur or ZERO, item[0].key))
    cheapest = min((c.total_eur for c in eligible if c.total_eur is not None), default=ZERO)
    ranked = [
        Outcome(
            candidate.key,
            Status.RANKED,
            rank=place,
            score=score,
            subscores=subscores,
            above_cheapest_eur=(candidate.total_eur or ZERO) - cheapest,
        )
        for place, (candidate, score, subscores) in enumerate(scored, start=1)
    ]
    return ranked + unchecked + excluded
