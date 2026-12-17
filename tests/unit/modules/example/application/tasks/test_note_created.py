import logging

import pytest

from src.modules.example.application.tasks.note_created import note_created


class TestNoteCreated:
    async def test_logs_the_created_note(self, caplog: pytest.LogCaptureFixture) -> None:
        with caplog.at_level(logging.INFO, logger="src.modules.example"):
            await note_created(note_id="42")

        assert [r.getMessage() for r in caplog.records] == ["Note 42 was created"]

    def test_is_a_registered_outbox_task(self) -> None:
        assert note_created.task_name == (
            "src.modules.example.application.tasks.note_created.note_created"
        )
