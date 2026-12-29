"""RunPendingTasks: drain the due tasks, each at most once per run."""

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from src.modules.outbox.application.run_pending_tasks import PendingTasksRun, RunPendingTasks
from src.modules.outbox.application.run_task import RunTask, TaskRun
from src.types.errors import ApplicationError
from tests.fakes.outbox import FakeTaskStore
from tests.fakes.uow import FakeUnitOfWork


def worker(uow: FakeUnitOfWork, tasks: dict[str, Any]) -> RunPendingTasks:
    return RunPendingTasks(uow=uow, run_task=RunTask(uow=uow, tasks=tasks))


async def test_runs_every_due_task_once_and_reports_each(
    uow: FakeUnitOfWork, store: FakeTaskStore
) -> None:
    ran: list[int] = []

    async def ok(n: int) -> None:
        ran.append(n)

    async def ko() -> None:
        raise ValueError("bad file")

    first, failing, second = store.add("ok", {"n": 1}), store.add("ko"), store.add("ok", {"n": 2})
    store.add("ok", {"n": 3}, run_at=datetime.now(UTC) + timedelta(hours=1))  # not yet

    result = await worker(uow, {"ok": ok, "ko": ko}).perform()

    assert ran == [1, 2]
    assert result.unwrap() == PendingTasksRun(
        (
            TaskRun(first.id, "ok", "processed", None),
            TaskRun(failing.id, "ko", "failed", "ValueError: bad file"),
            TaskRun(second.id, "ok", "processed", None),
        )
    )
    assert failing.attempts == 1  # tried once in this run, still pending for the next


async def test_tasks_enqueued_during_the_run_are_run_too(
    uow: FakeUnitOfWork, store: FakeTaskStore
) -> None:
    ran: list[str] = []

    async def search() -> None:
        ran.append("search")
        store.add("download")  # like a sync task enqueuing downloads

    async def download() -> None:
        ran.append("download")

    store.add("search")

    result = await worker(uow, {"search": search, "download": download}).perform()

    assert ran == ["search", "download"]
    assert result.unwrap().processed == 2


async def test_limit_stops_after_that_many_tasks(uow: FakeUnitOfWork, store: FakeTaskStore) -> None:
    async def ok() -> None: ...

    for _ in range(3):
        store.add("ok")

    result = await worker(uow, {"ok": ok}).perform(limit=2)

    assert len(result.unwrap().runs) == 2
    assert [row.processed_at is not None for row in store.rows.values()] == [True, True, False]


async def test_counts_by_outcome() -> None:
    run = PendingTasksRun(
        (
            TaskRun(1, "a", "processed", None),
            TaskRun(2, "a", "failed", "x"),
            TaskRun(3, None, "skipped", None),
            TaskRun(4, "a", "processed", None),
        )
    )

    assert (run.processed, run.failed, run.skipped) == (2, 1, 1)
    assert run.failures == (TaskRun(2, "a", "failed", "x"),)


async def test_an_unexpected_error_raises(uow: FakeUnitOfWork, store: FakeTaskStore) -> None:
    async def broken_due_ids(*args: Any, **kwargs: Any) -> list[int]:
        raise ConnectionError("database is gone")

    store.due_ids = broken_due_ids  # type: ignore[method-assign]

    with pytest.raises(ApplicationError):
        await worker(uow, {}).perform()
