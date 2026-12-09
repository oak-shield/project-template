import logging

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from src.infra.database.data_type.parameter_type import T
from src.infra.database.repository_registry import RepositoryRegistry
from src.infra.database.session_info import AFTER_COMMIT_CALLBACKS

logger = logging.getLogger(__name__)


class UnitOfWork:
    def __init__(
        self,
        session_factory: async_sessionmaker,
        repository_registry: RepositoryRegistry,
    ):
        self._session_factory = session_factory
        self._repository_registry = repository_registry
        self._repositories: dict | None = None
        self.session: AsyncSession | None = None
        self.tx = None

    async def __aenter__(self):
        self._repositories = {}
        self.session = self._session_factory()
        self.tx = self.session.begin()
        await self.tx.__aenter__()
        return self

    async def __aexit__(self, exc_type, exc, tb):
        try:
            await self.tx.__aexit__(exc_type, exc, tb)
            if exc_type is None:
                callbacks = self.session.info.pop(AFTER_COMMIT_CALLBACKS, [])
                for cb in callbacks:
                    try:
                        await cb()
                    except Exception:
                        logger.exception("After-commit callback failed")
        finally:
            await self.session.close()
            self._repositories = None
            self.session = None
            self.tx = None

    def get_repository(self, repository_type: type[T]) -> T:
        if self.session is None or self._repositories is None:
            raise RuntimeError("UnitOfWork not initialized. Use 'async with'.")

        if repository_type not in self._repositories:
            self._repositories[repository_type] = self._repository_registry.get(
                repository_type,
                self.session,
            )

        return self._repositories[repository_type]
