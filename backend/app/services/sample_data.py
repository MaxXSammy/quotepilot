"""Load the invented sample tenders: structure from the fact files, quotes from documents.

Quote values are not copied from the facts. The sample documents go through the same
reading and evidence check as an upload; the facts only serve the tests as expected result.
"""

from datetime import date
from decimal import Decimal
from pathlib import Path

from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from app.extraction import readers
from app.repositories import tenders
from app.repositories.models import FxRate, Position, Quote, Tender
from app.services import documents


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


class _Document(BaseModel):
    # Further keys steer the document generator.
    model_config = ConfigDict(extra="ignore")

    file: str


class _Quote(BaseModel):
    # The stated terms and prices are the expected result, not an input here.
    model_config = ConfigDict(extra="ignore")

    supplier: str
    received_on: date
    quality_rating: int
    document: _Document


class _File(_Strict):
    key: str
    note: str
    title: str
    # Whether the quotes are there from the start or are added one by one.
    preload: bool
    skonto_enabled: bool
    weights: _Weights
    knockout: _Knockout
    fx_rates: list[_Rate]
    positions: list[_Position]
    quotes: list[_Quote]


def _files(directory: Path) -> list[_File]:
    return [
        _File.model_validate_json(path.read_text(encoding="utf-8"))
        for path in sorted(directory.glob("tender_*.json"))
    ]


def _add(
    db: Session,
    tender: Tender,
    data: _File,
    entry: _Quote,
    directory: Path,
    isolate: bool,
    reader: readers.Reader = readers.rules,
) -> Quote:
    path = directory / "documents" / data.key / entry.document.file
    return documents.add_quote(
        db,
        tender,
        supplier_name=entry.supplier,
        filename=path.name,
        content=path.read_bytes(),
        isolate=isolate,
        reader=reader,
        quality_rating=entry.quality_rating,
        received_on=entry.received_on,
        fictitious=True,
    )


def _create(db: Session, data: _File, directory: Path, isolate: bool) -> None:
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
    if data.preload:
        for entry in data.quotes:
            _add(db, tender, data, entry, directory, isolate)
    db.commit()


def load(db: Session, directory: Path, *, isolate: bool = True) -> bool:
    """Create the sample tenders that are missing. Returns whether any was created."""
    created = False
    for data in _files(directory):
        if tenders.get_by_sample_key(db, data.key) is None:
            _create(db, data, directory, isolate)
            created = True
    return created


def _waiting(tender: Tender, directory: Path) -> list[tuple[_File, _Quote]]:
    present = {quote.supplier.name for quote in tender.quotes}
    return [
        (data, entry)
        for data in _files(directory)
        if data.key == tender.sample_key
        for entry in data.quotes
        if entry.supplier not in present
    ]


def remaining(tender: Tender, directory: Path) -> int:
    return len(_waiting(tender, directory)) if tender.sample_key else 0


def load_next_quote(
    db: Session,
    tender: Tender,
    directory: Path,
    *,
    isolate: bool,
    reader: readers.Reader = readers.rules,
) -> Quote | None:
    """Add the next prepared document of a sample tender, if one is left. The caller commits."""
    waiting = _waiting(tender, directory)
    if not waiting:
        return None
    data, entry = waiting[0]
    return _add(db, tender, data, entry, directory, isolate, reader)
