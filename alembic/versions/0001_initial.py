"""initial: outbox and example tables

Revision ID: 0001_initial
Revises:
Create Date: 2026-12-08 00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0001_initial"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "example_note",
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_example_note")),
    )
    op.create_table(
        "outbox_task_outbox",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("task_name", sa.String(), nullable=False),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("run_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_outbox_task_outbox")),
    )
    op.create_index(
        op.f("ix_outbox_task_outbox_processed_at"),
        "outbox_task_outbox",
        ["processed_at"],
        unique=False,
    )
    op.create_index(
        op.f("ix_outbox_task_outbox_run_at"), "outbox_task_outbox", ["run_at"], unique=False
    )
    op.create_index(
        op.f("ix_outbox_task_outbox_task_name"), "outbox_task_outbox", ["task_name"], unique=False
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f("ix_outbox_task_outbox_task_name"), table_name="outbox_task_outbox")
    op.drop_index(op.f("ix_outbox_task_outbox_run_at"), table_name="outbox_task_outbox")
    op.drop_index(op.f("ix_outbox_task_outbox_processed_at"), table_name="outbox_task_outbox")
    op.drop_table("outbox_task_outbox")
    op.drop_table("example_note")
