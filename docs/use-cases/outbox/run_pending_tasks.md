# `outbox.RunPendingTasks`

Drains the outbox: runs every due task (`run_at` empty or past, not processed), oldest first,
through `RunTask`, until none is left. Tasks enqueued during the run (a search that enqueues
downloads) are picked up in the same run; a task already tried in this run is not tried again,
so a failing task never loops. Called by `outbox run` (once, or in a loop with `--watch`).

Code: `src/modules/outbox/application/run_pending_tasks/use_case.py`.

```mermaid
sequenceDiagram
    autonumber
    actor CLI as outbox run
    participant UC as RunPendingTasks
    participant UoW as UnitOfWork
    participant Outbox as TaskOutboxRepository
    participant Run as RunTask

    CLI->>UC: perform(limit)
    loop until no due task is left, or the limit
        UC->>UoW: begin
        UC->>Outbox: due_ids(now, exclude the tried ones)
        UC->>UoW: commit
        alt none due
            UC-->>CLI: Success(the runs so far)
        else some due
            loop each due id
                UC->>Run: perform(task_id)
                Run-->>UC: Success(processed, failed or skipped)
            end
        end
    end
    UC-->>CLI: Success(runs, with counts by outcome)
```

## Failure paths

- **A task fails:** reported in the result (`failures`), stays pending for the next run.
- **Unexpected error** (database): `@error_handler` raises `ApplicationError`. The tasks run
  before it keep their stored outcome (each `RunTask` commits on its own).
