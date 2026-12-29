import uuid
from collections.abc import Awaitable, Callable, Collection
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from src.modules.outbox.infra.database.models.task_outbox import TaskOutboxModel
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


class FakeTaskStore(FakeWriteRepository):
    """TaskOutboxRepository stand-in for the worker: stored tasks, `due_ids`, `claim`, `mark_*`.

    Tasks are real `TaskOutboxModel`s (not persisted) with sequential ids. `locked` holds the ids
    another worker holds: `claim` skips them, like `FOR UPDATE SKIP LOCKED`.
    Register it: FakeUnitOfWork(repositories={TaskOutboxRepository: FakeTaskStore()}).
    """

    def __init__(self) -> None:
        super().__init__()
        self.locked: set[int] = set()

    def add(
        self,
        task_name: str,
        payload: dict[str, Any] | None = None,
        *,
        run_at: datetime | None = None,
        trace_context: dict[str, str] | None = None,
    ) -> TaskOutboxModel:
        model = TaskOutboxModel(
            id=len(self.rows) + 1,
            task_name=task_name,
            payload=payload or {},
            trace_context=trace_context or {},
            attempts=0,
            error=None,
            run_at=run_at,
            processed_at=None,
        )
        self.rows[model.id] = model
        return model

    async def due_ids(
        self, now: datetime, exclude: Collection[int] = (), limit: int = 50
    ) -> list[int]:
        due = [
            row.id
            for row in self.rows.values()
            if row.processed_at is None
            and (row.run_at is None or row.run_at <= now)
            and row.id not in exclude
        ]
        return sorted(due)[:limit]

    async def claim(self, task_id: int) -> TaskOutboxModel | None:
        row = self.rows.get(task_id)
        if row is None or row.processed_at is not None or task_id in self.locked:
            return None
        return row

    async def mark_processed(self, model: TaskOutboxModel, at: datetime) -> None:
        model.processed_at = at

    async def mark_failed(self, model: TaskOutboxModel, error: str) -> None:
        model.attempts += 1
        model.error = error
