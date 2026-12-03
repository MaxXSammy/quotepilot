"""Turn a quote document into a quote with values that point back to their source."""

import hashlib
import time
from datetime import UTC, date, datetime
from pathlib import PurePath

from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from app.extraction import evidence, offline, parsers, readers, suspicious
from app.repositories import audit, tenders
from app.repositories.models import (
    Document,
    ExtractionRun,
    FieldValue,
    Quote,
    Supplier,
    Tender,
)


class DuplicateQuote(Exception):
    pass


def add_quote(
    db: Session,
    tender: Tender,
    *,
    supplier_name: str,
    filename: str,
    content: bytes,
    isolate: bool,
    reader: readers.Reader = readers.rules,
    quality_rating: int | None = None,
    received_on: date | None = None,
    fictitious: bool = False,
) -> Quote:
    """Parse, extract and verify one document. The caller commits."""
    supplier_name = supplier_name.strip()
    if any(q.supplier.name.casefold() == supplier_name.casefold() for q in tender.quotes):
        raise DuplicateQuote
    # Only the plain name is kept; it is shown, never used as a path.
    filename = PurePath(filename.replace("\\", "/")).name[-200:]
    kind = parsers.detect_kind(filename, content)
    parsed = (parsers.run_isolated if isolate else parsers.parse)(kind, content)

    started = time.perf_counter()
    articles = [offline.Article(p.number, p.article) for p in tender.positions]
    reading = reader(parsed, articles)
    drafts = evidence.check(parsed, reading.proposals, articles)
    duration = round((time.perf_counter() - started) * 1000)

    supplier = tenders.get_supplier(db, supplier_name) or Supplier(
        name=supplier_name, fictitious=fictitious
    )
    quote = Quote(supplier=supplier, quality_rating=quality_rating, received_on=received_on)
    tender.quotes.append(quote)
    document = Document(
        filename=filename,
        kind=kind,
        sha256=hashlib.sha256(content).hexdigest(),
        size=len(content),
        content=content,
        parsed=parsed.model_dump(),
        flags=[flag.model_dump() for flag in suspicious.find(parsed)],
        uploaded_at=datetime.now(UTC),
        runs=[
            ExtractionRun(
                mode=reading.mode,
                model=reading.model,
                duration_ms=duration,
                raw_result=[proposal.model_dump() for proposal in reading.proposals],
            )
        ],
    )
    quote.documents.append(document)
    db.flush()

    positions = {p.number: p.id for p in tender.positions}
    for draft in drafts:
        quote.values.append(
            FieldValue(
                key=draft.key,
                position_id=None if draft.position is None else positions[draft.position],
                tier_no=draft.tier_no,
                value=draft.value,
                origin=reading.mode,
                status=draft.status,
                review_reason=draft.review_reason,
                document_id=document.id,
                locator=draft.locator.model_dump(),
                raw_text=draft.raw_text,
                candidates=draft.candidates,
            )
        )
    # A new quote changes the tender: its version moves on.
    flag_modified(tender, "title")
    db.flush()
    return quote


def register(db: Session, tender: Tender, quote: Quote, *, user_id: int) -> None:
    """Record who added the quote: for the four-eyes rule and the log."""
    tenders.add_contributor(db, tender.id, user_id)
    document = quote.documents[0]
    audit.add(
        db,
        user_id=user_id,
        tender_id=tender.id,
        action="quote_added",
        entity="quote",
        entity_id=quote.id,
        subject=quote.supplier.name,
        after={"filename": document.filename, "sha256": document.sha256},
    )
