"""Use case: create a note and enqueue its `note_created` task."""

from src.modules.example.application.create_note.use_case import MAX_TITLE_LENGTH, CreateNote

__all__ = ["MAX_TITLE_LENGTH", "CreateNote"]
