from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.infra.database.session_info import AFTER_COMMIT_CALLBACKS
from src.modules.outbox.application.decorator import task
from src.modules.outbox.infra.database.repositories.task_outbox import TaskOutboxRepository


@task
async def sample_task(x: int) -> None: ...


@task(run_after_minutes=10)
async def delayed_sample_task(x: int) -> None: ...


def _mock_session() -> MagicMock:
    session = MagicMock()
    session.flush = AsyncMock()
    session.info = {}
    return session


class TestTaskOutboxRepository:
    async def test_enqueue_creates_model_with_task_name_and_payload(self):
        dispatcher = AsyncMock()
        session = _mock_session()
        repo = TaskOutboxRepository(session=session, dispatcher=dispatcher)

        created = await repo.enqueue(sample_task, payload={"x": 42})

        session.add.assert_called_once()
        added = session.add.call_args.args[0]
        assert added.task_name == sample_task.task_name
        assert added.payload == {"x": 42}
        assert added.run_at is None
        assert created is added
        [cb] = session.info[AFTER_COMMIT_CALLBACKS]
        await cb()
        dispatcher.assert_awaited_once()
        dispatched_model = dispatcher.call_args.args[0]
        assert dispatched_model.task_name == sample_task.task_name

    async def test_enqueue_defaults_to_empty_payload(self):
        dispatcher = AsyncMock()
        session = _mock_session()
        repo = TaskOutboxRepository(session=session, dispatcher=dispatcher)

        await repo.enqueue(sample_task)

        added = session.add.call_args.args[0]
        assert added.payload == {}
        [cb] = session.info[AFTER_COMMIT_CALLBACKS]
        await cb()
        dispatcher.assert_awaited_once()
        dispatched_model = dispatcher.call_args.args[0]
        assert dispatched_model.task_name == sample_task.task_name

    async def test_enqueue_with_offset_sets_run_at(self):
        dispatcher = AsyncMock()
        session = _mock_session()
        repo = TaskOutboxRepository(session=session, dispatcher=dispatcher)

        before = datetime.now(UTC)
        await repo.enqueue(delayed_sample_task, payload={"x": 1})
        after = datetime.now(UTC)

        added = session.add.call_args.args[0]
        assert added.run_at is not None
        # run_at should sit within [before + 10min, after + 10min]
        assert before + timedelta(minutes=10) <= added.run_at <= after + timedelta(minutes=10)
        [cb] = session.info[AFTER_COMMIT_CALLBACKS]
        await cb()
        dispatcher.assert_awaited_once()
        dispatched_model = dispatcher.call_args.args[0]
        assert dispatched_model.task_name == delayed_sample_task.task_name

    async def test_enqueue_rejects_undecorated_function(self):
        async def plain_fn() -> None: ...

        repo = TaskOutboxRepository(session=_mock_session(), dispatcher=AsyncMock())

        with pytest.raises(ValueError, match="not decorated with @task"):
            await repo.enqueue(plain_fn)

    async def test_enqueue_registers_one_after_commit_callback(self):
        session = _mock_session()
        repo = TaskOutboxRepository(session=session, dispatcher=AsyncMock())

        await repo.enqueue(sample_task, payload={"x": 1})

        callbacks = session.info.get(AFTER_COMMIT_CALLBACKS, [])
        assert len(callbacks) == 1

    async def test_enqueue_callback_calls_dispatcher_with_model(self):
        dispatcher = AsyncMock()
        session = _mock_session()
        repo = TaskOutboxRepository(session=session, dispatcher=dispatcher)

        await repo.enqueue(sample_task, payload={"x": 99})

        [cb] = session.info[AFTER_COMMIT_CALLBACKS]
        await cb()
        dispatcher.assert_awaited_once()
        dispatched_model = dispatcher.call_args.args[0]
        assert dispatched_model.task_name == sample_task.task_name
