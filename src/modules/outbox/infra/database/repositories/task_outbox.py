from collections.abc import Awaitable, Callable, Collection
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.infra.database.decorators import repository_error_handler
from src.infra.database.repositories.write import BaseWriteRepository
from src.infra.database.session_info import register_after_commit
from src.infra.observability.propagation import inject_context
from src.modules.outbox.infra.database.models.task_outbox import TaskOutboxModel

Dispatcher = Callable[[TaskOutboxModel], Awaitable[None]]


class TaskOutboxRepository(BaseWriteRepository[TaskOutboxModel]):
    def __init__(self, session: AsyncSession, dispatcher: Dispatcher) -> None:
        super().__init__(TaskOutboxModel, session)
        self._dispatcher = dispatcher

    @repository_error_handler
    async def enqueue(
        self,
        fn: Callable[..., Awaitable[Any]],
        payload: dict[str, Any] | None = None,
    ) -> TaskOutboxModel:
        task_name: Any | None = getattr(fn, "task_name", None)
        if task_name is None:
            raise ValueError(
                f"{fn!r} is not decorated with @task. Apply @task to register it before enqueueing."
            )

        run_after_minutes = getattr(fn, "run_after_minutes", None)
        run_at: datetime | None = None
        if run_after_minutes is not None:
            run_at = datetime.now(UTC) + timedelta(minutes=run_after_minutes)

        model = await self.create(
            TaskOutboxModel(
                task_name=task_name,
                payload=payload or {},
                run_at=run_at,
                trace_context=inject_context(),
            )
        )

        register_after_commit(self._session, lambda: self._dispatcher(model))

        return model

    @repository_error_handler
    async def due_ids(
        self, now: datetime, exclude: Collection[int] = (), limit: int = 50
    ) -> list[int]:
        """Pending tasks whose time has come (`run_at` empty or past), oldest first."""
        stmt = (
            select(TaskOutboxModel.id)
            .where(
                TaskOutboxModel.processed_at.is_(None),
                or_(TaskOutboxModel.run_at.is_(None), TaskOutboxModel.run_at <= now),
            )
            .order_by(TaskOutboxModel.id)
            .limit(limit)
        )
        if exclude:
            stmt = stmt.where(TaskOutboxModel.id.not_in(exclude))
        return list((await self._session.scalars(stmt)).all())

    @repository_error_handler
    async def claim(self, task_id: int) -> TaskOutboxModel | None:
        """Lock a pending task until the transaction ends; None if it is processed, missing,
        or locked by another worker (`FOR UPDATE SKIP LOCKED`)."""
        stmt = (
            select(TaskOutboxModel)
            .where(TaskOutboxModel.id == task_id, TaskOutboxModel.processed_at.is_(None))
            .with_for_update(skip_locked=True)
        )
        return (await self._session.scalars(stmt)).one_or_none()

    @repository_error_handler
    async def mark_processed(self, model: TaskOutboxModel, at: datetime) -> None:
        model.processed_at = at
        await self._session.flush()

    @repository_error_handler
    async def mark_failed(self, model: TaskOutboxModel, error: str) -> None:
        """Count the attempt and keep the error; the task stays pending."""
        model.attempts += 1
        model.error = error
        await self._session.flush()
