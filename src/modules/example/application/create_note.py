from src.infra.database.unit_of_work import UnitOfWork
from src.modules.example.infra.database.models import NoteModel
from src.modules.example.infra.database.repositories.note import NoteWriteRepository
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

        return Success(note)
