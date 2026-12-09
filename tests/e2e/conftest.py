import pytest
import pytest_asyncio
from dependency_injector import providers
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession
from typer.testing import CliRunner

from src.appcontainer import AppContainer
from src.config.settings import create_settings
from src.infra.database.models.base import BaseModel
from src.main_api import create_app
from src.main_cli import create_cli

ENV_FILE = ".env.test"


@pytest.fixture(scope="session")
async def ioc_container() -> AppContainer:
    settings = create_settings(ENV_FILE)
    container = AppContainer()
    container.config.override(settings)
    return container


@pytest_asyncio.fixture(scope="session")
async def database(ioc_container: AppContainer):
    await ioc_container.init_resources()
    engine = await ioc_container.engine()

    async with engine.begin() as conn:
        await conn.run_sync(BaseModel.metadata.create_all)

    yield engine

    async with engine.begin() as conn:
        await conn.run_sync(BaseModel.metadata.drop_all)

    await ioc_container.shutdown_resources()


@pytest.fixture(scope="session")
def app(ioc_container: AppContainer) -> FastAPI:
    return create_app(env_file=ENV_FILE, container=ioc_container)


def async_session_factory(session):
    def closure() -> AsyncSession:
        return session

    return closure


@pytest_asyncio.fixture
async def session(ioc_container: AppContainer, database):
    async with database.connect() as connection:
        transaction = await connection.begin()
        session = AsyncSession(connection, join_transaction_mode="create_savepoint")
        ioc_container.session_factory.override(
            providers.Callable(async_session_factory, session=session)
        )

        try:
            yield session
        finally:
            ioc_container.session_factory.reset_override()
            await session.close()
            await transaction.rollback()


@pytest_asyncio.fixture
async def client(app: FastAPI, session: AsyncSession):
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


@pytest.fixture
def cli(ioc_container: AppContainer, session: AsyncSession):
    return create_cli(container=ioc_container)


@pytest.fixture
def cli_runner():
    return CliRunner()
