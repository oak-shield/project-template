from typing import Annotated, Any

import typer

from src.cli_utils import async_command
from src.modules.example.presentation.presenters.create_note import CreateNotePresenter
from src.types.errors import ApplicationError


def example_cli(container: Any) -> typer.Typer:
    app = typer.Typer()

    @app.command()
    @async_command(container)
    async def create_note(title: Annotated[str, typer.Option(help="Note title")]) -> None:
        """Create a note (and enqueue its `note_created` outbox task)."""
        presenter = CreateNotePresenter()
        use_case = await container.example.create_note()
        try:
            result = await use_case.perform(title=title)
        except ApplicationError as exc:
            presenter.unexpected(exc)
            raise typer.Exit(code=1) from exc

        if result.is_failure():
            presenter.failed(result.unwrap_error())
            raise typer.Exit(code=1)
        presenter.created(result.unwrap())

    return app
