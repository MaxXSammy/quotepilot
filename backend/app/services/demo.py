from enum import StrEnum

from sqlalchemy.orm import Session

from app.domain.roles import Role
from app.repositories import users
from app.repositories.models import User
from app.security import passwords


class Persona(StrEnum):
    BUYER = "buyer"
    APPROVER = "approver"
    ADMIN = "admin"
    LEAD = "lead"


# All people are fictitious. ".example" is a reserved domain.
DEMO_USERS: dict[Persona, tuple[str, str, tuple[Role, ...]]] = {
    Persona.BUYER: ("erika@demo.quotepilot.example", "Erika Einkauf", (Role.BUYER,)),
    Persona.APPROVER: ("frank@demo.quotepilot.example", "Frank Freigabe", (Role.APPROVER,)),
    Persona.ADMIN: ("ada@demo.quotepilot.example", "Ada Admin", (Role.ADMIN,)),
    Persona.LEAD: (
        "toni@demo.quotepilot.example",
        "Toni Teamleitung",
        (Role.BUYER, Role.APPROVER),
    ),
}


def ensure_demo_users(db: Session) -> None:
    for email, name, roles in DEMO_USERS.values():
        if users.get_by_email(db, email) is None:
            # No usable password: these accounts only work through the demo login.
            users.add(
                db,
                email=email,
                display_name=name,
                password_hash=passwords.unusable_password_hash(),
                roles=roles,
            )
    db.commit()


def get_demo_user(db: Session, persona: Persona) -> User | None:
    return users.get_by_email(db, DEMO_USERS[persona][0])
