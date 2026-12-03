from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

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


# One line of text without control characters.
def _line(shortest: int, longest: int) -> StringConstraints:
    return StringConstraints(
        strip_whitespace=True, min_length=shortest, max_length=longest, pattern=r"^[^\x00-\x1f]*$"
    )


class NewPosition(BaseModel):
    model_config = ConfigDict(extra="forbid")

    article: Annotated[str, _line(2, 200)]
    quantity: int = Field(ge=1, le=1_000_000_000)
    unit: Annotated[str, _line(1, 20)]


class NewRate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    currency: Literal["CHF", "USD", "GBP"]
    # Foreign units for one EUR.
    rate: Decimal = Field(gt=0, le=1_000_000, max_digits=13, decimal_places=6)
    rate_date: date


class TenderCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: Annotated[str, _line(3, 200)]
    skonto_enabled: bool
    weights: Weights
    knockout: Knockout
    positions: list[NewPosition] = Field(min_length=1, max_length=50)
    fx_rates: list[NewRate] = Field(max_length=3)

    @field_validator("positions")
    @classmethod
    def distinct_articles(cls, positions: list[NewPosition]) -> list[NewPosition]:
        # The readers assign prices by article name.
        if len({p.article.casefold() for p in positions}) != len(positions):
            raise ValueError("every article may appear only once")
        return positions

    @field_validator("fx_rates")
    @classmethod
    def distinct_currencies(cls, rates: list[NewRate]) -> list[NewRate]:
        if len({r.currency for r in rates}) != len(rates):
            raise ValueError("every currency may appear only once")
        return rates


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
