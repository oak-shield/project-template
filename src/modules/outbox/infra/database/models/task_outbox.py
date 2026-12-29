from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, String, Text, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, declared_attr, mapped_column

from src.infra.database.models.timestamp import TimestampMixin
from src.modules.outbox.infra.database.models.base import OutboxModel


class TaskOutboxModel(OutboxModel, TimestampMixin):
    @declared_attr
    def __tablename__(cls) -> str:
        return f"{cls.get_table_prefix()}task_outbox"

    id: Mapped[int] = mapped_column(primary_key=True)
    task_name: Mapped[str] = mapped_column(String, index=True)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    # The flow that enqueued the task (W3C traceparent + baggage with the end2end id): the
    # worker continues it (src/infra/observability/propagation.py).
    trace_context: Mapped[dict[str, str]] = mapped_column(
        JSONB, default=dict, server_default=text("'{}'::jsonb")
    )
    attempts: Mapped[int] = mapped_column(default=0)
    error: Mapped[str | None] = mapped_column(Text, default=None, nullable=True)
    run_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        default=None,
        nullable=True,
        index=True,
    )
    processed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        default=None,
        nullable=True,
        index=True,
    )
