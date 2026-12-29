from dataclasses import dataclass

from src.modules.outbox.application.run_task import TaskRun


@dataclass(frozen=True)
class PendingTasksRun:
    """What RunPendingTasks returns: every task it ran, in order, with counts by outcome."""

    runs: tuple[TaskRun, ...]

    @property
    def processed(self) -> int:
        return sum(run.outcome == "processed" for run in self.runs)

    @property
    def failed(self) -> int:
        return len(self.failures)

    @property
    def skipped(self) -> int:
        return sum(run.outcome == "skipped" for run in self.runs)

    @property
    def failures(self) -> tuple[TaskRun, ...]:
        return tuple(run for run in self.runs if run.outcome == "failed")
