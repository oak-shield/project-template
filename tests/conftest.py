"""Shared fixtures for tests that need real infrastructure (integration and e2e).

Everything here is lazy: unit and architecture tests never request these fixtures, so they
run without docker. `src` is imported inside the fixtures, never at module level: this file
loads for every test, and the revert check runs tests against a partly reverted `src/`. Integration and e2e use Postgres and the GCS emulator from `.env.test`
(`docker compose up -d`). Before adding a fixture anywhere, look here first (ARCH-TEST-002).
"""

from __future__ import annotations

import contextlib
from collections.abc import AsyncIterator, Callable, Iterator
from typing import TYPE_CHECKING

import pytest
import pytest_asyncio
from dependency_injector import providers
from google.api_core.exceptions import Conflict
from google.auth.credentials import AnonymousCredentials
from google.cloud import storage
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

if TYPE_CHECKING:
    from src.appcontainer import AppContainer
    from src.config.settings import Settings

from tests.fakes.otel import RecordedSpans, recorded_spans

ENV_FILE = ".env.test"
TEST_BUCKET = "files-test"


@pytest.fixture
def spans() -> Iterator[RecordedSpans]:
    """The spans finished during the test, from the session-wide in-memory TracerProvider."""
    recorder = recorded_spans()
    recorder.clear()
    yield recorder
    recorder.clear()


@pytest.fixture(scope="session")
def settings() -> Settings:
    from src.config.settings import create_settings

    return create_settings(ENV_FILE)


@pytest_asyncio.fixture(scope="session")
async def container(settings: Settings) -> AsyncIterator[AppContainer]:
    """AppContainer on `.env.test`, with every table created for the session and dropped after."""
    from src.appcontainer import AppContainer
    from src.infra.database.models.base import BaseModel

    # OTel takes one global TracerProvider per process: the in-memory one of the tests goes
    # first, so the container's observability Resource doesn't replace it (`spans` fixture).
    recorded_spans()
    app_container = AppContainer()
    app_container.config.override(settings)
    await app_container.init_resources()
    engine = await app_container.engine()
    async with engine.begin() as conn:
        await conn.run_sync(BaseModel.metadata.create_all)

    yield app_container

    async with engine.begin() as conn:
        await conn.run_sync(BaseModel.metadata.drop_all)
        # Leave no migration state behind: without its tables, a stale version breaks
        # `alembic upgrade` on the test database.
        await conn.execute(text("DROP TABLE IF EXISTS alembic_version"))
    await app_container.shutdown_resources()


@pytest_asyncio.fixture(scope="session")
async def database(container: AppContainer) -> AsyncEngine:
    """The engine, for tests that commit for real (e2e) and must clean up after themselves."""
    return await container.engine()


def async_session_factory(session: AsyncSession) -> Callable[[], AsyncSession]:
    def closure() -> AsyncSession:
        return session

    return closure


@pytest_asyncio.fixture
async def session(container: AppContainer, database: AsyncEngine) -> AsyncIterator[AsyncSession]:
    """A session inside a SAVEPOINT rolled back after the test.

    `container.session_factory` returns it, so a UnitOfWork built from the container shares it.
    """
    async with database.connect() as connection:
        transaction = await connection.begin()
        test_session = AsyncSession(
            connection, join_transaction_mode="create_savepoint", expire_on_commit=False
        )
        container.session_factory.override(
            providers.Callable(async_session_factory, session=test_session)
        )
        try:
            yield test_session
        finally:
            container.session_factory.reset_override()
            await test_session.close()
            await transaction.rollback()


@pytest.fixture
def read_session_factory(session: AsyncSession) -> async_sessionmaker[AsyncSession]:
    """New sessions on the test's connection: they see its rows, and the test's rollback undoes
    what they commit.

    For read repositories (the app's read factory points at the replica, outside the test
    transaction), and to set up data without opening a transaction on `session` (a UnitOfWork
    under test begins its own there).
    """
    return async_sessionmaker(
        bind=session.bind, join_transaction_mode="create_savepoint", expire_on_commit=False
    )


@pytest.fixture(scope="session")
def storage_client(settings: Settings) -> Iterator[storage.Client]:
    """A GCS client on the emulator (STORAGE_EMULATOR_HOST)."""
    client = storage.Client(
        project="local-emulator",
        client_options={"api_endpoint": settings.STORAGE_EMULATOR_HOST},
        credentials=AnonymousCredentials(),
    )
    yield client
    client.close()


@pytest.fixture
def bucket(storage_client: storage.Client) -> storage.Bucket:
    """A bucket on the emulator, created if missing. A module with its own bucket setting overrides
    this in its conftest."""
    with contextlib.suppress(Conflict):
        storage_client.create_bucket(TEST_BUCKET)
    return storage_client.bucket(TEST_BUCKET)
