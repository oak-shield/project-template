from src.infra.database.unit_of_work import UnitOfWork
from src.modules.example.application.tasks.note_created import note_created
from src.modules.example.infra.database.models import NoteModel
from src.modules.example.infra.database.repositories.note import NoteWriteRepository
from src.modules.outbox.public import TaskOutboxRepository
from src.types.decorators import error_handler
from src.types.result import Failure, Result, Success

MAX_TITLE_LENGTH = 200


class CreateNote:
    def __init__(self, uow: UnitOfWork) -> None:
        self.__uow = uow

    @error_handler
    async def perform(self, title: str) -> Result[NoteModel, str]:
        title = title.strip()
        if not title:
            return Failure("title must not be empty")
        if len(title) > MAX_TITLE_LENGTH:
            return Failure(f"title must have at most {MAX_TITLE_LENGTH} characters")

        async with self.__uow as uow:
            notes = uow.get_repository(NoteWriteRepository)
            note = await notes.create(NoteModel(title=title))

            # Outbox: enqueued in the same UoW as the note (ARCH-TASK-004) and dispatched only
            # after the commit, so it never runs for a note that was rolled back.
            outbox = uow.get_repository(TaskOutboxRepository)
            await outbox.enqueue(note_created, payload={"note_id": str(note.id)})

        return Success(note)
