from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from src.infra.database.decorators import repository_error_handler
from src.infra.database.repositories.write import BaseWriteRepository
from src.infra.database.session_info import register_after_commit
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
            )
        )

        register_after_commit(self._session, lambda: self._dispatcher(model))

        return model
