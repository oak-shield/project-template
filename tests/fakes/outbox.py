import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from tests.fakes.uow import FakeWriteRepository


@dataclass(frozen=True)
class EnqueuedTask:
    task_name: str
    payload: dict[str, Any]


class FakeTaskOutbox(FakeWriteRepository):
    """TaskOutboxRepository stand-in: `enqueue` records the task in `.rows`.

    Being a FakeWriteRepository, a FakeUnitOfWork rollback discards what was enqueued in it.
    Register it: FakeUnitOfWork(repositories={TaskOutboxRepository: FakeTaskOutbox()}).
    """

    async def enqueue(
        self, fn: Callable[..., Awaitable[Any]], payload: dict[str, Any] | None = None
    ) -> EnqueuedTask:
        task_name = getattr(fn, "task_name", None)
        if task_name is None:
            raise ValueError(f"{fn!r} is not decorated with @task")
        enqueued = EnqueuedTask(task_name=task_name, payload=payload or {})
        self.rows[uuid.uuid4()] = enqueued
        return enqueued

    @property
    def tasks(self) -> list[EnqueuedTask]:
        return list(self.rows.values())
