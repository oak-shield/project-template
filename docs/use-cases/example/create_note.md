# `example.CreateNote`

Creates a note with a trimmed title and, in the same transaction, enqueues the `note_created`
outbox task. Called by `example create-note`.

Code: `src/modules/example/application/create_note/use_case.py`.

```mermaid
sequenceDiagram
    autonumber
    actor CLI as example create-note
    participant UC as CreateNote
    participant UoW as UnitOfWork
    participant Notes as NoteWriteRepository
    participant Outbox as TaskOutboxRepository
    participant D as QueueDispatcher

    CLI->>UC: perform(title)
    UC->>UC: strip the title
    alt title empty or longer than 200 characters
        UC-->>CLI: Failure(title must not be empty / at most 200 characters)
    else valid title
        UC->>UoW: begin
        UC->>Notes: create(NoteModel(title))
        Notes-->>UC: note with id
        UC->>Outbox: enqueue(note_created, payload note_id)
        Note over Outbox: row in outbox_task_outbox, same transaction
        UC->>UoW: commit
        UoW->>D: after commit: dispatch the task
        UC-->>CLI: Success(note)
    end
```

## Failure paths

- **Invalid title** (empty after trimming, or over `MAX_TITLE_LENGTH` characters, counted
  after trimming): `Failure`, nothing is written and no task is enqueued. The CLI prints the error and exits 1.
- **Database error:** the UnitOfWork rolls back the note *and* its task (they commit together or
  not at all); `@error_handler` raises `ApplicationError`, and the CLI prints it and exits 1.
- **Dispatcher error after the commit:** logged; the note and the task row stay committed.
