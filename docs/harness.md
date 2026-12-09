# Harness map: guides and sensors

The harness is everything around the coding agent (and us) that steers changes toward a good
codebase. It follows
[Harness engineering for coding agent users](https://martinfowler.com/articles/harness-engineering.html).
This page lists every control in this repository, so it is always clear which ones **guide**
and which ones **sense**.

## The model

- **Guide (feedforward):** tells the agent what good looks like *before* it acts, so the first
  attempt is more likely right. Examples: CLAUDE.md, docs, skills.
- **Sensor (feedback):** checks *after* the agent acts and hands back a fix, so it can correct
  itself before a human reviews. Examples: linters, types, tests, architecture rules.
- **Computational vs inferential:** computational controls are deterministic, fast and cheap
  (tools, tests). Inferential ones rely on an LLM's judgment and are richer but slower and
  non-deterministic.
- **Keep quality left:** the cheaper the sensor, the earlier it runs. Per edit, then end of
  turn, commit, PR, and weekly.
- **Pairs:** a rule should have both a guide and a sensor. A guide without a sensor is never
  checked; a sensor without a guide makes the agent repeat the same mistake.
- **Steering:** when a mistake shows up twice, add or sharpen a control (see the last section).

<!-- harness:map -->
## Guides (feedforward)

| Guide | Kind | When the agent uses it | Where |
|---|---|---|---|
| Project instructions: commands, layout, golden rules, definition of done | inferential | every session (auto-loaded) | `CLAUDE.md` |
| Architecture rules, dependency direction, every ARCH rule with its why | inferential | on demand, and linked from sensor messages | `docs/architecture.md` |
| This map | inferential | when changing the harness | `docs/harness.md` |
| Skill `new-module` (template for a module) | inferential + templates | creating a module | `.claude/skills/new-module/` |
| Skill `new-use-case` | inferential + templates | adding a use case | `.claude/skills/new-use-case/` |
| Skill `new-migration` | inferential | changing a model | `.claude/skills/new-migration/` |
| Skill `how-to-test` | inferential | writing or fixing tests | `.claude/skills/how-to-test/` |
| Ambient affordances: fixed module layout, `Result`, ports as `Protocol`, test fakes, approved fixtures | computational | while writing code | `src/modules/*`, `src/types/`, `src/infra/**/ports/`, `tests/fakes/`, `tests/fixtures/` |

## Sensors (feedback)

When a sensor runs:
- **edit:** after each Edit/Write, via the PostToolUse hook `post_edit_ruff.py`;
- **turn:** when the agent stops, via the Stop hook `stop_check.py` (`make -k check`, plus
  `make test-integration` if docker is up);
- **commit:** pre-commit;
- **PR:** CI `sensors: fast` and `sensors: integration`;
- **weekly:** CI `sensors: continuous`, informative.

| Sensor | Kind | What it catches | edit | turn | commit | PR | weekly | Run it |
|---|---|---|:-:|:-:|:-:|:-:|:-:|---|
| ruff (lint + format) | computational | style, bugs, `print` | ✓ | ✓ | ✓ | ✓ | | `make lint` |
| mypy strict | computational | type errors (overrides list = typing debt) | | ✓ | ✓ | ✓ | | `make typecheck` |
| import-linter contracts `kernel-pure`, `infra-agnostic`, `modules-independent`, `module-layers` | computational | forbidden imports between layers and modules | | ✓ | ✓ | ✓ | | `make arch` |
| Architecture rules `tests/architecture` (ARCH-MOD, MODEL, REPO, UC, CFG, TASK, DOC) | computational | structural conventions the imports can't express | | ✓ | ✓ | ✓ | | `make arch` |
| Unit tests | computational | use case behaviour with fakes | | ✓ | | ✓ | | `make test-unit` |
| Integration + e2e (approved fixtures) | computational | real Postgres, GCS emulator, real CLI process | | ✓* | | ✓ | | `make test-integration` |
| `alembic check` | computational | models drifting from migrations | | | ✓ | ✓ | | pre-commit / CI |
| Migrations round trip | computational | irreversible downgrades | | | | ✓ | | CI |
| Drift: vulture + deptry | computational | dead code, unused or missing dependencies | | | | | ✓ | `make drift` |
| Mutation: mutmut | computational | assertions the tests don't make | | | | | ✓ | `make mutation` |
| Inferential review | inferential | semantic issues: over-engineering, wrong intent | | | | | | **gap**: only `/code-review` on demand |

\* only when the compose Postgres is healthy; otherwise the hook warns.

## Guide ↔ sensor pairs

| Rule | Guide (taught in) | Sensor (checked by) |
|---|---|---|
| Modules don't import each other (except `outbox.public`) | `CLAUDE.md`, `docs/architecture.md` | contract `modules-independent` |
| Layers inside a module go one way | `docs/architecture.md`, skill `new-module` | contract `module-layers`, ARCH-MOD-003 |
| Shared infra knows no module; kernel imports nothing | `docs/architecture.md` | contracts `infra-agnostic`, `kernel-pure` |
| Module skeleton, container registered | skill `new-module` | ARCH-MOD-001, ARCH-MOD-002 |
| Models: module base, exported, prefixed, unique prefix | `CLAUDE.md`, skill `new-module` | ARCH-MODEL-001..003 |
| Repositories: error handler, registered, read vs write, soft delete | `CLAUDE.md`, `docs/architecture.md` | ARCH-REPO-001..004 |
| Use case: `@error_handler`, `Result`, injected deps, unit test, provided | skill `new-use-case`, `CLAUDE.md` | ARCH-UC-001..005 |
| Settings documented; no config read at import | `CLAUDE.md` | ARCH-CFG-001, ARCH-CFG-002 |
| Outbox tasks live in `application/` and are importable | `docs/architecture.md` | ARCH-TASK-001, ARCH-TASK-002 |
| Every control is on this map | this page | ARCH-DOC-001 |
| Migrations match models and are reversible | skill `new-migration` | `alembic check`, CI round trip |
| Behaviour changes come with a failing-first test | skill `how-to-test`, `CLAUDE.md` | unit + e2e tests, mutation (weekly) |
| Typed code | `CLAUDE.md` | mypy strict |
| No cross-module foreign keys or SQL on another module's tables | `docs/architecture.md` (prefixes) | **gap**: no sensor yet |
| `public.py` exposes only a deliberate surface | `docs/architecture.md` | **gap**: no sensor yet |
<!-- /harness:map -->

## Lifecycle of a change

```
guides loaded ──▶ agent edits ──▶ ruff (edit) ──▶ make check + integration (turn)
   CLAUDE.md          │                                   │ fails? Claude gets [ARCH-*] Fix/Why
   skills             ▼                                   ▼
   docs          pre-commit (commit) ──▶ CI fast + integration (PR) ──▶ human review
                                                                           │
                              weekly: drift + mutation ◀───────────────────┘
```

## Adding or changing a control (steering)

1. Decide what is missing: the agent didn't know (add a **guide**), the mistake wasn't
   caught (add a **sensor**), or both. Prefer computational sensors; run them as early as
   they are cheap.
2. **Guide:** add it to `CLAUDE.md` (one line), `docs/architecture.md` or a skill, and label
   it (`> Harness · guide …` under a skill's frontmatter).
3. **Sensor:** an import-linter contract (`pyproject.toml`, with
   `broken_contract_guidance`) or an ARCH rule in `tests/architecture/` (message with
   Fix and Why). Prove it with a negative test: break the rule on purpose and see it fail.
4. Add the row to this map and to the pairs table. ARCH-DOC-001 fails if a skill, hook,
   contract, ARCH rule family or sensor make target is missing here.
