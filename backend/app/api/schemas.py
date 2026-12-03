from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.domain.roles import Role
from app.repositories.models import User
from app.services.demo import Persona


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=1024)


class DemoLoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    persona: Persona


class UserOut(BaseModel):
    id: int
    email: str
    display_name: str
    roles: list[Role]
    active: bool

    @classmethod
    def from_model(cls, user: User) -> "UserOut":
        return cls(
            id=user.id,
            email=user.email,
            display_name=user.display_name,
            roles=sorted(user.roles),
            active=user.active,
        )


class SessionOut(BaseModel):
    user: UserOut
    csrf_token: str


class AppConfig(BaseModel):
    demo_mode: bool
    # 0: the demo data is not reset on a schedule.
    demo_reset_hours: int
    extraction_mode: Literal["offline", "ollama"]
    # Only named in Ollama mode.
    model: str | None


class Health(BaseModel):
    status: Literal["ok"]
