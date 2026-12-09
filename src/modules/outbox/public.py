"""Public surface of the outbox module.

This is the only outbox module other modules may import from
(enforced by import-linter, see [tool.importlinter] in pyproject.toml).
"""

from src.modules.outbox.application.decorator import task
from src.modules.outbox.infra.database.repositories.task_outbox import TaskOutboxRepository

__all__ = ["TaskOutboxRepository", "task"]
