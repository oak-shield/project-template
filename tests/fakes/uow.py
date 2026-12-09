import uuid
from types import TracebackType
from typing import Any, Self

from src.modules.outbox.public import TaskOutboxRepository


class FakeWriteRepository:
    """In-memory stand-in for a BaseWriteRepository subclass."""

    def __init__(self) -> None:
        self.rows: dict[Any, Any] = {}

    async def create(self, model: Any) -> Any:
        if getattr(model, "id", None) is None:
            model.id = uuid.uuid4()
        self.rows[model.id] = model
        return model

    async def update(self, model: Any) -> Any:
        self.rows[model.id] = model
        return model

    async def get_by_id(self, id: Any) -> Any:
        return self.rows.get(id)

    async def list(self) -> list[Any]:
        return list(self.rows.values())


class FakeTaskOutbox(FakeWriteRepository):
    """In-memory stand-in for the outbox's TaskOutboxRepository.

    `enqueue` stores {"task_name", "payload"} rows, so they are discarded on rollback too.
    """

    async def enqueue(self, fn: Any, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        task_name = getattr(fn, "task_name", None)
        if task_name is None:
            raise ValueError(f"{fn!r} is not decorated with @task")
        row = {"task_name": task_name, "payload": payload or {}}
        self.rows[uuid.uuid4()] = row
        return row

    @property
    def enqueued(self) -> list[dict[str, Any]]:
        return list(self.rows.values())


class FakeUnitOfWork:
    """UnitOfWork double: hands out fake repositories and records commit/rollback.

    Rows written inside a rolled-back block are discarded, like a real transaction.
    """

    def __init__(self, repositories: dict[type, FakeWriteRepository] | None = None) -> None:
        self.repositories = repositories or {}
        self.committed = False
        self.rolled_back = False
        self._snapshot: dict[type, dict[Any, Any]] = {}

    def repository(self, repository_type: type) -> FakeWriteRepository:
        if repository_type not in self.repositories:
            fake = (
                FakeTaskOutbox()
                if repository_type is TaskOutboxRepository
                else FakeWriteRepository()
            )
            self.repositories[repository_type] = fake
        return self.repositories[repository_type]

    def get_repository(self, repository_type: type) -> Any:
        return self.repository(repository_type)

    async def __aenter__(self) -> Self:
        self._snapshot = {t: dict(r.rows) for t, r in self.repositories.items()}
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        if exc_type is None:
            self.committed = True
            return
        self.rolled_back = True
        for repository_type, repo in self.repositories.items():
            repo.rows = self._snapshot.get(repository_type, {})
