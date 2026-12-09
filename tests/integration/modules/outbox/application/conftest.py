from functools import partial

import pytest

from src.infra.database.repository_registry import RepositoryRegistry
from src.infra.database.unit_of_work import UnitOfWork
from src.modules.outbox.infra.database.repositories.task_outbox import TaskOutboxRepository


@pytest.fixture
def uow_factory():
    def build_uow(container, dispatcher) -> UnitOfWork:
        registry = RepositoryRegistry(
            repository_map={
                TaskOutboxRepository: partial(TaskOutboxRepository, dispatcher=dispatcher),
            }
        )
        return UnitOfWork(
            session_factory=container.session_factory(),
            repository_registry=registry,
        )

    return build_uow
