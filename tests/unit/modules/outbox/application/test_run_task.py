"""RunTask: run one stored task, by id, and store its outcome."""

from datetime import UTC, datetime
from typing import Any

import pytest

from src.infra.observability.flow import current_end2end_id, start_flow
from src.infra.observability.propagation import inject_context
from src.modules.outbox.application.run_task import RunTask, TaskRun
from src.types.errors import ApplicationError
from tests.fakes.otel import RecordedSpans
from tests.fakes.outbox import FakeTaskStore
from tests.fakes.uow import FakeUnitOfWork


class RecordingTasks:
    """A task registry with one task that records its calls and one that always fails."""

    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []
        self.end2end_ids: list[str | None] = []

    async def record(self, **payload: Any) -> None:
        self.calls.append(payload)
        self.end2end_ids.append(current_end2end_id())

    async def fail(self, **payload: Any) -> None:
        raise RuntimeError("Partner answered 503")

    def registry(self) -> dict[str, Any]:
        return {"tests.record": self.record, "tests.fail": self.fail}


@pytest.fixture
def tasks() -> RecordingTasks:
    return RecordingTasks()


def run_task(uow: FakeUnitOfWork, tasks: RecordingTasks) -> RunTask:
    return RunTask(uow=uow, tasks=tasks.registry())


async def test_runs_the_task_with_its_payload_and_marks_it_processed(
    uow: FakeUnitOfWork, store: FakeTaskStore, tasks: RecordingTasks
) -> None:
    row = store.add("tests.record", {"partner_id": 7})

    result = await run_task(uow, tasks).perform(task_id=row.id)

    assert result.unwrap() == TaskRun(row.id, "tests.record", "processed", None)
    assert tasks.calls == [{"partner_id": 7}]
    assert row.processed_at is not None
    assert uow.committed


async def test_a_failing_task_stays_pending_with_its_error_and_attempt(
    uow: FakeUnitOfWork, store: FakeTaskStore, tasks: RecordingTasks
) -> None:
    row = store.add("tests.fail")

    result = await run_task(uow, tasks).perform(task_id=row.id)

    error = "RuntimeError: Partner answered 503"
    assert result.unwrap() == TaskRun(row.id, "tests.fail", "failed", error)
    assert (row.processed_at, row.attempts, row.error) == (None, 1, error)
    assert uow.committed  # the failure is stored, not rolled back


async def test_an_unknown_task_is_never_run_and_fails(
    uow: FakeUnitOfWork, store: FakeTaskStore, tasks: RecordingTasks
) -> None:
    row = store.add("tests.renamed_since")

    result = await run_task(uow, tasks).perform(task_id=row.id)

    assert result.unwrap().outcome == "failed"
    assert row.error == "unknown task: tests.renamed_since"
    assert tasks.calls == []


@pytest.mark.parametrize("state", ["processed", "locked", "missing"])
async def test_a_task_it_cannot_claim_is_skipped(
    uow: FakeUnitOfWork, store: FakeTaskStore, tasks: RecordingTasks, state: str
) -> None:
    row = store.add("tests.record")
    if state == "processed":
        await store.mark_processed(row, at=datetime.now(UTC))
    elif state == "locked":
        store.locked.add(row.id)
    task_id = row.id if state != "missing" else 999

    result = await run_task(uow, tasks).perform(task_id=task_id)

    assert result.unwrap() == TaskRun(task_id, None, "skipped", None)
    assert tasks.calls == []


async def test_the_task_continues_the_flow_that_enqueued_it(
    uow: FakeUnitOfWork, store: FakeTaskStore, tasks: RecordingTasks
) -> None:
    with start_flow("example.create_note", "cli", end2end_id="enqueuer-42"):
        carrier = inject_context()
    row = store.add("tests.record", trace_context=carrier)

    await run_task(uow, tasks).perform(task_id=row.id)

    assert tasks.end2end_ids == ["enqueuer-42"]


async def test_the_task_runs_as_its_own_flow(
    uow: FakeUnitOfWork, store: FakeTaskStore, tasks: RecordingTasks, spans: RecordedSpans
) -> None:
    row = store.add("tests.record")

    await run_task(uow, tasks).perform(task_id=row.id)

    flow = spans.named("flow tests.record")
    assert flow.attributes is not None
    assert (flow.attributes["flow.name"], flow.attributes["flow.entrypoint"]) == (
        "tests.record",
        "task",
    )


async def test_an_unexpected_error_rolls_back_and_raises(
    uow: FakeUnitOfWork, store: FakeTaskStore, tasks: RecordingTasks
) -> None:
    row = store.add("tests.record")

    async def broken_claim(task_id: int) -> None:
        raise ConnectionError("database is gone")

    store.claim = broken_claim  # type: ignore[method-assign]

    with pytest.raises(ApplicationError):
        await run_task(uow, tasks).perform(task_id=row.id)
    assert uow.rolled_back
