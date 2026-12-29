from src.modules.example.infra.database.models import NoteModel
from src.modules.example.infra.database.repositories.note import NoteReadRepository
from src.types.decorators import error_handler
from src.types.result import Result, Success


class ListNotes:
    def __init__(self, notes: NoteReadRepository) -> None:
        self.__notes = notes

    @error_handler
    async def perform(self) -> Result[list[NoteModel], str]:
        return Success(await self.__notes.list())
