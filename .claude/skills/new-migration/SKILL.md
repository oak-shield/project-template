---
name: new-migration
description: Create, review and verify an Alembic migration after changing SQLAlchemy models. Use whenever a model/column/index/enum changes.
---

> Harness · **guide** (feedforward, inferential). Checked by: `alembic check` (pre-commit + CI), CI migrations round trip, ARCH-MODEL-002. Map: `docs/harness.md`.

# New migration

1. Make sure the model follows MODEL-001/002: it inherits the module base, it is exported in
   `models/__init__.py`, and its table name uses `cls.get_table_prefix()`. Otherwise autogenerate
   won't see it.
2. Databases must be up: `docker compose up -d`, then `make migrate` so the dev database is at head.
3. Generate it: `make migration name="<short imperative description>"`.
4. **Review the file in `alembic/versions/`.** Autogenerate is a draft:
   - Enums: `sa.Enum(..., name=...)` is created in `upgrade`, and `downgrade` must drop the type
     (`sa.Enum(name=...).drop(op.get_bind())`).
   - Renames show up as drop + add. Rewrite them as `op.alter_column(..., new_column_name=...)`
     so no data is lost.
   - New NOT NULL columns on tables with data need a `server_default`, or a backfill step.
   - Index and constraint names come from `NAMING_CONVENTION` (`src/infra/database/models/base.py`).
     Don't hand-name them.
   - The table names have the module prefix.
5. Check the round trip on the test database:
   `make migrate-test && make downgrade-test && make migrate-test`.
6. `uv run alembic -x env_file=.env check` must print "No new upgrade operations detected"
   (the pre-commit `alembic-check` hook runs it too).
7. `make check` and `make test-integration`.
