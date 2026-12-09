"""Outbox tasks of the example module.

A @task function is enqueued inside a UnitOfWork (`TaskOutboxRepository.enqueue`): the row in
`outbox_task_outbox` is written in the same transaction as the business data, and handed to the
queue dispatcher only after the commit. A worker later imports the task by its `task_name` and
calls it with the stored payload.
"""

import logging

from src.modules.outbox.public import task

logger = logging.getLogger(__name__)


@task
async def note_created(note_id: str) -> None:
    # Demo side effect: a real task would send an e-mail, call a webhook, update a projection...
    logger.info("Note %s was created", note_id)
