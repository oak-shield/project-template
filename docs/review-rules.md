# Inferential review rules

> Harness · **guide + inferential sensor**. The rules a computational sensor can't check, because
> judging them needs to understand the code. Each rule here is checked by the inferential code
> reviewer (`.github/workflows/code-review.yml`, on the PR label `code-review`). Map:
> `docs/harness.md`.

A rule belongs here only when it can't be computational. If a rule can be checked by structure
(imports, AST, types, names), it goes to `tests/architecture/` as an `ARCH-` rule instead, so
it runs on every turn for free.

Each rule has:
- an **ID** (`INF-<AREA>-NNN`); ARCH-DOC-001 requires it on the harness map;
- the **scope** (which files);
- **what a violation looks like**;
- the **fix**;
- the **why**.

The reviewer reports only violations of these rules, with file:line.

### INF-ELT-001: Raw data keeps the partner's types

- **Scope:** modules with `ROLE = "partner"`: their `RawRecord` models, parsers and transports
  (`src/modules/<m>/infra/`).
- **Rule:** a raw column has the type the partner delivers, no conversion beyond it (docs/architecture.md, Partner modules and ELT).
  - A CSV has no types, so its fields are text.
  - An API field the partner returns as a number, a boolean or a documented date keeps that type.
- **Violation looks like:**
  - a CSV field stored as `Integer`, `Numeric` or `Date`, or converted with `int()`, `Decimal()` or `strptime()` before the raw write;
  - an API number stored as text, or an API string parsed into a date when the partner's contract doesn't type it as one.
- **Fix:** store the value with the partner's own type. Conversions go to the Transform step, in an application module.
- **Why:** the raw layer is the record of what the partner said. A conversion there can lose information (precision, leading zeros, formats), and nobody can rebuild it later.

### INF-ELT-002: No cleaning in a partner's Load

- **Scope:** modules with `ROLE = "partner"`: their parsers and the code that builds `RawRecord`
  rows (`src/modules/<m>/infra/`, `src/modules/<m>/application/`).
- **Rule:** values reach the raw tables exactly as delivered.
- **Violation looks like:** applied to partner values before the raw write:
  - `strip()`, `lower()`, `upper()` or `replace()`;
  - removing accents or normalizing Unicode;
  - filling defaults for empty values;
  - dropping rows that look invalid;
  - deduplicating;
  - merging fields.
  
  Tolerating a known artifact of the format is not cleaning, as long as it is explicit and tested (for example, a separator a partner always leaves at the end of each CSV row).
- **Fix:** keep the raw value. Cleaning, deduplication and standardization go to the Transform step. If the format is unexpected, return a `Failure`; never guess.
- **Why:** cleaning in the Load hides what the partner really sent, and makes every later Transform depend on choices nobody can see.

### INF-TASK-001: An outbox task is idempotent

- **Scope:** outbox tasks (`src/modules/<m>/application/tasks/*.py`) and the use cases they run.
- **Rule:** running a task twice with the same payload has the same effect as running it once,
  and the second run succeeds (docs/architecture.md, Deferred work).
- **Violation looks like:**
  - a task whose use case returns a `Failure` when the work is already done (`already parsed`,
    `already downloaded`), which the task raises: a second delivery is recorded as a failure and
    retried forever;
  - a task that appends without a natural key (a second run duplicates rows, uploads or
    enqueued tasks);
  - a side effect outside the database that a second run repeats (a second e-mail, a second
    upload under a new name).
- **Fix:** check first and treat "already done" as success (return the existing result), write
  under a natural key (unique constraint, deterministic blob path), and enqueue follow-ups under
  the same transaction as the write.
- **Why:** delivery is at least once. The queue (Cloud Tasks) may deliver twice, the relay
  republishes what it can't prove was delivered, and a task that failed is tried again. Only an
  idempotent task makes that safe.
