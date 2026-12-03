from datetime import datetime

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.repositories.models import UserSession


def add(
    db: Session, *, user_id: int, token_hash: str, csrf_token: str, expires_at: datetime
) -> UserSession:
    session = UserSession(
        user_id=user_id, token_hash=token_hash, csrf_token=csrf_token, expires_at=expires_at
    )
    db.add(session)
    db.flush()
    return session


def get_by_token_hash(db: Session, token_hash: str) -> UserSession | None:
    return db.scalar(select(UserSession).where(UserSession.token_hash == token_hash))


def delete_by_token_hash(db: Session, token_hash: str) -> None:
    db.execute(delete(UserSession).where(UserSession.token_hash == token_hash))


def delete_expired(db: Session, now: datetime) -> None:
    db.execute(delete(UserSession).where(UserSession.expires_at <= now))
