"""The outbox table for the worker's use cases: a FakeTaskStore inside a FakeUnitOfWork.

`src` (and the fakes that import it) are imported inside the fixtures: the revert check runs
tests against a partly reverted `src/`.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from tests.fakes.outbox import FakeTaskStore
    from tests.fakes.uow import FakeUnitOfWork


@pytest.fixture
def store() -> FakeTaskStore:
    from tests.fakes.outbox import FakeTaskStore

    return FakeTaskStore()


@pytest.fixture
def uow(store: FakeTaskStore) -> FakeUnitOfWork:
    from src.modules.outbox.infra.database.repositories.task_outbox import TaskOutboxRepository
    from tests.fakes.uow import FakeUnitOfWork

    return FakeUnitOfWork(repositories={TaskOutboxRepository: store})
