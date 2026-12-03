from datetime import date

from pydantic import BaseModel, ConfigDict

from app.domain.scoring import Status
from app.domain.workflow import LOCKING, State
from app.repositories.models import Quote, Tender
from app.services.results import (
    FxRateOut,
    Knockout,
    PositionOut,
    Weights,
    is_suspicious,
)
from app.services.tenders import Comparison


def _status(tender: Tender) -> State | None:
    return None if tender.decision is None else State(tender.decision.status)


class SettingsUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: int
    skonto_enabled: bool
    weights: Weights
    knockout: Knockout


class TenderSummary(BaseModel):
    id: int
    title: str
    sample: bool
    position_count: int
    quote_count: int
    ranked_count: int
    open_checks: int
    decision_status: State | None

    @classmethod
    def build(cls, comparison: Comparison) -> "TenderSummary":
        tender = comparison.tender
        return cls(
            id=tender.id,
            title=tender.title,
            sample=tender.sample_key is not None,
            position_count=len(tender.positions),
            quote_count=len(tender.quotes),
            ranked_count=sum(r.outcome.status is Status.RANKED for r in comparison.results),
            open_checks=comparison.open_checks,
            decision_status=_status(tender),
        )


class SupplierQuoteOut(BaseModel):
    id: int
    supplier: str
    received_on: date | None
    quality_rating: int | None
    # Values of the quote that still wait for a person.
    open_values: int
    suspicious: bool

    @classmethod
    def from_model(cls, quote: Quote) -> "SupplierQuoteOut":
        return cls(
            id=quote.id,
            supplier=quote.supplier.name,
            received_on=quote.received_on,
            quality_rating=quote.quality_rating,
            open_values=sum(row.status == "needs_review" for row in quote.values),
            suspicious=is_suspicious(quote),
        )


class TenderOut(BaseModel):
    id: int
    title: str
    sample: bool
    version: int
    skonto_enabled: bool
    weights: Weights
    knockout: Knockout
    positions: list[PositionOut]
    fx_rates: list[FxRateOut]
    quotes: list[SupplierQuoteOut]
    sample_quotes_waiting: int
    uploads_allowed: bool
    decision_status: State | None
    # A submitted or approved decision freezes everything it was based on.
    locked: bool

    @classmethod
    def build(cls, tender: Tender, waiting: int, *, uploads: bool) -> "TenderOut":
        return cls(
            id=tender.id,
            title=tender.title,
            sample=tender.sample_key is not None,
            version=tender.version,
            skonto_enabled=tender.skonto_enabled,
            weights=Weights(
                price=tender.weight_price,
                lead_time=tender.weight_lead_time,
                payment=tender.weight_payment,
                quality=tender.weight_quality,
            ),
            knockout=Knockout(
                max_lead_days=tender.ko_max_lead_days,
                min_quality=tender.ko_min_quality,
                require_iso9001=tender.ko_require_iso9001,
            ),
            positions=[
                PositionOut(number=p.number, article=p.article, quantity=p.quantity, unit=p.unit)
                for p in tender.positions
            ],
            fx_rates=[
                FxRateOut(currency=r.currency, rate=r.rate, rate_date=r.rate_date)
                for r in tender.fx_rates
            ],
            quotes=[SupplierQuoteOut.from_model(q) for q in tender.quotes],
            sample_quotes_waiting=waiting,
            uploads_allowed=uploads,
            decision_status=_status(tender),
            locked=_status(tender) in LOCKING,
        )
