from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from src.infra.database.repositories.read import BaseReadRepository
from src.infra.database.repositories.write import BaseWriteRepository
from src.modules.example.infra.database.models import NoteModel


class NoteWriteRepository(BaseWriteRepository[NoteModel]):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(NoteModel, session)


class NoteReadRepository(BaseReadRepository[NoteModel]):
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        super().__init__(NoteModel, session_factory)
