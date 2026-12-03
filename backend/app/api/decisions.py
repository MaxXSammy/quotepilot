"""Decision, approval, log, e-mail drafts and the decision paper."""

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.api.decision_schemas import ActionIn, AuditOut, DecisionOut, DraftIn
from app.api.deps import current_user, get_db, require_roles
from app.api.errors import CONFLICT, LOCKED, NOT_FOUND
from app.domain import workflow
from app.domain.roles import Role
from app.domain.workflow import State
from app.export import emails, pdf, xlsx
from app.repositories import audit
from app.repositories.models import User
from app.services import decisions, tenders

PDF = "application/pdf"
reader = require_roles(Role.BUYER, Role.APPROVER)
buyer = require_roles(Role.BUYER)

router = APIRouter(prefix="/tenders/{tender_id}", tags=["decision"])


def _overview(db: Session, tender_id: int) -> decisions.Overview:
    try:
        return decisions.overview(db, tender_id)
    except tenders.NotFound:
        raise HTTPException(status.HTTP_404_NOT_FOUND, NOT_FOUND) from None


def _out(db: Session, tender_id: int, user: User) -> DecisionOut:
    return DecisionOut.build(
        _overview(db, tender_id),
        user,
        contributed=decisions.contributed(db, tender_id, user.id),
    )


@router.get("/decision", response_model=DecisionOut)
def get_decision(
    tender_id: int, user: User = Depends(reader), db: Session = Depends(get_db)
) -> DecisionOut:
    return _out(db, tender_id, user)


def _refuse(code: int, message: str) -> HTTPException:
    return HTTPException(code, message)


def _run(change: object) -> None:
    """Translate the reasons for refusing a step into answers."""
    try:
        change()  # type: ignore[operator]
    except tenders.NotFound:
        raise _refuse(status.HTTP_404_NOT_FOUND, NOT_FOUND) from None
    except decisions.NoDecision:
        raise _refuse(status.HTTP_404_NOT_FOUND, "Es gibt noch keine Entscheidung.") from None
    except tenders.Locked:
        raise _refuse(status.HTTP_409_CONFLICT, LOCKED) from None
    except tenders.VersionConflict:
        raise _refuse(status.HTTP_409_CONFLICT, CONFLICT) from None
    except workflow.WrongState:
        raise _refuse(
            status.HTTP_409_CONFLICT, "Dieser Schritt ist im jetzigen Stand nicht möglich."
        ) from None
    except workflow.MissingRole:
        raise _refuse(status.HTTP_403_FORBIDDEN, "Dafür fehlt dir die Berechtigung.") from None
    except workflow.FourEyes:
        raise _refuse(
            status.HTTP_403_FORBIDDEN,
            "Vier-Augen-Prinzip: Wer mitgearbeitet hat, darf nicht freigeben.",
        ) from None
    except workflow.CommentRequired:
        raise _refuse(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Zum Zurückweisen gehört ein Kommentar."
        ) from None
    except decisions.InvalidDecision as error:
        raise _refuse(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error)) from None


@router.put("/decision", response_model=DecisionOut)
def save_draft(
    tender_id: int, body: DraftIn, user: User = Depends(buyer), db: Session = Depends(get_db)
) -> DecisionOut:
    _run(lambda: decisions.save_draft(db, tender_id, user=user, **body.model_dump()))
    return _out(db, tender_id, user)


# Which role a step needs depends on the step, so the workflow rules decide.
@router.post("/decision/actions", response_model=DecisionOut)
def act(
    tender_id: int,
    body: ActionIn,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> DecisionOut:
    if user.roles.isdisjoint({Role.BUYER, Role.APPROVER}):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Dafür fehlt dir die Berechtigung.")
    _run(lambda: decisions.act(db, tender_id, user=user, **body.model_dump()))
    return _out(db, tender_id, user)


def _paper(db: Session, tender_id: int) -> decisions.Overview:
    overview = _overview(db, tender_id)
    if overview.decision is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Es gibt noch keine Entscheidung.")
    return overview


def _download(content: bytes, media_type: str, name: str) -> Response:
    return Response(
        content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


@router.get(
    "/decision/paper.pdf",
    response_class=Response,
    responses={200: {"content": {PDF: {}}}},
    dependencies=[Depends(reader)],
)
def paper_pdf(tender_id: int, db: Session = Depends(get_db)) -> Response:
    content = pdf.decision_paper(_paper(db, tender_id), datetime.now(UTC))
    return _download(content, PDF, f"quotepilot-vorlage-{tender_id}.pdf")


@router.get(
    "/decision/paper.xlsx",
    response_class=Response,
    responses={200: {"content": {xlsx.MEDIA_TYPE: {}}}},
    dependencies=[Depends(reader)],
)
def paper_xlsx(tender_id: int, db: Session = Depends(get_db)) -> Response:
    content = xlsx.decision_workbook(_paper(db, tender_id), datetime.now(UTC))
    return _download(content, xlsx.MEDIA_TYPE, f"quotepilot-vorlage-{tender_id}.xlsx")


@router.get("/emails", response_model=list[emails.Draft], dependencies=[Depends(reader)])
def email_drafts(tender_id: int, db: Session = Depends(get_db)) -> list[emails.Draft]:
    overview = _overview(db, tender_id)
    approved = overview.decision is not None and overview.decision.status == State.APPROVED
    return emails.drafts(overview.snapshot, approved=approved)


@router.get("/audit", response_model=list[AuditOut], dependencies=[Depends(reader)])
def audit_log(tender_id: int, db: Session = Depends(get_db)) -> list[AuditOut]:
    """Read only: no route changes or removes entries."""
    _overview(db, tender_id)
    return [
        AuditOut.from_entry(entry, name) for entry, name in audit.for_tender(db, tender_id, 500)
    ]
