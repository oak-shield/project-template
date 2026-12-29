"""add trace_context to outbox task

The flow that enqueued a task (W3C traceparent + baggage with the end2end id), so the outbox
worker continues the same trace and end2end id. Existing rows get an empty context.

Revision ID: 0002_outbox_trace_context
Revises: 0001_initial
Create Date: 2026-12-18 00:51:29.133729

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0002_outbox_trace_context"
down_revision: str | Sequence[str] | None = "0001_initial"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "outbox_task_outbox",
        sa.Column(
            "trace_context",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column("outbox_task_outbox", "trace_context")
