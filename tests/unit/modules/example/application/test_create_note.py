import pytest

from src.modules.example.application.create_note import MAX_TITLE_LENGTH, CreateNote
from src.modules.example.application.tasks.note_created import note_created
from src.modules.example.infra.database.repositories.note import NoteWriteRepository
from src.modules.outbox.public import TaskOutboxRepository
from tests.fakes.outbox import EnqueuedTask, FakeTaskOutbox
from tests.fakes.uow import FakeUnitOfWork


def build() -> tuple[CreateNote, FakeUnitOfWork, FakeTaskOutbox]:
    outbox = FakeTaskOutbox()
    uow = FakeUnitOfWork(repositories={TaskOutboxRepository: outbox})
    return CreateNote(uow=uow), uow, outbox  # type: ignore[arg-type]


class TestCreateNote:
    async def test_success_persists_note_with_stripped_title(self) -> None:
        use_case, uow, _ = build()

        result = await use_case.perform("  hello  ")

        note = result.unwrap()
        assert note.title == "hello"
        assert uow.committed
        assert uow.repository(NoteWriteRepository).rows == {note.id: note}

    async def test_success_enqueues_note_created_task_in_the_same_transaction(self) -> None:
        use_case, _, outbox = build()

        result = await use_case.perform("hello")

        note = result.unwrap()
        assert outbox.tasks == [
            EnqueuedTask(task_name=note_created.task_name, payload={"note_id": str(note.id)})
        ]

    @pytest.mark.parametrize("title", ["", "   ", "x" * (MAX_TITLE_LENGTH + 1)])
    async def test_invalid_title_returns_failure_and_writes_nothing(self, title: str) -> None:
        use_case, uow, outbox = build()

        result = await use_case.perform(title)

        assert result.is_failure()
        assert uow.repository(NoteWriteRepository).rows == {}
        assert outbox.tasks == []

    async def test_title_at_max_length_is_accepted(self) -> None:
        use_case, _, _ = build()

        result = await use_case.perform("x" * MAX_TITLE_LENGTH)

        assert result.unwrap().title == "x" * MAX_TITLE_LENGTH
