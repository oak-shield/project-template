from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from src.infra.database.session_info import AFTER_COMMIT_CALLBACKS
from src.modules.outbox.application.decorator import task
from src.modules.outbox.infra.database.repositories.task_outbox import TaskOutboxRepository
from tests.fakes.session import FakeSession, RecordingDispatcher


@task
async def sample_task(x: int) -> None: ...


@task(run_after_minutes=10)
async def delayed_sample_task(x: int) -> None: ...


def build() -> tuple[TaskOutboxRepository, FakeSession, RecordingDispatcher]:
    session = FakeSession()
    dispatcher = RecordingDispatcher()
    repo = TaskOutboxRepository(session=session, dispatcher=dispatcher)  # type: ignore[arg-type]
    return repo, session, dispatcher


async def run_after_commit(session: FakeSession) -> list[Any]:
    callbacks = session.info.get(AFTER_COMMIT_CALLBACKS, [])
    for callback in callbacks:
        await callback()
    return callbacks


class TestTaskOutboxRepository:
    async def test_enqueue_creates_model_with_task_name_and_payload(self):
        repo, session, _ = build()

        created = await repo.enqueue(sample_task, payload={"x": 42})

        [added] = session.added
        assert added.task_name == sample_task.task_name
        assert added.payload == {"x": 42}
        assert added.run_at is None
        assert created is added
        assert session.flushes == 1

    async def test_enqueue_defaults_to_empty_payload(self):
        repo, session, _ = build()

        await repo.enqueue(sample_task)

        [added] = session.added
        assert added.payload == {}

    async def test_enqueue_with_offset_sets_run_at(self):
        repo, session, _ = build()

        before = datetime.now(UTC)
        await repo.enqueue(delayed_sample_task, payload={"x": 1})
        after = datetime.now(UTC)

        [added] = session.added
        assert added.run_at is not None
        # run_at should sit within [before + 10min, after + 10min]
        assert before + timedelta(minutes=10) <= added.run_at <= after + timedelta(minutes=10)

    async def test_enqueue_rejects_undecorated_function(self):
        async def plain_fn() -> None: ...

        repo, session, _ = build()

        with pytest.raises(ValueError, match="not decorated with @task"):
            await repo.enqueue(plain_fn)
        assert session.added == []

    async def test_enqueue_registers_one_after_commit_callback(self):
        repo, session, dispatcher = build()

        await repo.enqueue(sample_task, payload={"x": 1})

        assert len(session.info[AFTER_COMMIT_CALLBACKS]) == 1
        assert dispatcher.dispatched == []  # nothing is dispatched before the commit

    async def test_after_commit_dispatches_the_enqueued_model(self):
        repo, session, dispatcher = build()

        created = await repo.enqueue(sample_task, payload={"x": 99})
        await run_after_commit(session)

        assert dispatcher.dispatched == [created]
