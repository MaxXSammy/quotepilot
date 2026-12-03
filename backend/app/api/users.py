from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_roles
from app.api.schemas import UserOut
from app.domain.roles import Role
from app.repositories import users

router = APIRouter(prefix="/users", tags=["users"])


@router.get("", response_model=list[UserOut], dependencies=[Depends(require_roles(Role.ADMIN))])
def list_users(db: Session = Depends(get_db)) -> list[UserOut]:
    return [UserOut.from_model(user) for user in users.list_all(db)]
