import pytest

from src.modules.example.application.create_note import MAX_TITLE_LENGTH, CreateNote
from src.modules.example.application.tasks import note_created
from src.modules.example.infra.database.repositories.note import NoteWriteRepository
from src.modules.outbox.public import TaskOutboxRepository
from tests.fakes.uow import FakeTaskOutbox, FakeUnitOfWork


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

    async def test_success_enqueues_note_created_task_in_the_same_transaction(self) -> None:
        use_case, uow = build()

        result = await use_case.perform("hello")

        note = result.value  # type: ignore[attr-defined]
        outbox = uow.repository(TaskOutboxRepository)
        assert isinstance(outbox, FakeTaskOutbox)
        assert outbox.enqueued == [
            {"task_name": note_created.task_name, "payload": {"note_id": str(note.id)}}
        ]

    @pytest.mark.parametrize("title", ["", "   ", "x" * (MAX_TITLE_LENGTH + 1)])
    async def test_invalid_title_returns_failure_and_writes_nothing(self, title: str) -> None:
        use_case, uow = build()

        result = await use_case.perform(title)

        assert result.is_failure()
        assert uow.repository(NoteWriteRepository).rows == {}
        assert uow.repository(TaskOutboxRepository).rows == {}

    async def test_title_at_max_length_is_accepted(self) -> None:
        use_case, _ = build()

        result = await use_case.perform("x" * MAX_TITLE_LENGTH)

        assert result.is_success()
