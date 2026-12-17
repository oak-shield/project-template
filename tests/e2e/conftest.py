"""E2E fixtures: the app and the CLI as a real process. Shared infra: tests/conftest.py.

`src` is imported inside the fixtures (see tests/conftest.py: the revert check).
"""

from __future__ import annotations

import asyncio
import os
import sys
from collections.abc import AsyncIterator, Awaitable, Callable
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
import pytest_asyncio
from dotenv import dotenv_values
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from tests.conftest import ENV_FILE

if TYPE_CHECKING:
    from fastapi import FastAPI

    from src.appcontainer import AppContainer

PROJECT_ROOT = Path(__file__).resolve().parents[2]

RunCli = Callable[..., Awaitable[tuple[int, str]]]


@pytest.fixture(scope="session")
def app(container: AppContainer) -> FastAPI:
    from src.main_api import create_app

    return create_app(env_file=ENV_FILE, container=container)


@pytest_asyncio.fixture
async def client(app: FastAPI, session: AsyncSession) -> AsyncIterator[AsyncClient]:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


@pytest.fixture
def cli(container: AppContainer, session: AsyncSession):
    """The Typer app in-process, sharing the test session."""
    from src.main_cli import create_cli

    return create_cli(container=container)


@pytest.fixture
def run_cli() -> RunCli:
    """Run the CLI as a real process: `await run_cli("example", "create-note", "--title", "x")`.

    `cassette`: a vcrpy cassette replayed inside the process (record_mode="none", localhost
    passes through), so no external site is called. `env` overrides `.env.test`.
    Returns (exit code, stdout + stderr).
    """

    async def run(
        *args: str, cassette: Path | None = None, env: dict[str, str] | None = None
    ) -> tuple[int, str]:
        main = "from src.main_cli import create_cli\n"
        if cassette is None:
            code = main + "create_cli('.env.test')()\n"
        else:
            code = (
                "import vcr\n" + main + "with vcr.VCR(record_mode='none', ignore_localhost=True)"
                f".use_cassette({str(cassette)!r}):\n"
                "    create_cli('.env.test')()\n"
            )
        process_env = {
            **os.environ,
            **{k: v for k, v in dotenv_values(PROJECT_ROOT / ENV_FILE).items() if v},
            **(env or {}),
        }
        process = await asyncio.create_subprocess_exec(
            sys.executable,
            "-c",
            code,
            *args,
            cwd=PROJECT_ROOT,
            env=process_env,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )
        output, _ = await process.communicate()
        return process.returncode or 0, output.decode(errors="replace")

    return run


@pytest_asyncio.fixture
async def committed(database: AsyncEngine) -> AsyncIterator[AsyncEngine]:
    """The engine for a test whose process commits for real; every table is emptied after."""
    from src.infra.database.models.base import BaseModel

    yield database
    async with database.begin() as conn:
        for table in reversed(BaseModel.metadata.sorted_tables):
            await conn.execute(delete(table))
