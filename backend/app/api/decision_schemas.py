from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.domain import workflow
from app.domain.scoring import Status
from app.domain.workflow import LOCKING, Action, State
from app.repositories.models import AuditEntry, User
from app.services import texts
from app.services.decisions import Event, Overview
from app.services.snapshots import Snapshot


class DraftIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    quote_id: int
    justification: str = Field(max_length=4000)
    risks: str = Field(max_length=4000)
    assumptions: str = Field(max_length=4000)
    # None creates the decision.
    version: int | None


class ActionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: Action
    version: int
    # Needed to submit: the state of the tender the buyer has seen.
    tender_version: int | None = None
    comment: str = Field(default="", max_length=2000)


class DecisionState(BaseModel):
    quote_id: int
    supplier: str
    justification: str
    risks: str
    assumptions: str
    status: State
    status_label: str
    version: int


class Choice(BaseModel):
    quote_id: int
    supplier: str
    rank: int
    score: Decimal
    total_eur: Decimal


class EventOut(BaseModel):
    at: datetime
    user: str
    label: str
    comment: str | None

    @classmethod
    def from_event(cls, event: Event) -> "EventOut":
        return cls(
            at=event.entry.at,
            user=event.user,
            label=texts.ACTIONS.get(event.entry.action, event.entry.action),
            comment=(event.entry.after or {}).get("comment"),
        )


class DecisionOut(BaseModel):
    tender_id: int
    tender_version: int
    decision: DecisionState | None
    # Frozen once submitted or rejected, otherwise the current calculation.
    snapshot: Snapshot
    frozen: bool
    # Quotes that may be chosen.
    choices: list[Choice]
    # What this person may do now; the backend checks it again on every request.
    can_edit: bool
    actions: list[Action]
    # Why this person may not approve although their role would allow it.
    approval_blocked: str | None
    history: list[EventOut]

    @classmethod
    def build(cls, overview: Overview, user: User, *, contributed: bool) -> "DecisionOut":
        tender, decision, snapshot = overview.tender, overview.decision, overview.snapshot
        state = None if decision is None else State(decision.status)
        actions = (
            [] if state is None else workflow.available(state, user.roles, contributed=contributed)
        )
        blocked = None
        if state is State.SUBMITTED and contributed and "approver" in user.roles:
            blocked = (
                "Vier-Augen-Prinzip: Du hast an Werten, Bewertung oder Entscheidung "
                "mitgearbeitet und darfst nicht freigeben."
            )
        shown = None
        if decision is not None and state is not None:
            supplier = next(q.supplier.name for q in tender.quotes if q.id == decision.quote_id)
            shown = DecisionState(
                quote_id=decision.quote_id,
                supplier=supplier,
                justification=decision.justification,
                risks=decision.risks,
                assumptions=decision.assumptions,
                status=state,
                status_label=texts.STATE[state],
                version=decision.version,
            )
        editable = state is None or state is State.DRAFT
        return cls(
            tender_id=tender.id,
            tender_version=tender.version,
            decision=shown,
            snapshot=snapshot,
            frozen=state in LOCKING or state is State.REJECTED,
            choices=[
                Choice(
                    quote_id=r.quote_id,
                    supplier=r.supplier,
                    rank=r.rank,
                    score=r.score,
                    total_eur=r.totals.total_eur,
                )
                for r in snapshot.results
                if r.status is Status.RANKED
                and r.rank is not None
                and r.score is not None
                and r.totals is not None
            ],
            can_edit="buyer" in user.roles and editable,
            actions=actions,
            approval_blocked=blocked,
            history=[EventOut.from_event(event) for event in overview.history],
        )


class Change(BaseModel):
    field: str
    before: str
    after: str


class AuditOut(BaseModel):
    id: int
    at: datetime
    user: str
    label: str
    subject: str
    changes: list[Change]

    @classmethod
    def from_entry(cls, entry: AuditEntry, user: str) -> "AuditOut":
        before, after = entry.before or {}, entry.after or {}
        changes = []
        for key in dict.fromkeys([*before, *after]):
            old = texts.log_value(key, before.get(key))
            new = texts.log_value(key, after.get(key))
            # Repeating what stayed the same only hides what changed.
            if key in before and key in after and old == new:
                continue
            changes.append(Change(field=texts.LOG_FIELDS.get(key, key), before=old, after=new))
        return cls(
            id=entry.id,
            at=entry.at,
            user=user,
            label=texts.ACTIONS.get(entry.action, entry.action),
            subject=entry.subject,
            changes=changes,
        )
