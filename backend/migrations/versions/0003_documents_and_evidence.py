"""documents, extraction runs, contributors and the evidence of each value"""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "document",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column(
            "quote_id", sa.Integer, sa.ForeignKey("quote.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("filename", sa.String(200), nullable=False),
        sa.Column("kind", sa.String(10), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("size", sa.Integer, nullable=False),
        sa.Column("content", sa.LargeBinary, nullable=False),
        sa.Column("parsed", sa.JSON, nullable=False),
        sa.Column("flags", sa.JSON, nullable=False),
        sa.Column("uploaded_at", sa.DateTime, nullable=False),
        sa.CheckConstraint("kind IN ('pdf', 'xlsx', 'csv')", name="ck_document_kind"),
    )
    op.create_index("ix_document_quote_id", "document", ["quote_id"])
    op.create_table(
        "extraction_run",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column(
            "document_id",
            sa.Integer,
            sa.ForeignKey("document.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("mode", sa.String(20), nullable=False),
        sa.Column("model", sa.String(100)),
        sa.Column("hardware", sa.String(200)),
        sa.Column("duration_ms", sa.Integer, nullable=False),
        sa.Column("raw_result", sa.JSON, nullable=False),
    )
    op.create_index("ix_extraction_run_document_id", "extraction_run", ["document_id"])
    op.create_table(
        "contributor",
        sa.Column(
            "tender_id",
            sa.Integer,
            sa.ForeignKey("tender.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("user_id", sa.Integer, sa.ForeignKey("user.id"), primary_key=True),
    )
    with op.batch_alter_table("field_value") as table:
        table.add_column(
            sa.Column(
                "document_id",
                sa.Integer,
                sa.ForeignKey("document.id", ondelete="SET NULL", name="fk_field_value_document"),
            )
        )
        table.add_column(sa.Column("locator", sa.JSON))
        table.add_column(sa.Column("raw_text", sa.Text))
        table.add_column(sa.Column("candidates", sa.JSON))
        table.add_column(sa.Column("original_value", sa.Text))
        table.add_column(sa.Column("correction_reason", sa.Text))
        table.add_column(
            sa.Column(
                "corrected_by_id",
                sa.Integer,
                sa.ForeignKey("user.id", name="fk_field_value_corrected_by"),
            )
        )


def downgrade() -> None:
    with op.batch_alter_table("field_value") as table:
        for column in (
            "corrected_by_id",
            "correction_reason",
            "original_value",
            "candidates",
            "raw_text",
            "locator",
            "document_id",
        ):
            table.drop_column(column)
    op.drop_table("contributor")
    op.drop_table("extraction_run")
    op.drop_table("document")
