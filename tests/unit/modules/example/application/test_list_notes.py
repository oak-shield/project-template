from typing import Any

import pytest

from src.modules.example.application.list_notes import ListNotes
from src.modules.example.infra.database.models import NoteModel
from src.types.errors import ApplicationError


class FakeNoteReadRepository:
    def __init__(self, notes: list[NoteModel] | None = None, error: Exception | None = None):
        self.notes = notes or []
        self.error = error

    async def list(self, *options: Any) -> list[NoteModel]:
        if self.error:
            raise self.error
        return self.notes


class TestListNotes:
    async def test_returns_all_notes(self) -> None:
        notes = [NoteModel(title="a"), NoteModel(title="b")]
        use_case = ListNotes(notes=FakeNoteReadRepository(notes))  # type: ignore[arg-type]

        result = await use_case.perform()

        assert result.is_success()
        assert result.value == notes  # type: ignore[attr-defined]

    async def test_repository_error_raises_application_error(self) -> None:
        repo = FakeNoteReadRepository(error=RuntimeError("replica down"))
        use_case = ListNotes(notes=repo)  # type: ignore[arg-type]

        with pytest.raises(ApplicationError, match="replica down"):
            await use_case.perform()
