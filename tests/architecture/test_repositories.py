import inspect
import typing

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from harness.rules import Rule
from src.infra.database.models.soft_delete import SoftDeleteMixin
from src.infra.database.repositories.mixin.read.soft_delete import ReadSoftDeleteMixin
from src.infra.database.repositories.mixin.write.soft_delete import WriteSoftDeleteMixin
from src.infra.database.repositories.read import BaseReadRepository
from src.infra.database.repositories.write import AppendOnlyWriteRepository, BaseWriteRepository
from tests.architecture._harness import (
    Violation,
    assert_no_violations,
    classes_in,
    container_class,
    location_of,
    module_names,
)

# Every write repository inherits AppendOnlyWriteRepository (BaseWriteRepository adds update/delete).
WRITE = AppendOnlyWriteRepository
BASES = (WRITE, BaseReadRepository)


def _repositories() -> list[tuple[str, type]]:
    return [
        (module, cls)
        for module in module_names()
        for cls in classes_in(f"src.modules.{module}.infra.database.repositories")
        if issubclass(cls, BASES)
    ]


def _registered(module: str) -> set[type]:
    """Repository types a module container exposes to a UnitOfWork."""
    cls = container_class(module)
    if cls is None:
        return set()
    types: set[type] = set()
    registry = cls.providers.get("repository_registry")
    if registry is not None:
        types |= set(registry.kwargs.get("repository_map", {}))
    shared = cls.providers.get("repositories")  # repositories a module shares with others
    if shared is not None:
        types |= set(shared.kwargs)
    return types


def _model_of(repo: type) -> type | None:
    for klass in repo.__mro__:
        for base in getattr(klass, "__orig_bases__", ()):
            if typing.get_origin(base) in (*BASES, BaseWriteRepository):
                args = typing.get_args(base)
                if args and isinstance(args[0], type):
                    return args[0]
    return None


def test_repo_001_public_methods_use_repository_error_handler() -> None:
    violations = []
    for module, repo in _repositories():
        for name, fn in inspect.getmembers(repo, inspect.iscoroutinefunction):
            if name.startswith("_") or getattr(fn, "__harness_repository_error_handler__", False):
                continue
            violations.append(
                Violation(
                    rule=Rule.REPO_001,
                    key=f"{module}.{repo.__name__}.{name}",
                    message=f"{repo.__name__}.{name} is missing @repository_error_handler",
                    location=location_of(fn),
                    fix="decorate it with @repository_error_handler "
                    "(src/infra/database/decorators.py).",
                    why="repositories must raise RepositoryError, never raw SQLAlchemyError.",
                )
            )
    assert_no_violations(Rule.REPO_001, violations)


def test_repo_002_write_repositories_are_registered() -> None:
    violations = [
        Violation(
            rule=Rule.REPO_002,
            key=f"{module}.{repo.__name__}",
            message=f"{repo.__name__} is not registered in the {module} container",
            location=f"src/modules/{module}/container.py",
            fix=(
                f"add `{repo.__name__}: {repo.__name__}` to repository_map of "
                "repository_registry (or to `repositories` if other modules share it)."
            ),
            why="uow.get_repository() raises 'Repository not registered' at runtime otherwise.",
        )
        for module, repo in _repositories()
        if issubclass(repo, WRITE) and repo not in _registered(module)
    ]
    assert_no_violations(Rule.REPO_002, violations)


def test_repo_003_read_and_write_repositories_have_the_right_shape() -> None:
    violations = []
    for module, repo in _repositories():
        key = f"{module}.{repo.__name__}"
        hints = typing.get_type_hints(repo.__init__)
        annotations = {typing.get_origin(h) or h for h in hints.values()}
        is_write = issubclass(repo, WRITE)

        if repo.__name__.endswith("WriteRepository") and not is_write:
            violations.append(
                _shape(
                    key,
                    repo,
                    "is named *WriteRepository but does not inherit a write base",
                    "inherit BaseWriteRepository (or AppendOnlyWriteRepository for raw data).",
                )
            )
        if repo.__name__.endswith("ReadRepository") and is_write:
            violations.append(
                _shape(
                    key,
                    repo,
                    "is named *ReadRepository but inherits BaseWriteRepository",
                    "inherit BaseReadRepository.",
                )
            )
        if is_write and AsyncSession not in annotations:
            violations.append(
                _shape(
                    key,
                    repo,
                    "is a write repository without a `session: AsyncSession` parameter",
                    "take `session: AsyncSession` (the UnitOfWork session).",
                )
            )
        if not is_write and async_sessionmaker not in annotations:
            violations.append(
                _shape(
                    key,
                    repo,
                    "is a read repository without a "
                    "`session_factory: async_sessionmaker` parameter",
                    "take `session_factory: async_sessionmaker[AsyncSession]` "
                    "(the read replica), injected from read_session_factory.",
                )
            )
        if not is_write and repo in _registered(module):
            violations.append(
                _shape(
                    key,
                    repo,
                    "is a read repository registered in a UnitOfWork registry",
                    "remove it from repository_map; inject it with "
                    "providers.Factory(..., session_factory=read_session_factory).",
                )
            )
    assert_no_violations(Rule.REPO_003, violations)


def _shape(key: str, repo: type, problem: str, fix: str) -> Violation:
    return Violation(
        rule=Rule.REPO_003,
        key=key,
        message=f"{repo.__name__} {problem}",
        location=location_of(repo),
        fix=fix,
        why="writes go through the UnitOfWork transaction; reads go to the read replica "
        "with their own short sessions.",
    )


def test_repo_004_soft_delete_mixin_requires_soft_delete_model() -> None:
    violations = []
    for module, repo in _repositories():
        if not issubclass(repo, (WriteSoftDeleteMixin, ReadSoftDeleteMixin)):
            continue
        model = _model_of(repo)
        if model is not None and issubclass(model, SoftDeleteMixin):
            continue
        violations.append(
            Violation(
                rule=Rule.REPO_004,
                key=f"{module}.{repo.__name__}",
                message=f"{repo.__name__} uses a soft-delete mixin but its model "
                f"{getattr(model, '__name__', '?')} lacks SoftDeleteMixin",
                location=location_of(repo),
                fix="add SoftDeleteMixin (src/infra/database/models/soft_delete.py) to the model "
                "and generate a migration, or drop the mixin from the repository.",
                why="the mixin queries `deleted_at`, which fails at runtime without the column.",
            )
        )
    assert_no_violations(Rule.REPO_004, violations)
