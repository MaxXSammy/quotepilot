from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    JSON,
    CheckConstraint,
    ForeignKey,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.domain.roles import Role
from app.repositories.database import Base, DecimalText, UtcDateTime


class User(Base):
    __tablename__ = "user"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True)
    display_name: Mapped[str] = mapped_column(String(100))
    password_hash: Mapped[str] = mapped_column(String(255))
    active: Mapped[bool] = mapped_column(default=True)

    role_links: Mapped[list["UserRole"]] = relationship(
        cascade="all, delete-orphan", lazy="selectin"
    )

    @property
    def roles(self) -> set[Role]:
        return {Role(link.role) for link in self.role_links}


class UserRole(Base):
    __tablename__ = "user_role"
    __table_args__ = (
        CheckConstraint("role IN ('buyer', 'approver', 'admin')", name="ck_user_role_role"),
    )

    user_id: Mapped[int] = mapped_column(
        ForeignKey("user.id", ondelete="CASCADE"), primary_key=True
    )
    role: Mapped[str] = mapped_column(String(20), primary_key=True)


class UserSession(Base):
    __tablename__ = "session"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("user.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    csrf_token: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[datetime] = mapped_column(UtcDateTime)

    user: Mapped[User] = relationship(lazy="joined")


class Tender(Base):
    __tablename__ = "tender"
    __table_args__ = (
        CheckConstraint(
            "weight_price + weight_lead_time + weight_payment + weight_quality = 100",
            name="ck_tender_weights",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    # Set for tenders created from invented sample data.
    sample_key: Mapped[str | None] = mapped_column(String(50), unique=True)
    skonto_enabled: Mapped[bool] = mapped_column(default=True)
    weight_price: Mapped[int]
    weight_lead_time: Mapped[int]
    weight_payment: Mapped[int]
    weight_quality: Mapped[int]
    ko_max_lead_days: Mapped[int | None]
    ko_min_quality: Mapped[int | None]
    ko_require_iso9001: Mapped[bool] = mapped_column(default=False)
    version: Mapped[int] = mapped_column(default=1)

    positions: Mapped[list["Position"]] = relationship(
        cascade="all, delete-orphan", order_by="Position.number"
    )
    fx_rates: Mapped[list["FxRate"]] = relationship(
        cascade="all, delete-orphan", order_by="FxRate.currency"
    )
    quotes: Mapped[list["Quote"]] = relationship(cascade="all, delete-orphan", order_by="Quote.id")
    # Loaded with the tender, because it decides whether anything may still change.
    decision: Mapped["Decision | None"] = relationship(
        cascade="all, delete-orphan", lazy="selectin"
    )

    # Two people cannot overwrite each other unnoticed.
    __mapper_args__ = {"version_id_col": version}


class Position(Base):
    __tablename__ = "position"
    __table_args__ = (
        UniqueConstraint("tender_id", "number", name="uq_position_number"),
        CheckConstraint("quantity > 0", name="ck_position_quantity"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    tender_id: Mapped[int] = mapped_column(ForeignKey("tender.id", ondelete="CASCADE"))
    number: Mapped[int]
    article: Mapped[str] = mapped_column(String(200))
    quantity: Mapped[int]
    unit: Mapped[str] = mapped_column(String(20))


class FxRate(Base):
    __tablename__ = "fx_rate"
    __table_args__ = (UniqueConstraint("tender_id", "currency", name="uq_fx_rate_currency"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    tender_id: Mapped[int] = mapped_column(ForeignKey("tender.id", ondelete="CASCADE"))
    currency: Mapped[str] = mapped_column(String(3))
    # Foreign units for one EUR.
    rate: Mapped[Decimal] = mapped_column(DecimalText)
    rate_date: Mapped[date]


class Supplier(Base):
    __tablename__ = "supplier"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200), unique=True)
    fictitious: Mapped[bool] = mapped_column(default=False)


class Quote(Base):
    __tablename__ = "quote"
    __table_args__ = (
        UniqueConstraint("tender_id", "supplier_id", name="uq_quote_supplier"),
        CheckConstraint("quality_rating BETWEEN 1 AND 5", name="ck_quote_quality"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    tender_id: Mapped[int] = mapped_column(ForeignKey("tender.id", ondelete="CASCADE"))
    supplier_id: Mapped[int] = mapped_column(ForeignKey("supplier.id"))
    quality_rating: Mapped[int | None]
    received_on: Mapped[date | None]

    supplier: Mapped[Supplier] = relationship(lazy="joined")
    values: Mapped[list["FieldValue"]] = relationship(
        cascade="all, delete-orphan", order_by="FieldValue.id", lazy="selectin"
    )
    documents: Mapped[list["Document"]] = relationship(
        cascade="all, delete-orphan", order_by="Document.id", lazy="selectin"
    )


class FieldValue(Base):
    """One value of a quote. Sample data, parsers, models and people all write this table."""

    __tablename__ = "field_value"
    __table_args__ = (
        CheckConstraint(
            "origin IN ('sample', 'offline', 'ollama', 'manual')", name="ck_field_value_origin"
        ),
        CheckConstraint(
            "status IN ('verified', 'needs_review', 'corrected', 'manual')",
            name="ck_field_value_status",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    quote_id: Mapped[int] = mapped_column(ForeignKey("quote.id", ondelete="CASCADE"), index=True)
    # Empty for values of the whole quote, such as freight.
    position_id: Mapped[int | None] = mapped_column(ForeignKey("position.id", ondelete="CASCADE"))
    tier_no: Mapped[int | None]
    key: Mapped[str] = mapped_column(String(40))
    value: Mapped[str | None] = mapped_column(Text)
    origin: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(20))
    review_reason: Mapped[str | None] = mapped_column(String(40))
    # Evidence: where the value was read, and what the text says there.
    document_id: Mapped[int | None] = mapped_column(
        ForeignKey("document.id", ondelete="SET NULL", name="fk_field_value_document")
    )
    locator: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    raw_text: Mapped[str | None] = mapped_column(Text)
    candidates: Mapped[list[str] | None] = mapped_column(JSON)
    # Kept when a person changes a value.
    original_value: Mapped[str | None] = mapped_column(Text)
    correction_reason: Mapped[str | None] = mapped_column(Text)
    corrected_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("user.id", name="fk_field_value_corrected_by")
    )


class Document(Base):
    __tablename__ = "document"
    __table_args__ = (CheckConstraint("kind IN ('pdf', 'xlsx', 'csv')", name="ck_document_kind"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    quote_id: Mapped[int] = mapped_column(ForeignKey("quote.id", ondelete="CASCADE"), index=True)
    filename: Mapped[str] = mapped_column(String(200))
    kind: Mapped[str] = mapped_column(String(10))
    sha256: Mapped[str] = mapped_column(String(64))
    size: Mapped[int]
    # Kept in the database: one file to back up, and no paths built from user input.
    content: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)
    parsed: Mapped[dict[str, Any]] = mapped_column(JSON)
    flags: Mapped[list[dict[str, Any]]] = mapped_column(JSON)
    uploaded_at: Mapped[datetime] = mapped_column(UtcDateTime)

    runs: Mapped[list["ExtractionRun"]] = relationship(cascade="all, delete-orphan")


class ExtractionRun(Base):
    __tablename__ = "extraction_run"

    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(
        ForeignKey("document.id", ondelete="CASCADE"), index=True
    )
    mode: Mapped[str] = mapped_column(String(20))
    model: Mapped[str | None] = mapped_column(String(100))
    hardware: Mapped[str | None] = mapped_column(String(200))
    duration_ms: Mapped[int]
    raw_result: Mapped[list[dict[str, Any]]] = mapped_column(JSON)


class Contributor(Base):
    """Who shaped a tender. Needed for the four-eyes rule."""

    __tablename__ = "contributor"

    tender_id: Mapped[int] = mapped_column(
        ForeignKey("tender.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[int] = mapped_column(ForeignKey("user.id"), primary_key=True)


class Decision(Base):
    """At most one per tender: a rejected one is revised, an approved one is final."""

    __tablename__ = "decision"
    __table_args__ = (
        UniqueConstraint("tender_id", name="uq_decision_tender"),
        CheckConstraint(
            "status IN ('draft', 'submitted', 'approved', 'rejected')", name="ck_decision_status"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    tender_id: Mapped[int] = mapped_column(ForeignKey("tender.id", ondelete="CASCADE"))
    quote_id: Mapped[int] = mapped_column(ForeignKey("quote.id"))
    justification: Mapped[str] = mapped_column(Text)
    risks: Mapped[str] = mapped_column(Text)
    assumptions: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20))
    # The calculation as it was submitted. Approval is about exactly this.
    snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSON(none_as_null=True))
    version: Mapped[int] = mapped_column(default=1)

    __mapper_args__ = {"version_id_col": version}


class AuditEntry(Base):
    """Append-only; database triggers refuse updates and deletes."""

    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(primary_key=True)
    at: Mapped[datetime] = mapped_column(UtcDateTime)
    user_id: Mapped[int] = mapped_column(ForeignKey("user.id"))
    tender_id: Mapped[int] = mapped_column(index=True)
    action: Mapped[str] = mapped_column(String(40))
    entity: Mapped[str] = mapped_column(String(40))
    entity_id: Mapped[int]
    subject: Mapped[str] = mapped_column(String(300))
    before: Mapped[dict[str, Any] | None] = mapped_column(JSON(none_as_null=True))
    after: Mapped[dict[str, Any] | None] = mapped_column(JSON(none_as_null=True))
