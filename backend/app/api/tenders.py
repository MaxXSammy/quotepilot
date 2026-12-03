from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_roles
from app.api.tender_schemas import ComparisonOut, SettingsUpdate, TenderOut, TenderSummary
from app.domain import scoring
from app.domain.roles import Role
from app.export.xlsx import comparison_workbook
from app.repositories import tenders as repository
from app.repositories.models import Tender
from app.services import tenders

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

# Admins manage users; they do not take part in sourcing decisions.
readers = Depends(require_roles(Role.BUYER, Role.APPROVER))
editors = Depends(require_roles(Role.BUYER))

router = APIRouter(prefix="/tenders", tags=["tenders"])


def _load(tender_id: int, db: Session = Depends(get_db)) -> Tender:
    try:
        return tenders.get(db, tender_id)
    except tenders.NotFound:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ausschreibung nicht gefunden.") from None


@router.get("", response_model=list[TenderSummary], dependencies=[readers])
def list_tenders(db: Session = Depends(get_db)) -> list[TenderSummary]:
    return [TenderSummary.build(tenders.compare(t)) for t in repository.list_all(db)]


@router.get("/{tender_id}", response_model=TenderOut, dependencies=[readers])
def get_tender(tender: Tender = Depends(_load)) -> TenderOut:
    return TenderOut.build(tender)


@router.put("/{tender_id}/settings", response_model=TenderOut, dependencies=[editors])
def update_settings(
    tender_id: int, body: SettingsUpdate, db: Session = Depends(get_db)
) -> TenderOut:
    try:
        tender = tenders.update_settings(
            db,
            tender_id,
            version=body.version,
            skonto_enabled=body.skonto_enabled,
            weights=scoring.Weights(**body.weights.model_dump()),
            knockout=scoring.Knockout(**body.knockout.model_dump()),
        )
    except tenders.NotFound:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ausschreibung nicht gefunden.") from None
    except tenders.VersionConflict:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Die Ausschreibung wurde inzwischen geändert. Bitte neu laden.",
        ) from None
    return TenderOut.build(tender)


@router.get("/{tender_id}/comparison", response_model=ComparisonOut, dependencies=[readers])
def get_comparison(tender: Tender = Depends(_load)) -> ComparisonOut:
    return ComparisonOut.build(tenders.compare(tender))


@router.get(
    "/{tender_id}/export.xlsx",
    response_class=Response,
    responses={200: {"content": {XLSX: {}}}},
    dependencies=[readers],
)
def export_comparison(tender: Tender = Depends(_load)) -> Response:
    content = comparison_workbook(tenders.compare(tender), datetime.now(UTC))
    name = f"quotepilot-vergleich-{tender.id}.xlsx"
    return Response(
        content,
        media_type=XLSX,
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )
