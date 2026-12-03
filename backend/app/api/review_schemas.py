from datetime import date

from pydantic import BaseModel, ConfigDict, Field

from app.domain.scoring import Status
from app.extraction.model import Flag, Kind, Locator, ParsedDocument, Row
from app.extraction.offline import Article
from app.extraction.readers import Mode
from app.repositories.models import Document, FieldValue, Quote
from app.services import corrections, stored_runs, texts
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


class ReadingOut(BaseModel):
    """How the values of a document were read when it was added."""

    mode: Mode
    model: str | None
    duration_ms: int


class StoredValueOut(BaseModel):
    key: str
    label: str
    value: str | None
    status: str
    note: str | None
    # Equal to the value shown in the review today.
    same: bool


class StoredRunOut(BaseModel):
    """A recorded Ollama run on exactly this file. Display only."""

    model: str
    recorded_on: date
    hardware: str
    duration_ms: int
    values: list[StoredValueOut]


class DocumentOut(BaseModel):
    id: int
    filename: str
    kind: Kind
    flags: list[Flag]
    rows: list[Row]
    reading: ReadingOut | None
    stored_run: StoredRunOut | None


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
    def build(
        cls,
        comparison: Comparison,
        quote: Quote,
        names: dict[int, str],
        recording: stored_runs.Recording | None = None,
    ) -> "ReviewOut":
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

        articles = [Article(p.number, p.article) for p in tender.positions]

        def stored(document: Document) -> StoredRunOut | None:
            if recording is None:
                return None
            recorded = next((d for d in recording.documents if d.sha256 == document.sha256), None)
            if recorded is None:
                return None
            parsed = ParsedDocument.model_validate(document.parsed)
            read = {
                (d.position, d.tier_no, d.key): d
                for d in stored_runs.drafts(recorded, parsed, articles)
            }
            current = {
                (numbers.get(row.position_id or 0), row.tier_no, row.key): row.value
                for row in quote.values
                if row.document_id == document.id
            }

            def place(key: tuple[int | None, int | None, str]) -> tuple[int, int, int]:
                return key[0] or 0, key[1] or 0, order.index(key[2]) if key[2] in order else 99

            values = []
            for key in sorted(read.keys() | current.keys(), key=place):
                position, tier_no, name = key
                draft = read.get(key)
                value = None if draft is None else draft.value
                values.append(
                    StoredValueOut(
                        key=name,
                        label=texts.field_label(name, position, tier_no),
                        value=value,
                        status="missing" if draft is None else draft.status,
                        note=None
                        if draft is None
                        else texts.review_note(draft.review_reason, draft.candidates),
                        same=stored_runs.same(value, current.get(key)),
                    )
                )
            return StoredRunOut(
                model=recording.model,
                recorded_on=recording.recorded_on,
                hardware=recording.hardware,
                duration_ms=recorded.duration_ms,
                values=values,
            )

        def reading(document: Document) -> ReadingOut | None:
            if not document.runs:
                return None
            run = document.runs[-1]
            return ReadingOut.model_validate(run, from_attributes=True)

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
                    reading=reading(document),
                    stored_run=stored(document),
                )
                for document in quote.documents
            ],
            fields=[field(row) for row in sorted(quote.values, key=sort)],
            slots=slots,
        )
