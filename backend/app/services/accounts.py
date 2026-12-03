from collections.abc import Iterable

from email_validator import EmailNotValidError, validate_email
from sqlalchemy.orm import Session

from app.domain.roles import Role
from app.repositories import users
from app.repositories.models import User
from app.security import passwords

MIN_PASSWORD_LENGTH = 12


class AccountError(ValueError):
    pass


def create_user(
    db: Session, *, email: str, display_name: str, password: str, roles: Iterable[Role]
) -> User:
    wanted = set(roles)
    try:
        address = validate_email(email, check_deliverability=False).normalized
    except EmailNotValidError as error:
        raise AccountError(f"Ungültige E-Mail-Adresse: {error}") from error
    if len(password) < MIN_PASSWORD_LENGTH:
        raise AccountError(f"Das Passwort braucht mindestens {MIN_PASSWORD_LENGTH} Zeichen.")
    if not wanted:
        raise AccountError("Mindestens eine Rolle ist nötig.")
    if users.get_by_email(db, address):
        raise AccountError("Diese E-Mail-Adresse ist bereits vergeben.")
    user = users.add(
        db,
        email=address,
        display_name=display_name.strip() or address,
        password_hash=passwords.hash_password(password),
        roles=wanted,
    )
    db.commit()
    return user
