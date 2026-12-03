"""Adding quotes and reviewing their values."""

from collections.abc import Callable
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.orm import Session
from sqlalchemy.orm.exc import StaleDataError
from starlette.concurrency import run_in_threadpool

from app.api.deps import get_db, get_reader, get_recording, get_settings, require_roles
from app.api.errors import CONFLICT, LOCKED, NOT_FOUND
from app.api.review_schemas import Correction, QualityRating, QuoteAdded, ReviewOut
from app.config import Settings
from app.domain.roles import Role
from app.extraction.ollama import ExtractionFailed
from app.extraction.parsers import MAX_BYTES, DocumentError
from app.extraction.readers import Reader
from app.repositories import users
from app.repositories.models import Quote, Tender, User
from app.services import corrections, documents, sample_data, tenders
from app.services.stored_runs import Recording

readers = Depends(require_roles(Role.BUYER, Role.APPROVER))
buyer = require_roles(Role.BUYER)

router = APIRouter(prefix="/tenders/{tender_id}", tags=["review"])


def _tender(db: Session, tender_id: int) -> Tender:
    try:
        return tenders.get(db, tender_id)
    except tenders.NotFound:
        raise HTTPException(status.HTTP_404_NOT_FOUND, NOT_FOUND) from None


def _store(db: Session, user: User, tender: Tender, add: Callable[[], Quote | None]) -> QuoteAdded:
    try:
        tenders.ensure_open(tender)
        quote = add()
        if quote is None:
            raise HTTPException(status.HTTP_409_CONFLICT, "Alle Beispiel-Angebote sind geladen.")
        documents.register(db, tender, quote, user_id=user.id)
        db.commit()
    except DocumentError as error:
        db.rollback()
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error)) from None
    except ExtractionFailed as error:
        db.rollback()
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(error)) from None
    except tenders.Locked:
        raise HTTPException(status.HTTP_409_CONFLICT, LOCKED) from None
    except documents.DuplicateQuote:
        db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Von diesem Lieferanten gibt es schon ein Angebot."
        ) from None
    except StaleDataError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, CONFLICT) from None
    return QuoteAdded(quote_id=quote.id, supplier=quote.supplier.name)


@router.post("/sample-quotes", response_model=QuoteAdded, status_code=status.HTTP_201_CREATED)
def load_sample_quote(
    tender_id: int,
    user: User = Depends(buyer),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    reader: Reader = Depends(get_reader),
) -> QuoteAdded:
    tender = _tender(db, tender_id)
    return _store(
        db,
        user,
        tender,
        lambda: sample_data.load_next_quote(
            db, tender, settings.sample_data_dir, isolate=settings.isolate_parser, reader=reader
        ),
    )


async def _body(request: Request) -> bytes:
    """Read the raw upload, but never more than the limit."""
    content = bytearray()
    async for chunk in request.stream():
        content += chunk
        if len(content) > MAX_BYTES:
            raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "Die Datei ist größer als 5 MB.")
    return bytes(content)


@router.post(
    "/documents",
    response_model=QuoteAdded,
    status_code=status.HTTP_201_CREATED,
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {"application/octet-stream": {"schema": {"type": "string"}}},
        }
    },
)
async def upload_quote(
    request: Request,
    tender_id: int,
    supplier: Annotated[str, Query(min_length=2, max_length=200, pattern=r"\S")],
    filename: Annotated[str, Query(min_length=5, max_length=255)],
    user: User = Depends(buyer),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    reader: Reader = Depends(get_reader),
) -> QuoteAdded:
    if settings.demo_mode:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, "In der Demo sind eigene Uploads abgeschaltet."
        )
    content = await _body(request)

    def work() -> QuoteAdded:
        tender = _tender(db, tender_id)
        return _store(
            db,
            user,
            tender,
            lambda: documents.add_quote(
                db,
                tender,
                supplier_name=supplier,
                filename=filename,
                content=content,
                isolate=settings.isolate_parser,
                reader=reader,
            ),
        )

    return await run_in_threadpool(work)


def _review(db: Session, tender_id: int, quote_id: int, recording: Recording | None) -> ReviewOut:
    try:
        tender, quote = corrections.find_quote(db, tender_id, quote_id)
    except tenders.NotFound:
        raise HTTPException(status.HTTP_404_NOT_FOUND, NOT_FOUND) from None
    names = {user.id: user.display_name for user in users.list_all(db)}
    return ReviewOut.build(tenders.compare(tender), quote, names, recording)


@router.get("/quotes/{quote_id}", response_model=ReviewOut, dependencies=[readers])
def get_review(
    tender_id: int,
    quote_id: int,
    db: Session = Depends(get_db),
    recording: Recording | None = Depends(get_recording),
) -> ReviewOut:
    return _review(db, tender_id, quote_id, recording)


def _change(change: Callable[[], None]) -> None:
    try:
        change()
    except tenders.NotFound:
        raise HTTPException(status.HTTP_404_NOT_FOUND, NOT_FOUND) from None
    except tenders.Locked:
        raise HTTPException(status.HTTP_409_CONFLICT, LOCKED) from None
    except tenders.VersionConflict:
        raise HTTPException(status.HTTP_409_CONFLICT, CONFLICT) from None
    except corrections.InvalidCorrection as error:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error)) from None


@router.put("/quotes/{quote_id}/values", response_model=ReviewOut)
def correct_value(
    tender_id: int,
    quote_id: int,
    body: Correction,
    user: User = Depends(buyer),
    db: Session = Depends(get_db),
    recording: Recording | None = Depends(get_recording),
) -> ReviewOut:
    _change(
        lambda: corrections.correct(db, tender_id, quote_id, user_id=user.id, **body.model_dump())
    )
    return _review(db, tender_id, quote_id, recording)


@router.put("/quotes/{quote_id}/quality", response_model=ReviewOut)
def rate_quality(
    tender_id: int,
    quote_id: int,
    body: QualityRating,
    user: User = Depends(buyer),
    db: Session = Depends(get_db),
    recording: Recording | None = Depends(get_recording),
) -> ReviewOut:
    _change(
        lambda: corrections.rate_quality(
            db, tender_id, quote_id, user_id=user.id, **body.model_dump()
        )
    )
    return _review(db, tender_id, quote_id, recording)
