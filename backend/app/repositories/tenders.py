from sqlalchemy import select
from sqlalchemy.orm import Session

from app.repositories.models import Contributor, Supplier, Tender


def list_all(db: Session) -> list[Tender]:
    return list(db.scalars(select(Tender).order_by(Tender.id)))


def get(db: Session, tender_id: int) -> Tender | None:
    return db.get(Tender, tender_id)


def get_by_sample_key(db: Session, key: str) -> Tender | None:
    return db.scalar(select(Tender).where(Tender.sample_key == key))


def get_supplier(db: Session, name: str) -> Supplier | None:
    return db.scalar(select(Supplier).where(Supplier.name == name))


def is_contributor(db: Session, tender_id: int, user_id: int) -> bool:
    return db.get(Contributor, (tender_id, user_id)) is not None


def add_contributor(db: Session, tender_id: int, user_id: int) -> None:
    if db.get(Contributor, (tender_id, user_id)) is None:
        db.add(Contributor(tender_id=tender_id, user_id=user_id))
