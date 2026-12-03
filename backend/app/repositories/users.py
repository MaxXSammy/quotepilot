from collections.abc import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.roles import Role
from app.repositories.models import User, UserRole


def normalize_email(email: str) -> str:
    return email.strip().lower()


def get_by_email(db: Session, email: str) -> User | None:
    return db.scalar(select(User).where(User.email == normalize_email(email)))


def list_all(db: Session) -> list[User]:
    return list(db.scalars(select(User).order_by(User.display_name)))


def add(
    db: Session, *, email: str, display_name: str, password_hash: str, roles: Iterable[Role]
) -> User:
    user = User(
        email=normalize_email(email),
        display_name=display_name,
        password_hash=password_hash,
        role_links=[UserRole(role=role.value) for role in sorted(set(roles))],
    )
    db.add(user)
    db.flush()
    return user
