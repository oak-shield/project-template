import logging

from src.infra.observability.tracing import Category, traced
from src.modules.outbox.infra.database.models.task_outbox import TaskOutboxModel

logger = logging.getLogger(__name__)


class QueueDispatcher:
    """Called after the commit for each enqueued task.

    For now it only logs: the task stays pending in outbox_task_outbox until the outbox
    worker (`outbox run`) runs it. Publishing to a real queue is left for each project.
    """

    def __init__(self, queue_url: str) -> None:
        self._queue_url = queue_url

    @traced(Category.QUEUE)
    async def __call__(self, task: TaskOutboxModel) -> None:
        # TODO(queue): publish the task to the queue at self._queue_url.
        logger.info(
            "Task enqueued: %s (id=%s, payload=%s)",
            task.task_name,
            task.id,
            task.payload,
            extra={"task_name": task.task_name, "task_id": task.id},
        )
