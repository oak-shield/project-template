from datetime import UTC, datetime

from src.infra.database.unit_of_work import UnitOfWork
from src.modules.outbox.application.run_pending_tasks.response import PendingTasksRun
from src.modules.outbox.application.run_task import RunTask, TaskRun
from src.modules.outbox.infra.database.repositories.task_outbox import TaskOutboxRepository
from src.types.decorators import error_handler
from src.types.result import Result, Success

BATCH = 50


class RunPendingTasks:
    """Drain the outbox: run each due task (RunTask) until none is left. Tasks enqueued during
    the run are picked up; a task already tried in this run is not tried again, so a failing
    task never loops."""

    def __init__(self, uow: UnitOfWork, run_task: RunTask) -> None:
        self.__uow = uow
        self.__run_task = run_task

    @error_handler
    async def perform(self, limit: int | None = None) -> Result[PendingTasksRun, str]:
        runs: list[TaskRun] = []
        tried: set[int] = set()
        while limit is None or len(runs) < limit:
            batch = BATCH if limit is None else min(BATCH, limit - len(runs))
            async with self.__uow as uow:
                due = await uow.get_repository(TaskOutboxRepository).due_ids(
                    datetime.now(UTC), exclude=tried, limit=batch
                )
            if not due:
                break
            for task_id in due:
                tried.add(task_id)
                # RunTask has no expected Failure: a failing task is an outcome of its Success.
                runs.append((await self.__run_task.perform(task_id=task_id)).unwrap())
        return Success(PendingTasksRun(tuple(runs)))
