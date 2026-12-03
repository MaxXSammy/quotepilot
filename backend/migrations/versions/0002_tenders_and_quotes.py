"""tenders, positions, rates, suppliers, quotes and their values"""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def _parent(column: str, table: str, **kwargs: object) -> sa.Column:
    return sa.Column(column, sa.Integer, sa.ForeignKey(f"{table}.id", ondelete="CASCADE"), **kwargs)


def upgrade() -> None:
    op.create_table(
        "tender",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("sample_key", sa.String(50), unique=True),
        sa.Column("skonto_enabled", sa.Boolean, nullable=False),
        sa.Column("weight_price", sa.Integer, nullable=False),
        sa.Column("weight_lead_time", sa.Integer, nullable=False),
        sa.Column("weight_payment", sa.Integer, nullable=False),
        sa.Column("weight_quality", sa.Integer, nullable=False),
        sa.Column("ko_max_lead_days", sa.Integer),
        sa.Column("ko_min_quality", sa.Integer),
        sa.Column("ko_require_iso9001", sa.Boolean, nullable=False),
        sa.Column("version", sa.Integer, nullable=False),
        sa.CheckConstraint(
            "weight_price + weight_lead_time + weight_payment + weight_quality = 100",
            name="ck_tender_weights",
        ),
    )
    op.create_table(
        "position",
        sa.Column("id", sa.Integer, primary_key=True),
        _parent("tender_id", "tender", nullable=False),
        sa.Column("number", sa.Integer, nullable=False),
        sa.Column("article", sa.String(200), nullable=False),
        sa.Column("quantity", sa.Integer, nullable=False),
        sa.Column("unit", sa.String(20), nullable=False),
        sa.UniqueConstraint("tender_id", "number", name="uq_position_number"),
        sa.CheckConstraint("quantity > 0", name="ck_position_quantity"),
    )
    op.create_table(
        "fx_rate",
        sa.Column("id", sa.Integer, primary_key=True),
        _parent("tender_id", "tender", nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("rate", sa.String(40), nullable=False),
        sa.Column("rate_date", sa.Date, nullable=False),
        sa.UniqueConstraint("tender_id", "currency", name="uq_fx_rate_currency"),
    )
    op.create_table(
        "supplier",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("name", sa.String(200), nullable=False, unique=True),
        sa.Column("fictitious", sa.Boolean, nullable=False),
    )
    op.create_table(
        "quote",
        sa.Column("id", sa.Integer, primary_key=True),
        _parent("tender_id", "tender", nullable=False),
        sa.Column("supplier_id", sa.Integer, sa.ForeignKey("supplier.id"), nullable=False),
        sa.Column("quality_rating", sa.Integer),
        sa.Column("received_on", sa.Date),
        sa.UniqueConstraint("tender_id", "supplier_id", name="uq_quote_supplier"),
        sa.CheckConstraint("quality_rating BETWEEN 1 AND 5", name="ck_quote_quality"),
    )
    op.create_table(
        "field_value",
        sa.Column("id", sa.Integer, primary_key=True),
        _parent("quote_id", "quote", nullable=False),
        _parent("position_id", "position"),
        sa.Column("tier_no", sa.Integer),
        sa.Column("key", sa.String(40), nullable=False),
        sa.Column("value", sa.Text),
        sa.Column("origin", sa.String(20), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("review_reason", sa.String(40)),
        sa.CheckConstraint(
            "origin IN ('sample', 'offline', 'ollama', 'manual')", name="ck_field_value_origin"
        ),
        sa.CheckConstraint(
            "status IN ('verified', 'needs_review', 'corrected', 'manual')",
            name="ck_field_value_status",
        ),
    )
    op.create_index("ix_field_value_quote_id", "field_value", ["quote_id"])


def downgrade() -> None:
    for table in ("field_value", "quote", "supplier", "fx_rate", "position", "tender"):
        op.drop_table(table)
