from datetime import date
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.domain.scoring import Status
from app.repositories.models import Quote, Tender
from app.services import texts
from app.services.tenders import Comparison, QuoteResult


class Weights(BaseModel):
    model_config = ConfigDict(extra="forbid")

    price: int = Field(ge=0, le=100)
    lead_time: int = Field(ge=0, le=100)
    payment: int = Field(ge=0, le=100)
    quality: int = Field(ge=0, le=100)

    @model_validator(mode="after")
    def sum_is_100(self) -> "Weights":
        if self.price + self.lead_time + self.payment + self.quality != 100:
            raise ValueError("weights must sum up to 100")
        return self


class Knockout(BaseModel):
    model_config = ConfigDict(extra="forbid")

    max_lead_days: int | None = Field(ge=1, le=3650)
    min_quality: int | None = Field(ge=1, le=5)
    require_iso9001: bool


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
        )


class PositionOut(BaseModel):
    number: int
    article: str
    quantity: int
    unit: str


class FxRateOut(BaseModel):
    currency: str
    rate: Decimal
    rate_date: date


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


def is_suspicious(quote: Quote) -> bool:
    return any(document.flags for document in quote.documents)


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
        )


class HintOut(BaseModel):
    min_qty: int
    amount: Decimal
    saving: Decimal


class LineOut(BaseModel):
    position: int
    article: str
    unit: str
    needed: int
    ordered: int
    excess: int
    unit_price: Decimal
    price_unit: int
    amount: Decimal
    hints: list[HintOut]


class TotalsOut(BaseModel):
    goods_value: Decimal
    skonto_percent: Decimal
    skonto_amount: Decimal
    freight: Decimal
    rate: Decimal
    total: Decimal
    total_eur: Decimal
    total_eur_with_skonto: Decimal
    total_eur_without_skonto: Decimal


class SubscoresOut(BaseModel):
    price: Decimal
    lead_time: Decimal | None
    payment: Decimal | None
    quality: Decimal | None


class ResultOut(BaseModel):
    quote_id: int
    supplier: str
    suspicious: bool
    status: Status
    rank: int | None
    score: Decimal | None
    subscores: SubscoresOut | None
    above_cheapest_eur: Decimal | None
    # Why the quote is not ranked, in words.
    reasons: list[str]
    currency: str | None
    lead_time_days: int | None
    payment_days: int | None
    quality_rating: int | None
    totals: TotalsOut | None
    lines: list[LineOut]

    @classmethod
    def build(cls, comparison: Comparison, result: QuoteResult) -> "ResultOut":
        outcome, totals = result.outcome, result.cost.totals
        positions = {p.number: p for p in comparison.tender.positions}
        reasons = [texts.issue(issue) for issue in outcome.issues]
        reasons += [texts.exclusion(r, comparison.knockout) for r in outcome.exclusions]
        sub = outcome.subscores
        return cls(
            quote_id=result.quote.id,
            supplier=result.quote.supplier.name,
            suspicious=is_suspicious(result.quote),
            status=outcome.status,
            rank=outcome.rank,
            score=outcome.score,
            subscores=None
            if sub is None
            else SubscoresOut(
                price=sub.price,
                lead_time=sub.lead_time,
                payment=sub.payment,
                quality=sub.quality,
            ),
            above_cheapest_eur=outcome.above_cheapest_eur,
            reasons=reasons,
            currency=result.values.quote.currency,
            lead_time_days=result.values.lead_time_days,
            payment_days=result.values.payment_days,
            quality_rating=result.quote.quality_rating,
            totals=None
            if totals is None
            else TotalsOut(
                goods_value=totals.goods_value,
                skonto_percent=totals.skonto_percent,
                skonto_amount=totals.skonto_amount,
                freight=totals.freight,
                rate=totals.rate,
                total=totals.total_with_skonto
                if totals.skonto_enabled
                else totals.total_without_skonto,
                total_eur=totals.total_eur,
                total_eur_with_skonto=totals.total_eur_with_skonto,
                total_eur_without_skonto=totals.total_eur_without_skonto,
            ),
            lines=[
                LineOut(
                    position=line.position,
                    article=positions[line.position].article,
                    unit=positions[line.position].unit,
                    needed=line.needed,
                    ordered=line.ordered,
                    excess=line.excess,
                    unit_price=line.unit_price,
                    price_unit=line.price_unit,
                    amount=line.amount,
                    hints=[
                        HintOut(min_qty=h.min_qty, amount=h.amount, saving=h.saving)
                        for h in line.hints
                    ],
                )
                for line in result.cost.lines
            ],
        )


class ComparisonOut(BaseModel):
    tender_id: int
    title: str
    sample: bool
    skonto_enabled: bool
    weights: Weights
    results: list[ResultOut]

    @classmethod
    def build(cls, comparison: Comparison) -> "ComparisonOut":
        tender = comparison.tender
        return cls(
            tender_id=tender.id,
            title=tender.title,
            sample=tender.sample_key is not None,
            skonto_enabled=tender.skonto_enabled,
            weights=Weights(
                price=tender.weight_price,
                lead_time=tender.weight_lead_time,
                payment=tender.weight_payment,
                quality=tender.weight_quality,
            ),
            results=[ResultOut.build(comparison, result) for result in comparison.results],
        )
