from pydantic import BaseModel, ConfigDict, Field

from app.domain.scoring import Status
from app.extraction.model import Flag, Kind, Locator, Row
from app.repositories.models import FieldValue, Quote
from app.services import corrections, texts
from app.services.tenders import Comparison


class Correction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: int
    key: str = Field(max_length=40)
    position: int | None
    tier_no: int | None
    # None or empty removes the value.
    value: str | None = Field(max_length=100)
    reason: str = Field(max_length=500)


class QualityRating(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: int
    rating: int | None = Field(ge=1, le=5)


class QuoteAdded(BaseModel):
    quote_id: int
    supplier: str


class DocumentOut(BaseModel):
    id: int
    filename: str
    kind: Kind
    flags: list[Flag]
    rows: list[Row]


class FieldOut(BaseModel):
    key: str
    label: str
    position: int | None
    tier_no: int | None
    value: str | None
    status: str
    # Why the value needs a check, in words.
    note: str | None
    origin: str
    raw_text: str | None
    document_id: int | None
    locator: Locator | None
    candidates: list[str]
    original_value: str | None
    correction_reason: str | None
    corrected_by: str | None


class SlotOut(BaseModel):
    """A field that has no value yet and may be added by hand."""

    key: str
    label: str
    position: int | None


class ReviewOut(BaseModel):
    tender_id: int
    quote_id: int
    supplier: str
    version: int
    quality_rating: int | None
    status: Status
    reasons: list[str]
    documents: list[DocumentOut]
    fields: list[FieldOut]
    slots: list[SlotOut]

    @classmethod
    def build(cls, comparison: Comparison, quote: Quote, names: dict[int, str]) -> "ReviewOut":
        tender = comparison.tender
        result = next(r for r in comparison.results if r.quote.id == quote.id)
        numbers = {p.id: p.number for p in tender.positions}
        order = list(corrections.QUOTE_KEYS) + list(corrections.POSITION_KEYS)
        order += list(corrections.TIER_KEYS)

        def sort(row: FieldValue) -> tuple[int, int, int]:
            number = numbers.get(row.position_id or 0, 0)
            return number, row.tier_no or 0, order.index(row.key) if row.key in order else 99

        def field(row: FieldValue) -> FieldOut:
            number = None if row.position_id is None else numbers[row.position_id]
            return FieldOut(
                key=row.key,
                label=texts.field_label(row.key, number, row.tier_no),
                position=number,
                tier_no=row.tier_no,
                value=row.value,
                status=row.status,
                note=texts.review_note(row.review_reason, row.candidates or []),
                origin=row.origin,
                raw_text=row.raw_text,
                document_id=row.document_id,
                locator=None if row.locator is None else Locator.model_validate(row.locator),
                candidates=row.candidates or [],
                original_value=row.original_value,
                correction_reason=row.correction_reason,
                corrected_by=names.get(row.corrected_by_id or 0),
            )

        taken = {(row.position_id, row.key) for row in quote.values}
        slots = [
            SlotOut(key=key, label=texts.field_label(key), position=None)
            for key in corrections.QUOTE_KEYS
            if (None, key) not in taken
        ]
        for position in tender.positions:
            tiered = (position.id, "tier_price") in taken
            slots += [
                SlotOut(
                    key=key,
                    label=texts.field_label(key, position.number),
                    position=position.number,
                )
                for key in corrections.POSITION_KEYS
                if (position.id, key) not in taken and not (tiered and key == "price")
            ]

        reasons = [texts.issue(issue) for issue in result.outcome.issues]
        reasons += [texts.exclusion(r, comparison.knockout) for r in result.outcome.exclusions]
        return cls(
            tender_id=tender.id,
            quote_id=quote.id,
            supplier=quote.supplier.name,
            version=tender.version,
            quality_rating=quote.quality_rating,
            status=result.outcome.status,
            reasons=reasons,
            documents=[
                DocumentOut(
                    id=document.id,
                    filename=document.filename,
                    kind=document.kind,
                    flags=[Flag.model_validate(flag) for flag in document.flags],
                    rows=[Row.model_validate(row) for row in document.parsed["rows"]],
                )
                for document in quote.documents
            ],
            fields=[field(row) for row in sorted(quote.values, key=sort)],
            slots=slots,
        )
