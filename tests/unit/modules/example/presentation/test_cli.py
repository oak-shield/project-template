import uuid

import typer
from typer.testing import CliRunner

from src.modules.example.infra.database.models import NoteModel
from src.modules.example.presentation.cli import example_cli
from src.types.errors import ApplicationError
from src.types.result import Failure, Success
from tests.fakes.cli import FakeContainer, FakeUseCase


def invoke(use_case: FakeUseCase, *args: str):
    cli = typer.Typer()
    cli.add_typer(example_cli(FakeContainer(example={"create_note": use_case})), name="example")
    return CliRunner().invoke(cli, ["example", "create-note", *args])


class TestCreateNote:
    def test_creates_the_note_and_prints_its_id(self) -> None:
        note = NoteModel(id=uuid.uuid4(), title="hello")
        use_case = FakeUseCase(Success(note))

        result = invoke(use_case, "--title", "hello")

        assert result.exit_code == 0, result.output
        assert use_case.calls == [{"title": "hello"}]
        assert f"Created note {note.id}" in result.output

    def test_a_failure_exits_1_with_the_error(self) -> None:
        use_case = FakeUseCase(Failure("title must not be empty"))

        result = invoke(use_case, "--title", " ")

        assert result.exit_code == 1
        assert "Error: title must not be empty" in result.output

    def test_an_unexpected_error_exits_1_without_crashing(self) -> None:
        use_case = FakeUseCase(error=ApplicationError("database down"))

        result = invoke(use_case, "--title", "hello")

        assert result.exit_code == 1
        assert "Error: database down" in result.output
        assert not isinstance(result.exception, ApplicationError)  # handled, not a crash
