"""E2E: `example create-note` run as a real CLI process against a real Postgres."""

import asyncio
import os
import sys
from pathlib import Path

from dotenv import dotenv_values
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncEngine

from src.modules.example.application.tasks import note_created
from src.modules.example.infra.database.models import NoteModel
from src.modules.outbox.infra.database.models.task_outbox import TaskOutboxModel

PROJECT_ROOT = Path(__file__).resolve().parents[4]


async def run_cli(*args: str) -> tuple[int, str]:
    env = {
        **os.environ,
        **{k: v for k, v in dotenv_values(PROJECT_ROOT / ".env.test").items() if v},
    }
    code = "from src.main_cli import create_cli; create_cli('.env.test')()"
    process = await asyncio.create_subprocess_exec(
        sys.executable,
        "-c",
        code,
        *args,
        cwd=PROJECT_ROOT,
        env=env,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT,
    )
    output, _ = await process.communicate()
    return process.returncode or 0, output.decode(errors="replace")


class TestCreateNoteCli:
    async def test_persists_note(self, database: AsyncEngine) -> None:
        exit_code, output = await run_cli("example", "create-note", "--title", "hello")

        assert exit_code == 0, output
        async with database.connect() as conn:
            rows = (await conn.execute(select(NoteModel))).all()
            tasks = (await conn.execute(select(TaskOutboxModel))).all()
        try:
            assert [row.title for row in rows] == ["hello"]
            assert str(rows[0].id) in output
            assert [(t.task_name, t.payload) for t in tasks] == [
                (note_created.task_name, {"note_id": str(rows[0].id)})
            ]
        finally:
            async with database.begin() as conn:
                await conn.execute(delete(NoteModel))
                await conn.execute(delete(TaskOutboxModel))

    async def test_empty_title_exits_with_error(self, database: AsyncEngine) -> None:
        exit_code, output = await run_cli("example", "create-note", "--title", " ")

        assert exit_code == 1
        assert "title must not be empty" in output
        async with database.connect() as conn:
            assert (await conn.execute(select(NoteModel))).all() == []
