from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session
from sqlalchemy.orm.exc import StaleDataError

from app.domain import scoring, tco
from app.domain.workflow import LOCKING, State
from app.repositories import audit, tenders
from app.repositories.models import FxRate, Position, Quote, Tender
from app.services import quote_values


class NotFound(Exception):
    pass


class VersionConflict(Exception):
    pass


class Locked(Exception):
    """A submitted or approved decision rests on the current state."""


def ensure_open(tender: Tender) -> None:
    if tender.decision is not None and State(tender.decision.status) in LOCKING:
        raise Locked


@dataclass(frozen=True)
class QuoteResult:
    quote: Quote
    values: quote_values.QuoteInput
    cost: tco.QuoteCost
    outcome: scoring.Outcome


@dataclass(frozen=True)
class Comparison:
    tender: Tender
    weights: scoring.Weights
    knockout: scoring.Knockout
    # Ranked quotes first, then those to be checked, then the excluded ones.
    results: tuple[QuoteResult, ...]

    @property
    def open_checks(self) -> int:
        return sum(len(result.outcome.issues) for result in self.results)


def get(db: Session, tender_id: int) -> Tender:
    tender = tenders.get(db, tender_id)
    if tender is None:
        raise NotFound
    return tender


def weights_of(tender: Tender) -> scoring.Weights:
    return scoring.Weights(
        price=tender.weight_price,
        lead_time=tender.weight_lead_time,
        payment=tender.weight_payment,
        quality=tender.weight_quality,
    )


def knockout_of(tender: Tender) -> scoring.Knockout:
    return scoring.Knockout(
        max_lead_days=tender.ko_max_lead_days,
        min_quality=tender.ko_min_quality,
        require_iso9001=tender.ko_require_iso9001,
    )


def compare(tender: Tender, preview: scoring.Weights | None = None) -> Comparison:
    """Always computed from the stored values; nothing here is saved."""
    positions = tuple(tco.Position(p.number, p.quantity) for p in tender.positions)
    rates = {rate.currency: rate.rate for rate in tender.fx_rates}
    prepared: dict[int, tuple[Quote, quote_values.QuoteInput, tco.QuoteCost]] = {}
    candidates = []
    for quote in tender.quotes:
        values = quote_values.build(quote.values, tender.positions)
        cost = tco.calculate(
            positions, values.quote, rates=rates, skonto_enabled=tender.skonto_enabled
        )
        prepared[quote.id] = (quote, values, cost)
        candidates.append(
            scoring.Candidate(
                key=quote.id,
                total_eur=cost.totals.total_eur if cost.totals else None,
                lead_time_days=values.lead_time_days,
                payment_days=values.payment_days,
                quality=quote.quality_rating,
                iso9001=values.iso9001,
                issues=cost.issues,
                unverified=values.unverified,
            )
        )
    weights, knockout = preview or weights_of(tender), knockout_of(tender)
    results = tuple(
        QuoteResult(*prepared[outcome.key], outcome)
        for outcome in scoring.rank(candidates, weights, knockout)
    )
    return Comparison(tender, weights, knockout, results)


def _settings(tender: Tender) -> dict[str, object]:
    return {
        "skonto_enabled": tender.skonto_enabled,
        "weight_price": tender.weight_price,
        "weight_lead_time": tender.weight_lead_time,
        "weight_payment": tender.weight_payment,
        "weight_quality": tender.weight_quality,
        "ko_max_lead_days": tender.ko_max_lead_days,
        "ko_min_quality": tender.ko_min_quality,
        "ko_require_iso9001": tender.ko_require_iso9001,
    }


def update_settings(
    db: Session,
    tender_id: int,
    *,
    user_id: int,
    version: int,
    skonto_enabled: bool,
    weights: scoring.Weights,
    knockout: scoring.Knockout,
) -> Tender:
    tender = get(db, tender_id)
    ensure_open(tender)
    if tender.version != version:
        raise VersionConflict
    before = _settings(tender)
    tender.skonto_enabled = skonto_enabled
    tender.weight_price = weights.price
    tender.weight_lead_time = weights.lead_time
    tender.weight_payment = weights.payment
    tender.weight_quality = weights.quality
    tender.ko_max_lead_days = knockout.max_lead_days
    tender.ko_min_quality = knockout.min_quality
    tender.ko_require_iso9001 = knockout.require_iso9001
    tenders.add_contributor(db, tender.id, user_id)
    after = _settings(tender)
    changed = [key for key in after if before[key] != after[key]]
    if changed:
        audit.add(
            db,
            user_id=user_id,
            tender_id=tender.id,
            action="settings_changed",
            entity="tender",
            entity_id=tender.id,
            subject="Bewertung",
            before={key: before[key] for key in changed},
            after={key: after[key] for key in changed},
        )
    try:
        db.commit()
    except StaleDataError as error:
        db.rollback()
        raise VersionConflict from error
    return tender


@dataclass(frozen=True)
class NewPosition:
    article: str
    quantity: int
    unit: str


@dataclass(frozen=True)
class NewRate:
    currency: str
    rate: Decimal
    rate_date: date


def create(
    db: Session,
    *,
    user_id: int,
    title: str,
    skonto_enabled: bool,
    weights: scoring.Weights,
    knockout: scoring.Knockout,
    positions: Sequence[NewPosition],
    fx_rates: Sequence[NewRate],
) -> Tender:
    """Whoever creates a tender has taken part in it and cannot approve its decision."""
    tender = Tender(
        title=title,
        skonto_enabled=skonto_enabled,
        weight_price=weights.price,
        weight_lead_time=weights.lead_time,
        weight_payment=weights.payment,
        weight_quality=weights.quality,
        ko_max_lead_days=knockout.max_lead_days,
        ko_min_quality=knockout.min_quality,
        ko_require_iso9001=knockout.require_iso9001,
        positions=[
            Position(number=number, article=p.article, quantity=p.quantity, unit=p.unit)
            for number, p in enumerate(positions, start=1)
        ],
        fx_rates=[
            FxRate(currency=r.currency, rate=r.rate, rate_date=r.rate_date) for r in fx_rates
        ],
    )
    db.add(tender)
    db.flush()
    tenders.add_contributor(db, tender.id, user_id)
    audit.add(
        db,
        user_id=user_id,
        tender_id=tender.id,
        action="tender_created",
        entity="tender",
        entity_id=tender.id,
        subject=title,
        before={},
        after={
            "title": title,
            "positions": [f"{p.article}: {p.quantity} {p.unit}" for p in positions],
            "fx_rates": [f"1 EUR = {r.rate} {r.currency} ({r.rate_date})" for r in fx_rates],
            **_settings(tender),
        },
    )
    db.commit()
    return tender
