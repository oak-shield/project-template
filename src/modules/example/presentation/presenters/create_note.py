import logging

import typer

from src.modules.example.infra.database.models import NoteModel

logger = logging.getLogger(__name__)


class CreateNotePresenter:
    """Outcomes of `example create-note`: a line for people (echo) and the same outcome in the
    log for operations (ARCH-PRES-003)."""

    def created(self, note: NoteModel) -> None:
        logger.info("created note %s", note.id)
        typer.echo(f"Created note {note.id}")

    def failed(self, error: str) -> None:
        logger.warning("create note failed: %s", error)
        typer.echo(f"Error: {error}", err=True)

    def unexpected(self, exc: Exception) -> None:
        logger.error("create note failed unexpectedly: %s", exc, exc_info=exc)
        typer.echo(f"Error: {exc}", err=True)
