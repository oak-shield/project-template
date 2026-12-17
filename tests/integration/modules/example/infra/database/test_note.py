"""Persistence of the example module (TDD-003: infra/database is proven against real Postgres)."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from src.modules.example.infra.database.models import NoteModel
from src.modules.example.infra.database.repositories.note import (
    NoteReadRepository,
    NoteWriteRepository,
)


class TestNoteWriteRepository:
    async def test_create_stores_the_row_with_timestamps(self, session: AsyncSession) -> None:
        note = await NoteWriteRepository(session).create(NoteModel(title="hello"))

        [stored] = (await session.execute(select(NoteModel))).scalars().all()
        assert stored.id == note.id
        assert stored.title == "hello"
        assert stored.created_at is not None


class TestNoteReadRepository:
    async def test_list_returns_the_stored_notes(
        self, read_session_factory: async_sessionmaker[AsyncSession]
    ) -> None:
        async with read_session_factory() as setup, setup.begin():
            setup.add_all([NoteModel(title="first"), NoteModel(title="second")])

        notes = await NoteReadRepository(read_session_factory).list()

        assert sorted(note.title for note in notes) == ["first", "second"]
