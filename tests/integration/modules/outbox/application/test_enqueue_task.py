from datetime import UTC, datetime, timedelta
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


class TestEnqueueTask:
    async def test_enqueue_persists_when_uow_commits(self, uow_factory, container, session):
        uow = uow_factory(container, AsyncMock())

        async with uow as u:
            outbox = u.get_repository(TaskOutboxRepository)
            await outbox.enqueue(example_task, payload={"user_id": 1})

        rows = (await session.execute(select(TaskOutboxModel))).scalars().all()
        assert len(rows) == 1
        assert rows[0].task_name == example_task.task_name
        assert rows[0].payload == {"user_id": 1}
        assert rows[0].processed_at is None
        assert rows[0].run_at is None
        assert rows[0].attempts == 0

    async def test_enqueue_rolls_back_when_uow_raises(self, uow_factory, container, session):
        uow = uow_factory(container, AsyncMock())

        with pytest.raises(RuntimeError, match="boom"):
            async with uow:
                outbox = uow.get_repository(TaskOutboxRepository)
                await outbox.enqueue(example_task, payload={"user_id": 1})
                raise RuntimeError("boom")

        rows = (await session.execute(select(TaskOutboxModel))).scalars().all()
        assert len(rows) == 0

    async def test_enqueue_persists_run_at_when_task_has_offset(
        self, uow_factory, container, session
    ):
        uow = uow_factory(container, AsyncMock())

        before = datetime.now(UTC)
        async with uow as u:
            outbox = u.get_repository(TaskOutboxRepository)
            await outbox.enqueue(delayed_example_task, payload={"user_id": 7})
        after = datetime.now(UTC)

        rows = (
            (
                await session.execute(
                    select(TaskOutboxModel).where(
                        TaskOutboxModel.task_name == delayed_example_task.task_name
                    )
                )
            )
            .scalars()
            .all()
        )
        assert len(rows) == 1
        assert rows[0].run_at is not None
        assert before + timedelta(minutes=15) <= rows[0].run_at <= after + timedelta(minutes=15)
