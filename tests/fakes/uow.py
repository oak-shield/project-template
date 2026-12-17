import uuid
from types import TracebackType
from typing import Any, Self


class FakeWriteRepository:
    """In-memory stand-in for a BaseWriteRepository subclass."""

    def __init__(self) -> None:
        self.rows: dict[Any, Any] = {}

    async def create(self, model: Any) -> Any:
        if getattr(model, "id", None) is None:
            model.id = uuid.uuid4()
        self.rows[model.id] = model
        return model

    async def add_all(self, models: list[Any]) -> list[Any]:
        return [await self.create(model) for model in models]

    async def update(self, model: Any) -> Any:
        self.rows[model.id] = model
        return model

    async def get_by_id(self, id: Any) -> Any:
        return self.rows.get(id)

    async def list(self) -> list[Any]:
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
        return self.repositories.setdefault(repository_type, FakeWriteRepository())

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
