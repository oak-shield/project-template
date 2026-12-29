import logging

import typer

from src.modules.outbox.application.run_pending_tasks import PendingTasksRun
from src.modules.outbox.application.run_task import TaskRun

logger = logging.getLogger(__name__)


class RunPresenter:
    """Outcomes of `outbox run`: a line per task and the totals for people (echo), and the same
    outcomes in the log for operations (ARCH-PRES-003)."""

    def ran(self, run: PendingTasksRun) -> None:
        if not run.runs:
            logger.info("nothing to run")
            typer.echo("nothing to run")
            return
        for task in run.runs:
            self._task(task)
        totals = f"{run.processed} processed, {run.failed} failed, {run.skipped} skipped"
        logger.info(totals)
        typer.echo(totals)

    def _task(self, task: TaskRun) -> None:
        label = f"{task.task_name} #{task.task_id}" if task.task_name else f"#{task.task_id}"
        if task.outcome == "failed":
            logger.warning("%s: failed: %s", label, task.error)
            typer.echo(f"{label}: failed: {task.error}", err=True)
            return
        logger.info("%s: %s", label, task.outcome)
        typer.echo(f"{label}: {task.outcome}")

    def unexpected(self, exc: Exception) -> None:
        logger.error("failed unexpectedly: %s", exc, exc_info=exc)
        typer.echo(f"failed: {exc}", err=True)
