import pytest

from src.modules.example.application.create_note import MAX_TITLE_LENGTH, CreateNote
from src.modules.example.infra.database.repositories.note import NoteWriteRepository
from tests.fakes.uow import FakeUnitOfWork


def build() -> tuple[CreateNote, FakeUnitOfWork]:
    uow = FakeUnitOfWork()
    return CreateNote(uow=uow), uow  # type: ignore[arg-type]


class TestCreateNote:
    async def test_success_persists_note_with_stripped_title(self) -> None:
        use_case, uow = build()

        result = await use_case.perform("  hello  ")

        assert result.is_success()
        note = result.value  # type: ignore[attr-defined]
        assert note.title == "hello"
        assert uow.committed
        assert uow.repository(NoteWriteRepository).rows == {note.id: note}

    @pytest.mark.parametrize("title", ["", "   ", "x" * (MAX_TITLE_LENGTH + 1)])
    async def test_invalid_title_returns_failure_and_writes_nothing(self, title: str) -> None:
        use_case, uow = build()

        result = await use_case.perform(title)

        assert result.is_failure()
        assert uow.repository(NoteWriteRepository).rows == {}

    async def test_title_at_max_length_is_accepted(self) -> None:
        use_case, _ = build()

        result = await use_case.perform("x" * MAX_TITLE_LENGTH)

        assert result.is_success()
