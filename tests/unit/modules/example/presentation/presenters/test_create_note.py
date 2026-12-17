import logging
import uuid

import pytest

from src.modules.example.infra.database.models import NoteModel
from src.modules.example.presentation.presenters.create_note import CreateNotePresenter

LOGGER = "src.modules.example.presentation.presenters.create_note"


def test_created_prints_the_note_id(capsys: pytest.CaptureFixture[str]) -> None:
    note = NoteModel(id=uuid.uuid4(), title="hello")

    CreateNotePresenter().created(note)

    assert capsys.readouterr().out == f"Created note {note.id}\n"


def test_failed_and_unexpected_go_to_stderr(capsys: pytest.CaptureFixture[str]) -> None:
    presenter = CreateNotePresenter()

    presenter.failed("title must not be empty")
    presenter.unexpected(RuntimeError("database down"))

    assert capsys.readouterr().err == "Error: title must not be empty\nError: database down\n"


def test_every_outcome_is_logged_at_its_level(caplog: pytest.LogCaptureFixture) -> None:
    presenter = CreateNotePresenter()
    note = NoteModel(id=uuid.uuid4(), title="hello")
    error = RuntimeError("database down")

    with caplog.at_level(logging.INFO, logger=LOGGER):
        presenter.created(note)
        presenter.failed("title must not be empty")
        presenter.unexpected(error)

    assert [(r.levelno, r.getMessage()) for r in caplog.records] == [
        (logging.INFO, f"created note {note.id}"),
        (logging.WARNING, "create note failed: title must not be empty"),
        (logging.ERROR, "create note failed unexpectedly: database down"),
    ]
    assert caplog.records[-1].exc_info is not None
    assert caplog.records[-1].exc_info[1] is error
