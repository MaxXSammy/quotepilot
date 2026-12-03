from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_settings, require_roles
from app.api.errors import LOCKED
from app.api.tender_schemas import SettingsUpdate, TenderCreate, TenderOut, TenderSummary
from app.config import Settings
from app.domain import scoring
from app.domain.roles import Role
from app.export.xlsx import MEDIA_TYPE as XLSX
from app.export.xlsx import comparison_workbook
from app.repositories import tenders as repository
from app.repositories.models import Tender, User
from app.services import sample_data, snapshots, tenders
from app.services.results import ComparisonOut

# Admins manage users; they do not take part in sourcing decisions.
readers = Depends(require_roles(Role.BUYER, Role.APPROVER))
editor = require_roles(Role.BUYER)

router = APIRouter(prefix="/tenders", tags=["tenders"])


def _load(tender_id: int, db: Session = Depends(get_db)) -> Tender:
    try:
        return tenders.get(db, tender_id)
    except tenders.NotFound:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ausschreibung nicht gefunden.") from None


@router.get("", response_model=list[TenderSummary], dependencies=[readers])
def list_tenders(db: Session = Depends(get_db)) -> list[TenderSummary]:
    return [TenderSummary.build(tenders.compare(t)) for t in repository.list_all(db)]


def _out(tender: Tender, settings: Settings) -> TenderOut:
    waiting = sample_data.remaining(tender, settings.sample_data_dir)
    return TenderOut.build(tender, waiting, uploads=not settings.demo_mode)


@router.post("", response_model=TenderOut, status_code=status.HTTP_201_CREATED)
def create_tender(
    body: TenderCreate,
    user: User = Depends(editor),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> TenderOut:
    # The public demo shows prepared data only; visitors cannot leave texts for each other.
    if settings.demo_mode:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, "In der Demo lassen sich keine Ausschreibungen anlegen."
        )
    tender = tenders.create(
        db,
        user_id=user.id,
        title=body.title,
        skonto_enabled=body.skonto_enabled,
        weights=scoring.Weights(**body.weights.model_dump()),
        knockout=scoring.Knockout(**body.knockout.model_dump()),
        positions=[tenders.NewPosition(**p.model_dump()) for p in body.positions],
        fx_rates=[tenders.NewRate(**r.model_dump()) for r in body.fx_rates],
    )
    return _out(tender, settings)


@router.get("/{tender_id}", response_model=TenderOut, dependencies=[readers])
def get_tender(
    tender: Tender = Depends(_load), settings: Settings = Depends(get_settings)
) -> TenderOut:
    return _out(tender, settings)


@router.put("/{tender_id}/settings", response_model=TenderOut)
def update_settings(
    tender_id: int,
    body: SettingsUpdate,
    user: User = Depends(editor),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> TenderOut:
    try:
        tender = tenders.update_settings(
            db,
            tender_id,
            user_id=user.id,
            version=body.version,
            skonto_enabled=body.skonto_enabled,
            weights=scoring.Weights(**body.weights.model_dump()),
            knockout=scoring.Knockout(**body.knockout.model_dump()),
        )
    except tenders.NotFound:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ausschreibung nicht gefunden.") from None
    except tenders.Locked:
        raise HTTPException(status.HTTP_409_CONFLICT, LOCKED) from None
    except tenders.VersionConflict:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Die Ausschreibung wurde inzwischen geändert. Bitte neu laden.",
        ) from None
    return _out(tender, settings)


def _preview(
    price: int | None = Query(None, ge=0, le=100),
    lead_time: int | None = Query(None, ge=0, le=100),
    payment: int | None = Query(None, ge=0, le=100),
    quality: int | None = Query(None, ge=0, le=100),
) -> scoring.Weights | None:
    """Weights to try out. All four or none; nothing is stored."""
    values = (price, lead_time, payment, quality)
    if all(value is None for value in values):
        return None
    if price is None or lead_time is None or payment is None or quality is None:
        detail = "Für die Vorschau sind alle vier Gewichte nötig."
    elif sum((price, lead_time, payment, quality)) != 100:
        detail = "Die Gewichte müssen zusammen 100 ergeben."
    else:
        return scoring.Weights(price, lead_time, payment, quality)
    raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail)


@router.get("/{tender_id}/comparison", response_model=ComparisonOut, dependencies=[readers])
def get_comparison(
    tender: Tender = Depends(_load), preview: scoring.Weights | None = Depends(_preview)
) -> ComparisonOut:
    return ComparisonOut.build(tenders.compare(tender, preview))


@router.get(
    "/{tender_id}/export.xlsx",
    response_class=Response,
    responses={200: {"content": {XLSX: {}}}},
    dependencies=[readers],
)
def export_comparison(tender: Tender = Depends(_load)) -> Response:
    now = datetime.now(UTC)
    content = comparison_workbook(snapshots.take(tender, None, now), now)
    name = f"quotepilot-vergleich-{tender.id}.xlsx"
    return Response(
        content,
        media_type=XLSX,
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )
