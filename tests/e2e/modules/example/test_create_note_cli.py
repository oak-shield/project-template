"""E2E: `example create-note` run as a real CLI process against a real Postgres."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncEngine

from src.modules.example.application.tasks.note_created import note_created
from src.modules.example.infra.database.models import NoteModel
from src.modules.outbox.infra.database.models.task_outbox import TaskOutboxModel
from tests.e2e.conftest import RunCli


class TestCreateNoteCli:
    async def test_persists_note_and_its_task(
        self, run_cli: RunCli, committed: AsyncEngine
    ) -> None:
        exit_code, output = await run_cli("example", "create-note", "--title", "hello")

        assert exit_code == 0, output
        async with committed.connect() as conn:
            rows = (await conn.execute(select(NoteModel))).all()
            tasks = (await conn.execute(select(TaskOutboxModel))).all()
        assert [row.title for row in rows] == ["hello"]
        assert f"Created note {rows[0].id}" in output
        assert [(t.task_name, t.payload) for t in tasks] == [
            (note_created.task_name, {"note_id": str(rows[0].id)})
        ]

    async def test_empty_title_exits_with_error(
        self, run_cli: RunCli, committed: AsyncEngine
    ) -> None:
        exit_code, output = await run_cli("example", "create-note", "--title", " ")

        assert exit_code == 1
        assert "title must not be empty" in output
        async with committed.connect() as conn:
            assert (await conn.execute(select(NoteModel))).all() == []
