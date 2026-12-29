"""E2E: `example create-note` enqueues a task per note; `outbox run` executes them, once."""

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncEngine

from src.modules.outbox.infra.database.models.task_outbox import TaskOutboxModel
from tests.e2e.conftest import RunCli


async def pending_tasks(engine: AsyncEngine) -> int:
    async with engine.connect() as conn:
        stmt = select(func.count()).where(TaskOutboxModel.processed_at.is_(None))
        return (await conn.execute(stmt)).scalar_one()


async def test_outbox_run_executes_the_enqueued_tasks_once(
    run_cli: RunCli, committed: AsyncEngine
) -> None:
    for title in ("first", "second"):
        exit_code, output = await run_cli("example", "create-note", "--title", title)
        assert exit_code == 0, output
    assert await pending_tasks(committed) == 2

    exit_code, output = await run_cli("outbox", "run")

    assert exit_code == 0, output
    assert "2 processed, 0 failed, 0 skipped" in output
    assert output.count("was created") == 2  # the effect of note_created
    assert await pending_tasks(committed) == 0

    exit_code, output = await run_cli("outbox", "run")

    assert exit_code == 0, output
    assert "nothing to run" in output
