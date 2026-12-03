"""The calculated results in the shape that leaves the services.

The live comparison, the frozen state of a submitted decision and all exports use
these models, so they cannot drift apart.
"""

from datetime import date
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.domain.scoring import Status
from app.repositories.models import Quote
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


class PositionOut(BaseModel):
    number: int
    article: str
    quantity: int
    unit: str


class FxRateOut(BaseModel):
    currency: str
    rate: Decimal
    rate_date: date


def is_suspicious(quote: Quote) -> bool:
    return any(document.flags for document in quote.documents)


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
    # What the supplier would have to answer before the quote can be ranked.
    questions: list[str]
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
            questions=texts.supplier_questions(
                outcome.issues, {number: p.article for number, p in positions.items()}
            ),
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
