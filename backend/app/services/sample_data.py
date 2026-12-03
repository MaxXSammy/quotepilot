"""Load the invented sample tender from the fact file in ``sampledata``."""

from datetime import date
from decimal import Decimal
from pathlib import Path

from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from app.repositories import tenders
from app.repositories.models import FieldValue, FxRate, Position, Quote, Supplier, Tender

TENDER_FILE = "tender_1.json"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class _Weights(_Strict):
    price: int
    lead_time: int
    payment: int
    quality: int


class _Knockout(_Strict):
    max_lead_days: int | None
    min_quality: int | None
    require_iso9001: bool


class _Rate(_Strict):
    currency: str
    rate: Decimal
    date: date


class _Position(_Strict):
    number: int
    article: str
    quantity: int
    unit: str


class _Offer(_Strict):
    price_unit: str
    price: str | None = None
    moq: str | None = None
    tiers: list[tuple[str, str]] = []


class _Quote(_Strict):
    supplier: str
    received_on: date
    quality_rating: int
    terms: dict[str, str]
    offers: dict[int, _Offer]


class _File(_Strict):
    key: str
    note: str
    title: str
    skonto_enabled: bool
    weights: _Weights
    knockout: _Knockout
    fx_rates: list[_Rate]
    positions: list[_Position]
    quotes: list[_Quote]


def _value(
    key: str, value: str, position: Position | None = None, tier: int | None = None
) -> FieldValue:
    return FieldValue(
        key=key,
        value=value,
        position_id=position.id if position else None,
        tier_no=tier,
        origin="sample",
        status="verified",
    )


def load(db: Session, directory: Path) -> bool:
    """Create the sample tender unless it already exists. Returns whether it was created."""
    data = _File.model_validate_json((directory / TENDER_FILE).read_text(encoding="utf-8"))
    if tenders.get_by_sample_key(db, data.key) is not None:
        return False

    tender = Tender(
        title=data.title,
        sample_key=data.key,
        skonto_enabled=data.skonto_enabled,
        weight_price=data.weights.price,
        weight_lead_time=data.weights.lead_time,
        weight_payment=data.weights.payment,
        weight_quality=data.weights.quality,
        ko_max_lead_days=data.knockout.max_lead_days,
        ko_min_quality=data.knockout.min_quality,
        ko_require_iso9001=data.knockout.require_iso9001,
        positions=[Position(**p.model_dump()) for p in data.positions],
        fx_rates=[
            FxRate(currency=r.currency, rate=r.rate, rate_date=r.date) for r in data.fx_rates
        ],
    )
    db.add(tender)
    db.flush()
    positions = {p.number: p for p in tender.positions}

    for entry in data.quotes:
        supplier = tenders.get_supplier(db, entry.supplier)
        if supplier is None:
            supplier = Supplier(name=entry.supplier, fictitious=True)
        values = [_value(key, value) for key, value in entry.terms.items()]
        for number, offer in entry.offers.items():
            position = positions[number]
            values.append(_value("price_unit", offer.price_unit, position))
            if offer.price is not None:
                values.append(_value("price", offer.price, position))
            if offer.moq is not None:
                values.append(_value("moq", offer.moq, position))
            for tier, (min_qty, price) in enumerate(offer.tiers, start=1):
                values.append(_value("tier_min_qty", min_qty, position, tier))
                values.append(_value("tier_price", price, position, tier))
        tender.quotes.append(
            Quote(
                supplier=supplier,
                quality_rating=entry.quality_rating,
                received_on=entry.received_on,
                values=values,
            )
        )
        db.flush()
    db.commit()
    return True
