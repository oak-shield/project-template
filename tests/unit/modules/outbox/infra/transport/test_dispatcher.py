import logging

import pytest

from src.modules.outbox.infra.database.models.task_outbox import TaskOutboxModel
from src.modules.outbox.infra.transport.queue.dispatcher import QueueDispatcher
from tests.fakes.otel import RecordedSpans


async def test_logs_each_dispatched_task_at_info(caplog: pytest.LogCaptureFixture) -> None:
    task = TaskOutboxModel(
        id=7, task_name="src.modules.example.application.tasks.x", payload={"a": 1}
    )

    with caplog.at_level(logging.INFO, logger="src.modules.outbox"):
        await QueueDispatcher(queue_url="")(task)

    [record] = caplog.records
    assert record.levelno == logging.INFO
    assert "src.modules.example.application.tasks.x" in record.getMessage()
    assert "7" in record.getMessage()


async def test_each_dispatch_is_a_queue_span(spans: RecordedSpans) -> None:
    task = TaskOutboxModel(id=7, task_name="src.modules.example.application.tasks.x", payload={})

    await QueueDispatcher(queue_url="")(task)

    span = spans.named("QueueDispatcher.__call__")
    assert span.attributes["app.io.category"] == "queue"  # type: ignore[index]
