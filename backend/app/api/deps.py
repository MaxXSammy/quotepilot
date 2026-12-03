from collections.abc import Callable, Iterator

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.config import Settings
from app.domain.roles import Role
from app.extraction import readers
from app.repositories.models import User, UserSession
from app.security import tokens
from app.services import auth, stored_runs

SESSION_COOKIE = "qp_session"
CSRF_HEADER = "X-CSRF-Token"
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def get_settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


def get_reader(request: Request) -> readers.Reader:
    settings = get_settings(request)
    if settings.extraction_mode == "offline":
        return readers.rules
    return readers.local_model(
        url=settings.ollama_url,
        model=settings.ollama_model,
        timeout=settings.ollama_timeout_seconds,
    )


def get_recording(request: Request) -> stored_runs.Recording | None:
    return stored_runs.load(get_settings(request).sample_data_dir)


def get_db(request: Request) -> Iterator[Session]:
    with Session(request.app.state.engine, expire_on_commit=False) as db:
        yield db


def current_session(request: Request, db: Session = Depends(get_db)) -> UserSession:
    """Require a valid session; for changing requests also the matching CSRF token."""
    token = request.cookies.get(SESSION_COOKIE)
    session = auth.resolve_session(db, token) if token else None
    if session is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Bitte anmelden.")
    if request.method not in SAFE_METHODS:
        given = request.headers.get(CSRF_HEADER, "")
        if not tokens.tokens_match(session.csrf_token, given):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "CSRF-Prüfung fehlgeschlagen.")
    return session


def current_user(session: UserSession = Depends(current_session)) -> User:
    return session.user


def require_roles(*allowed: Role) -> Callable[..., User]:
    """Allow users holding at least one of the given roles."""

    def dependency(user: User = Depends(current_user)) -> User:
        if user.roles.isdisjoint(allowed):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Dafür fehlt dir die Berechtigung.")
        return user

    return dependency
