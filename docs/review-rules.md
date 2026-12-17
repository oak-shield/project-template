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
