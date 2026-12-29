---
name: new-module
description: Scaffold a new business module under src/modules/<name> (container, layers, model base with table prefix, AppContainer wiring, import-linter contract). Use when adding a new bounded context or module.
---

> Harness · **guide** (feedforward, inferential). Checked by: ARCH-MOD-001..004, ARCH-MODEL-001..003, ARCH-ELT-001/002, contract `module-layers`. Map: `docs/harness.md`.

# New module

The harness template for a module. Every step below is checked by `make arch`
(MOD-*, MODEL-*, the import-linter `module-layers` contract). `src/modules/example` is the reference.

## Steps (`<m>` = module name, snake_case; `<M>` = PascalCase)

1. **Skeleton:** create `__init__.py` in each package:
   ```
   src/modules/<m>/
     __init__.py
     container.py
     application/__init__.py
     infra/__init__.py
     infra/database/__init__.py
     infra/database/models/__init__.py
     infra/database/models/base.py
     infra/database/repositories/__init__.py
     presentation/__init__.py          # only if it exposes CLI/API
   ```
2. **Role** (MOD-004), in `src/modules/<m>/__init__.py`: `ROLE = "partner"` for an external
   provider, `"application"` for a product domain, `"platform"` for shared machinery.
   A **partner** only Extracts and Loads (docs/architecture.md, Partner modules and ELT):
   its models inherit `IngestionRecord` (a file, an API call or batch) or `RawRecord` (data as
   delivered, with a foreign key to its ingestion), and raw repositories inherit
   `AppendOnlyWriteRepository` (ELT-001/002). Cleaning goes to an application module.
3. **Model base** (`infra/database/models/base.py`), with a prefix that is unique across modules
   (MODEL-003):
   ```python
   from src.infra.database.models.base import BaseModel

   class <M>Model(BaseModel):
       __abstract__ = True

       @staticmethod
       def get_table_prefix() -> str:
           return "<m>_"
   ```
4. **Container** (`container.py`): its inputs are `providers.Dependency()`, and it never imports
   another module's container.
   ```python
   from dependency_injector import containers, providers
   from src.infra.database.repository_registry import RepositoryRegistry

   class <M>Container(containers.DeclarativeContainer):
       uow_provider = providers.Dependency()
       read_session_factory = providers.Dependency()
       shared_repositories = providers.Dependency(instance_of=dict)

       repository_registry = providers.Singleton(
           RepositoryRegistry,
           repository_map={},  # add write repositories here (REPO-002)
           shared_repositories=shared_repositories,
       )
   ```
5. **Wire it in `src/appcontainer.py`** (MOD-002):
   ```python
   <m> = providers.Container(
       <M>Container,
       uow_provider=uow,
       read_session_factory=read_session_factory,
       shared_repositories=outbox.repositories,
   )
   ```
6. **Layers contract:** add `"src.modules.<m>"` to `containers` of the `module-layers` contract
   in `pyproject.toml` (MOD-003).
7. **New settings?** Add them to `src/config/settings.py` and `.env.example` (CFG-001).
8. **CLI?** Create `presentation/cli.py` with `<m>_cli(container)` (see `src/modules/example/presentation/cli.py`)
   and add it in `src/main_cli.py`; its output goes through presenters in
   `presentation/presenters/` (ARCH-PRES-002/003). **API?** Create `presentation/api.py` with
   `<m>_router(container)` (see `src/modules/example/presentation/api.py`) and include it in
   `src/main_api.py`. Each CLI command is `@app.command()` then `@async_command(container)`
   (ARCH-OBS-001); log with `logging.getLogger(__name__)` only (ARCH-OBS-003).
   An HTTP transport is a package `infra/transports/http/<provider>/` (ARCH-TRANSPORT-001). In it
   or any other adapter in `infra/`, each public async method is `@traced(Category.HTTP)` (or
   STORAGE, QUEUE, DB), so its time shows in the flow (ARCH-OBS-002).
9. **Tests:** they mirror the layers (TDD-003 matches tests to layers by path). Create
   `__init__.py` in `tests/unit/modules/<m>/`, `tests/unit/modules/<m>/infra/` and
   `tests/unit/modules/<m>/application/` (plus `tests/integration/modules/<m>/infra/` and
   `tests/e2e/modules/<m>/` when needed). Then build inside-out: skill `tdd`.
10. Run `make docs` (its ER diagram and README entry), then `make check`. `alembic/env.py` discovers `src/modules/*/infra/database/models` on its own.
   Models come later: see the `new-migration` skill.

Use cases go in with the `new-use-case` skill.
