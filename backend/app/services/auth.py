from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from app.config import Settings
from app.repositories import sessions, users
from app.repositories.models import User, UserSession
from app.security import passwords, tokens
from app.security.rate_limit import SlidingWindowLimiter


class InvalidCredentials(Exception):
    pass


class TooManyAttempts(Exception):
    def __init__(self, retry_after: int) -> None:
        super().__init__(retry_after)
        self.retry_after = retry_after


@dataclass(frozen=True)
class NewSession:
    token: str
    csrf_token: str
    user: User


def start_session(db: Session, user: User, settings: Settings) -> NewSession:
    now = datetime.now(UTC)
    sessions.delete_expired(db, now)
    token, csrf_token = tokens.new_token(), tokens.new_token()
    sessions.add(
        db,
        user_id=user.id,
        token_hash=tokens.hash_token(token),
        csrf_token=csrf_token,
        expires_at=now + timedelta(hours=settings.session_hours),
    )
    db.commit()
    return NewSession(token=token, csrf_token=csrf_token, user=user)


def login(
    db: Session,
    *,
    email: str,
    password: str,
    client_ip: str,
    limiter: SlidingWindowLimiter,
    settings: Settings,
) -> NewSession:
    account_key = f"account:{users.normalize_email(email)}|{client_ip}"
    ip_key = f"ip:{client_ip}"
    # Count before checking the password, so parallel requests cannot slip through.
    retry_after = limiter.try_acquire(
        {account_key: settings.login_attempts_per_account, ip_key: settings.login_attempts_per_ip}
    )
    if retry_after:
        raise TooManyAttempts(retry_after)

    user = users.get_by_email(db, email)
    valid = passwords.verify_password(password, user.password_hash if user else None)
    if user is None or not valid or not user.active:
        raise InvalidCredentials

    limiter.reset(account_key)
    limiter.release(ip_key)
    return start_session(db, user, settings)


def resolve_session(db: Session, token: str) -> UserSession | None:
    session = sessions.get_by_token_hash(db, tokens.hash_token(token))
    if session is None or session.expires_at <= datetime.now(UTC) or not session.user.active:
        return None
    return session


def end_session(db: Session, token: str) -> None:
    sessions.delete_by_token_hash(db, tokens.hash_token(token))
    db.commit()
