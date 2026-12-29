from collections.abc import Mapping
from datetime import UTC, datetime

from src.infra.database.unit_of_work import UnitOfWork
from src.infra.observability.flow import current_end2end_id, start_flow
from src.infra.observability.propagation import continue_context
from src.modules.outbox.application.decorator import TaskFn
from src.modules.outbox.application.run_task.response import TaskRun
from src.modules.outbox.infra.database.repositories.task_outbox import TaskOutboxRepository
from src.types.decorators import error_handler
from src.types.result import Result, Success


class RunTask:
    """Run one stored task while holding its row lock, then store the outcome in the same
    transaction. A failing task is an outcome (`failed`, error and attempt stored, still
    pending), not an error of this use case."""

    def __init__(self, uow: UnitOfWork, tasks: Mapping[str, TaskFn]) -> None:
        self.__uow = uow
        self.__tasks = tasks

    @error_handler
    async def perform(self, task_id: int) -> Result[TaskRun, str]:
        async with self.__uow as uow:
            outbox = uow.get_repository(TaskOutboxRepository)
            row = await outbox.claim(task_id)
            if row is None:
                return Success(TaskRun(task_id, None, "skipped", None))

            fn = self.__tasks.get(row.task_name)
            if fn is None:
                error = f"unknown task: {row.task_name}"
                await outbox.mark_failed(row, error=error)
                return Success(TaskRun(task_id, row.task_name, "failed", error))

            try:
                # The task is its own flow, in the trace and end2end id of who enqueued it.
                with (
                    continue_context(row.trace_context),
                    start_flow(row.task_name, "task", current_end2end_id()),
                ):
                    await fn(**row.payload)
            except Exception as exc:  # start_flow already logged it with its stack
                error = f"{type(exc).__name__}: {exc}"
                await outbox.mark_failed(row, error=error)
                return Success(TaskRun(task_id, row.task_name, "failed", error))

            await outbox.mark_processed(row, at=datetime.now(UTC))
            return Success(TaskRun(task_id, row.task_name, "processed", None))
