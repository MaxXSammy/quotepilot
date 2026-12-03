from sqlalchemy import select
from sqlalchemy.orm import Session

from app.repositories.models import Supplier, Tender


def list_all(db: Session) -> list[Tender]:
    return list(db.scalars(select(Tender).order_by(Tender.id)))


def get(db: Session, tender_id: int) -> Tender | None:
    return db.get(Tender, tender_id)


def get_by_sample_key(db: Session, key: str) -> Tender | None:
    return db.scalar(select(Tender).where(Tender.sample_key == key))


def get_supplier(db: Session, name: str) -> Supplier | None:
    return db.scalar(select(Supplier).where(Supplier.name == name))
