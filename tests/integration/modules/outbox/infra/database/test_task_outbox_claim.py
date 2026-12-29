"""TaskOutboxRepository against Postgres: what the worker reads and writes.

`due_ids` lists the pending tasks whose time has come; `claim` locks one for the run
(`FOR UPDATE SKIP LOCKED`), so two workers never run the same task; `mark_processed` and
`mark_failed` store the outcome.
"""

from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

import pytest_asyncio
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from src.modules.outbox.infra.database.models.task_outbox import TaskOutboxModel
from src.modules.outbox.infra.database.repositories.task_outbox import TaskOutboxRepository

NOW = datetime(2026, 12, 28, 12, 0, tzinfo=UTC)


async def _dispatch(_: TaskOutboxModel) -> None:
    return None


def _row(**fields: object) -> TaskOutboxModel:
    return TaskOutboxModel(
        **{"task_name": "tests.example", "payload": {}, "trace_context": {}, **fields}
    )


async def _store(session: AsyncSession, *rows: TaskOutboxModel) -> list[int]:
    session.add_all(rows)
    await session.flush()
    return [row.id for row in rows]


async def test_due_ids_are_the_pending_tasks_whose_time_has_come(session: AsyncSession) -> None:
    due, scheduled_past, failed_before = await _store(
        session,
        _row(),
        _row(run_at=NOW - timedelta(minutes=1)),
        _row(attempts=1, error="boom"),
    )
    await _store(
        session,
        _row(run_at=NOW + timedelta(minutes=1)),  # not yet
        _row(processed_at=NOW - timedelta(hours=1)),  # done
    )
    outbox = TaskOutboxRepository(session, dispatcher=_dispatch)

    assert await outbox.due_ids(NOW) == [due, scheduled_past, failed_before]


async def test_due_ids_leave_out_the_excluded_and_respect_the_limit(session: AsyncSession) -> None:
    first, second, third = await _store(session, _row(), _row(), _row())
    outbox = TaskOutboxRepository(session, dispatcher=_dispatch)

    assert await outbox.due_ids(NOW, exclude={first}, limit=1) == [second]
    assert await outbox.due_ids(NOW, exclude={first, second}) == [third]


async def test_claim_returns_a_pending_task_and_none_for_a_processed_one(
    session: AsyncSession,
) -> None:
    pending, processed = await _store(session, _row(payload={"x": 1}), _row(processed_at=NOW))
    outbox = TaskOutboxRepository(session, dispatcher=_dispatch)

    claimed = await outbox.claim(pending)

    assert claimed is not None
    assert claimed.payload == {"x": 1}
    assert await outbox.claim(processed) is None
    assert await outbox.claim(10**9) is None


async def test_mark_processed_and_mark_failed_store_the_outcome(session: AsyncSession) -> None:
    ok, ko = await _store(session, _row(), _row(attempts=1))
    outbox = TaskOutboxRepository(session, dispatcher=_dispatch)

    ok_row, ko_row = await outbox.claim(ok), await outbox.claim(ko)
    assert ok_row is not None and ko_row is not None
    await outbox.mark_processed(ok_row, at=NOW)
    await outbox.mark_failed(ko_row, error="Partner answered 503")
    session.expire_all()

    stored_ok = await session.get(TaskOutboxModel, ok)
    stored_ko = await session.get(TaskOutboxModel, ko)
    assert stored_ok is not None and stored_ok.processed_at == NOW
    assert stored_ko is not None
    assert (stored_ko.processed_at, stored_ko.attempts, stored_ko.error) == (
        None,
        2,
        "Partner answered 503",
    )


@pytest_asyncio.fixture
async def committed_task(database: AsyncEngine) -> AsyncIterator[int]:
    """One pending task committed for real: locks only exist between separate connections."""
    sessions = async_sessionmaker(database, expire_on_commit=False)
    async with sessions.begin() as session:
        (task_id,) = await _store(session, _row())
    yield task_id
    async with sessions.begin() as session:
        await session.execute(delete(TaskOutboxModel).where(TaskOutboxModel.id == task_id))


async def test_a_claimed_task_is_skipped_by_a_second_worker(
    database: AsyncEngine, committed_task: int
) -> None:
    sessions = async_sessionmaker(database, expire_on_commit=False)
    async with sessions.begin() as first, sessions.begin() as second:
        assert await TaskOutboxRepository(first, _dispatch).claim(committed_task) is not None

        assert await TaskOutboxRepository(second, _dispatch).claim(committed_task) is None
