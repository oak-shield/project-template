import pytest_asyncio
from dependency_injector import providers
from sqlalchemy.ext.asyncio import AsyncSession

from src.appcontainer import AppContainer
from src.config.settings import create_settings
from src.infra.database.models.base import BaseModel


@pytest_asyncio.fixture(scope="session")
async def container():
    c = AppContainer()
    c.config.override(create_settings(".env.test"))
    await c.init_resources()
    engine = await c.engine()

    async with engine.begin() as conn:
        await conn.run_sync(BaseModel.metadata.create_all)

    yield c

    async with engine.begin() as conn:
        await conn.run_sync(BaseModel.metadata.drop_all)

    await c.shutdown_resources()


def async_session_factory(session):
    def closure() -> AsyncSession:
        return session

    return closure


@pytest_asyncio.fixture
async def session(container):
    engine = await container.engine()
    async with engine.connect() as connection:
        transaction = await connection.begin()
        session = AsyncSession(
            connection, join_transaction_mode="create_savepoint", expire_on_commit=False
        )

        container.session_factory.override(
            providers.Callable(async_session_factory, session=session)
        )

        try:
            yield session
        finally:
            container.session_factory.reset_override()
            await session.close()
            await transaction.rollback()
