import logging

from src.modules.outbox.infra.database.models.task_outbox import TaskOutboxModel

logger = logging.getLogger(__name__)


class QueueDispatcher:
    def __init__(self, queue_url: str) -> None:
        self._queue_url = queue_url

    async def __call__(self, task: TaskOutboxModel) -> None:
        # TODO: publish task to the queue at self._queue_url
        logger.debug(
            "Dispatching task to queue",
            extra={"task_name": task.task_name, "task_id": task.id},
        )
