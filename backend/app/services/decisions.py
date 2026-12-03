"""Deciding on a quote and approving that decision. Every step is logged."""

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified
from sqlalchemy.orm.exc import StaleDataError

from app.domain import workflow
from app.domain.scoring import Status
from app.domain.workflow import Action, State
from app.repositories import audit
from app.repositories import tenders as repository
from app.repositories.models import AuditEntry, Decision, Tender, User
from app.services import snapshots, tenders
from app.services.formats import amount
from app.services.snapshots import Snapshot

MIN_JUSTIFICATION = 10


class InvalidDecision(Exception):
    """The message is shown to the user."""


class NoDecision(Exception):
    pass


@dataclass(frozen=True)
class Event:
    entry: AuditEntry
    user: str


@dataclass(frozen=True)
class Overview:
    tender: Tender
    decision: Decision | None
    # Frozen once submitted or rejected, otherwise calculated now.
    snapshot: Snapshot
    history: tuple[Event, ...]


def contributed(db: Session, tender_id: int, user_id: int) -> bool:
    return repository.is_contributor(db, tender_id, user_id)


def history(db: Session, tender_id: int) -> tuple[Event, ...]:
    entries = audit.for_tender(db, tender_id, 1000)
    return tuple(
        Event(entry, name) for entry, name in reversed(entries) if entry.entity == "decision"
    )


def overview(db: Session, tender_id: int) -> Overview:
    tender = tenders.get(db, tender_id)
    decision = tender.decision
    if decision is not None and decision.snapshot is not None:
        snapshot = Snapshot.model_validate(decision.snapshot)
    else:
        chosen = None if decision is None else decision.quote_id
        snapshot = snapshots.take(tender, chosen, datetime.now(UTC))
    return Overview(tender, decision, snapshot, history(db, tender_id))


def _ranked(tender: Tender, quote_id: int) -> Snapshot:
    """The current calculation, provided the quote is ranked in it."""
    snapshot = snapshots.take(tender, quote_id, datetime.now(UTC))
    chosen = snapshot.chosen
    if chosen is None:
        raise InvalidDecision("Dieses Angebot gehört nicht zur Ausschreibung.")
    if chosen.status is not Status.RANKED:
        raise InvalidDecision(
            f"{chosen.supplier} ist nicht bewertet und kann nicht gewählt werden: "
            f"{'; '.join(chosen.reasons)}."
        )
    return snapshot


def _content(tender: Tender, decision: Decision) -> dict[str, Any]:
    quote = next(q for q in tender.quotes if q.id == decision.quote_id)
    return {
        "status": decision.status,
        "supplier": quote.supplier.name,
        "justification": decision.justification,
        "risks": decision.risks,
        "assumptions": decision.assumptions,
    }


def _commit(db: Session) -> None:
    try:
        db.commit()
    except (StaleDataError, IntegrityError) as error:
        db.rollback()
        raise tenders.VersionConflict from error


def save_draft(
    db: Session,
    tender_id: int,
    *,
    user: User,
    quote_id: int,
    justification: str,
    risks: str,
    assumptions: str,
    version: int | None,
) -> None:
    tender = tenders.get(db, tender_id)
    tenders.ensure_open(tender)
    decision = tender.decision
    if (decision is None) != (version is None) or (
        decision is not None and decision.version != version
    ):
        raise tenders.VersionConflict
    if decision is not None and State(decision.status) is not State.DRAFT:
        raise workflow.WrongState
    justification = justification.strip()
    if len(justification) < MIN_JUSTIFICATION:
        raise InvalidDecision("Bitte begründe die Wahl in mindestens 10 Zeichen.")
    _ranked(tender, quote_id)

    before = None if decision is None else _content(tender, decision)
    if decision is None:
        decision = Decision(quote_id=quote_id, status=State.DRAFT)
        tender.decision = decision
    decision.quote_id = quote_id
    decision.justification = justification
    decision.risks = risks.strip()
    decision.assumptions = assumptions.strip()
    after = _content(tender, decision)
    if before == after:
        return
    repository.add_contributor(db, tender.id, user.id)
    try:
        db.flush()
    except (StaleDataError, IntegrityError) as error:
        db.rollback()
        raise tenders.VersionConflict from error
    audit.add(
        db,
        user_id=user.id,
        tender_id=tender.id,
        action="decision_edited" if before else "decision_created",
        entity="decision",
        entity_id=decision.id,
        subject="Entscheidung",
        before=before,
        after=after,
    )
    _commit(db)


def _submitted(snapshot: Snapshot) -> dict[str, Any]:
    """What the log keeps of the calculation that was put up for approval."""
    chosen = snapshot.chosen
    assert chosen is not None and chosen.totals is not None  # noqa: S101 - checked by _ranked
    return {
        "total_eur": str(chosen.totals.total_eur),
        "score": str(chosen.score),
        "ranking": [
            f"{r.rank}. {r.supplier}: {amount(r.score)} Punkte, {amount(r.totals.total_eur)} EUR"
            for r in snapshot.results
            if r.rank is not None and r.totals is not None
        ],
    }


def act(
    db: Session,
    tender_id: int,
    *,
    user: User,
    action: Action,
    version: int,
    tender_version: int | None,
    comment: str,
) -> None:
    tender = tenders.get(db, tender_id)
    decision = tender.decision
    if decision is None:
        raise NoDecision
    if decision.version != version:
        raise tenders.VersionConflict
    comment = comment.strip()
    target = workflow.transition(
        action,
        State(decision.status),
        user.roles,
        contributed=contributed(db, tender.id, user.id),
        comment=comment,
    )
    before = {"status": decision.status}
    extra: dict[str, Any] = {}
    if action is Action.SUBMIT:
        # Submitted is what the buyer saw, not what changed in the meantime.
        if tender.version != tender_version:
            raise tenders.VersionConflict
        snapshot = _ranked(tender, decision.quote_id)
        decision.snapshot = snapshot.model_dump(mode="json")
        extra = {**_content(tender, decision), **_submitted(snapshot)}
        # Concurrent changes to the tender now fail instead of slipping past the lock.
        flag_modified(tender, "title")
    elif action in (Action.WITHDRAW, Action.REVISE):
        decision.snapshot = None
    decision.status = target
    if action in (Action.SUBMIT, Action.WITHDRAW, Action.REVISE):
        repository.add_contributor(db, tender.id, user.id)
    audit.add(
        db,
        user_id=user.id,
        tender_id=tender.id,
        action=f"decision_{action.value}",
        entity="decision",
        entity_id=decision.id,
        subject="Entscheidung",
        before=before,
        after={**extra, "status": target.value, **({"comment": comment} if comment else {})},
    )
    _commit(db)
