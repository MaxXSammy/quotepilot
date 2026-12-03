"""The only access to the audit log: append and read. There is no way to change entries."""

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.repositories.models import AuditEntry, User


def add(
    db: Session,
    *,
    user_id: int,
    tender_id: int,
    action: str,
    entity: str,
    entity_id: int,
    subject: str,
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
) -> None:
    """Written in the same transaction as the change it describes."""
    db.add(
        AuditEntry(
            at=datetime.now(UTC),
            user_id=user_id,
            tender_id=tender_id,
            action=action,
            entity=entity,
            entity_id=entity_id,
            subject=subject[:300],
            before=before,
            after=after,
        )
    )


def for_tender(db: Session, tender_id: int, limit: int) -> list[tuple[AuditEntry, str]]:
    """Newest first, each with the name of the person."""
    statement = (
        select(AuditEntry, User.display_name)
        .join(User, User.id == AuditEntry.user_id)
        .where(AuditEntry.tender_id == tender_id)
        .order_by(AuditEntry.id.desc())
        .limit(limit)
    )
    return [(entry, name) for entry, name in db.execute(statement)]
