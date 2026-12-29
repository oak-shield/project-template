# `outbox.RunTask`

Runs one stored outbox task, by id, while holding its row lock, and stores the outcome in the
same transaction. The task runs as its own flow, inside the trace and end2end id of the command
or request that enqueued it. Called by `RunPendingTasks` (`outbox run`) for each due task;
a real queue's consumer would call it for the task it delivers.

Code: `src/modules/outbox/application/run_task/use_case.py`.

```mermaid
sequenceDiagram
    autonumber
    actor Caller as RunPendingTasks (outbox run)
    participant UC as RunTask
    participant UoW as UnitOfWork
    participant Outbox as TaskOutboxRepository
    participant Task as the task function (TASK_REGISTRY)

    Caller->>UC: perform(task_id)
    UC->>UoW: begin
    UC->>Outbox: claim(task_id) FOR UPDATE SKIP LOCKED
    alt processed, missing, or locked by another worker
        Outbox-->>UC: None
        UC->>UoW: commit (nothing written)
        UC-->>Caller: Success(skipped)
    else claimed
        Outbox-->>UC: the row, locked until commit
        alt task name not in the registry
            UC->>Outbox: mark_failed(unknown task)
            UC->>UoW: commit
            UC-->>Caller: Success(failed)
        else known
            UC->>Task: fn(payload), in continue_context and start_flow(task_name, task)
            alt the task raises
                Task-->>UC: exception, logged with its stack by the flow
                UC->>Outbox: mark_failed(error), attempts plus 1
                UC->>UoW: commit
                UC-->>Caller: Success(failed, error)
            else done
                UC->>Outbox: mark_processed(now)
                UC->>UoW: commit
                UC-->>Caller: Success(processed)
            end
        end
    end
```

## Failure paths

- **The task fails:** an outcome, not an error. `error` and `attempts` are stored, the task stays
  pending and the next run tries it again (there is no wait or limit of attempts yet). The task's own
  writes are its own: it runs its use case in its own UnitOfWork.
- **Skipped:** another worker holds the lock (it is running it), it was processed, or it no
  longer exists. Nothing is written.
- **Unknown task** (renamed or removed since it was enqueued): stored as failed, never run.
- **Unexpected error** (database): the UoW rolls back, which also releases the lock, and
  `@error_handler` raises `ApplicationError`. The task stays as it was.
- A task is delivered at least once: it must be idempotent (INF-TASK-001).
