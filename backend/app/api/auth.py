from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.api.deps import SESSION_COOKIE, current_session, get_db, get_settings
from app.api.schemas import DemoLoginRequest, LoginRequest, SessionOut, UserOut
from app.config import Settings
from app.repositories.models import UserSession
from app.services import auth, demo

router = APIRouter(prefix="/auth", tags=["auth"])


def _respond(response: Response, new: auth.NewSession, settings: Settings) -> SessionOut:
    response.set_cookie(
        SESSION_COOKIE,
        new.token,
        max_age=settings.session_hours * 3600,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
    )
    return SessionOut(user=UserOut.from_model(new.user), csrf_token=new.csrf_token)


def _drop_previous(request: Request, db: Session) -> None:
    if token := request.cookies.get(SESSION_COOKIE):
        auth.end_session(db, token)


@router.post("/login", response_model=SessionOut)
def login(
    body: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> SessionOut:
    try:
        new = auth.login(
            db,
            email=body.email,
            password=body.password,
            client_ip=request.client.host if request.client else "unknown",
            limiter=request.app.state.login_limiter,
            settings=settings,
        )
    except auth.TooManyAttempts as error:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Zu viele Anmeldeversuche. Bitte später erneut versuchen.",
            headers={"Retry-After": str(error.retry_after)},
        ) from error
    except auth.InvalidCredentials as error:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED, "E-Mail oder Passwort ist falsch."
        ) from error
    _drop_previous(request, db)
    return _respond(response, new, settings)


@router.post("/demo-login", response_model=SessionOut)
def demo_login(
    body: DemoLoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> SessionOut:
    user = demo.get_demo_user(db, body.persona) if settings.demo_mode else None
    if user is None or not user.active:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Nicht gefunden.")
    _drop_previous(request, db)
    return _respond(response, auth.start_session(db, user, settings), settings)


@router.get("/me", response_model=SessionOut)
def me(session: UserSession = Depends(current_session)) -> SessionOut:
    return SessionOut(user=UserOut.from_model(session.user), csrf_token=session.csrf_token)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    request: Request,
    response: Response,
    _session: UserSession = Depends(current_session),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> None:
    auth.end_session(db, request.cookies[SESSION_COOKIE])
    response.delete_cookie(
        SESSION_COOKIE, path="/", httponly=True, secure=settings.cookie_secure, samesite="lax"
    )
