"""Outbox task: deferred work, enqueued in a UnitOfWork and run after the commit.

`CreateNote` enqueues it (`TaskOutboxRepository.enqueue`) inside the same UnitOfWork as the note:
the row in `outbox_task_outbox` commits with the note or not at all (ARCH-TASK-004), and is
handed to the queue dispatcher only after the commit. The worker (`outbox run`) finds the task
by its `task_name` and calls `await note_created(**payload)`.

A task that needs a use case receives it by injection, never by building it (this package is in
`AppContainer.wiring_config`; ARCH-TASK-003 checks the path resolves):

    @task
    @inject
    async def my_task(note_id: str, use_case: X = Provide["example.<provider>"]) -> None:
        result = await use_case.perform(...)
        if result.is_failure():
            raise ApplicationError(result.unwrap_error())  # so the worker records it
"""

import logging

from src.modules.outbox.public import task

logger = logging.getLogger(__name__)


@task
async def note_created(note_id: str) -> None:
    """Payload: {"note_id": "<uuid>"}. Demo side effect: a real task would send an e-mail, call a
    webhook, update a projection..."""
    logger.info("Note %s was created", note_id)
