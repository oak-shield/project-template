from dataclasses import dataclass
from typing import Literal

Outcome = Literal["processed", "failed", "skipped"]


@dataclass(frozen=True)
class TaskRun:
    """What RunTask returns: the task, what happened to it, and the error of a failure.

    `skipped`: it could not be claimed (processed, missing, or locked by another worker);
    `task_name` is then unknown.
    """

    task_id: int
    task_name: str | None
    outcome: Outcome
    error: str | None
