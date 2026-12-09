from unittest.mock import AsyncMock

import pytest
from sqlalchemy import select

from src.modules.outbox.application.decorator import task
from src.modules.outbox.infra.database.models.task_outbox import TaskOutboxModel
from src.modules.outbox.infra.database.repositories.task_outbox import TaskOutboxRepository


@task
async def example_task(user_id: int) -> None:
    """Sample task — never executed in tests, just enqueued."""


@task(run_after_minutes=15)
async def delayed_example_task(user_id: int) -> None:
    """Sample delayed task."""


class TestPostCommitDispatch:
    async def test_dispatcher_called_after_commit(self, uow_factory, container, session):
        dispatcher = AsyncMock()
        uow = uow_factory(container, dispatcher)

        async with uow as u:
            outbox = u.get_repository(TaskOutboxRepository)
            await outbox.enqueue(example_task, payload={"user_id": 2})

        dispatcher.assert_awaited_once()
        dispatched = dispatcher.call_args.args[0]
        assert dispatched.task_name == example_task.task_name

    async def test_dispatcher_not_called_on_rollback(self, uow_factory, container, session):
        dispatcher = AsyncMock()
        uow = uow_factory(container, dispatcher)

        with pytest.raises(RuntimeError):
            async with uow as u:
                outbox = u.get_repository(TaskOutboxRepository)
                await outbox.enqueue(example_task, payload={"user_id": 3})
                raise RuntimeError("rollback")

        dispatcher.assert_not_awaited()

    async def test_dispatcher_failure_does_not_affect_persistence(
        self, uow_factory, container, session
    ):
        dispatcher = AsyncMock(side_effect=Exception("queue unavailable"))
        uow = uow_factory(container, dispatcher)

        async with uow as u:
            outbox = u.get_repository(TaskOutboxRepository)
            await outbox.enqueue(example_task, payload={"user_id": 4})

        dispatcher.assert_awaited_once()
        rows = (await session.execute(select(TaskOutboxModel))).scalars().all()
        assert any(r.payload == {"user_id": 4} for r in rows)
