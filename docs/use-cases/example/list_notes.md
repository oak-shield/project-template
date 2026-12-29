# `example.ListNotes`

Lists every note, read from the read replica. Called by `GET /example/notes`.

Code: `src/modules/example/application/list_notes/use_case.py`.

```mermaid
sequenceDiagram
    autonumber
    actor API as GET /example/notes
    participant UC as ListNotes
    participant Read as NoteReadRepository (replica)

    API->>UC: perform()
    UC->>Read: list()
    Read-->>UC: notes
    UC-->>API: Success(notes)
    Note over API: 200 with a list of NoteOut
```

## Failure paths

- **Database error:** `@error_handler` raises `ApplicationError`; the request fails with 500.
- Replica lag: a note committed a moment ago may not be listed yet.
