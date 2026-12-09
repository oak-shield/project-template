import importlib
from collections import defaultdict

from src.infra.database.models.base import BaseModel
from tests.architecture._harness import (
    Violation,
    assert_no_violations,
    import_all_src,
    location_of,
    module_names,
    module_of,
)


def _module_base(module: str) -> type | None:
    """The abstract `<Module>Model` declared in src/modules/<m>/infra/database/models/base.py."""
    try:
        mod = importlib.import_module(f"src.modules.{module}.infra.database.models.base")
    except ModuleNotFoundError:
        return None
    for obj in vars(mod).values():
        if (
            isinstance(obj, type)
            and obj.__module__ == mod.__name__
            and issubclass(obj, BaseModel)
            and obj.__dict__.get("__abstract__")
            and "get_table_prefix" in obj.__dict__
        ):
            return obj
    return None


def _models_by_module() -> dict[str, list[type]]:
    import_all_src()
    found: dict[str, list[type]] = defaultdict(list)
    for mapper in BaseModel.registry.mappers:
        module = module_of(mapper.class_)
        if module is not None:
            found[module].append(mapper.class_)
    return found


def test_model_001_inherits_module_base() -> None:
    violations = []
    for module, models in _models_by_module().items():
        base = _module_base(module)
        for model in models:
            if base is not None and issubclass(model, base):
                continue
            expected = base.__name__ if base else f"{module.capitalize()}Model"
            violations.append(
                Violation(
                    rule="MODEL-001",
                    key=f"{module}.{model.__name__}",
                    message=f"{model.__name__} does not inherit from the module base {expected}",
                    location=location_of(model),
                    fix=(
                        f"inherit from {expected} (src/modules/{module}/infra/database/models/"
                        "base.py, abstract, defines get_table_prefix()); create it if missing."
                    ),
                    why="the module base gives every table the module prefix and keeps modules apart.",
                )
            )
    assert_no_violations("MODEL-001", violations)


def test_model_002_visible_to_alembic_and_prefixed() -> None:
    violations = []
    for module, models in _models_by_module().items():
        package = importlib.import_module(f"src.modules.{module}.infra.database.models")
        exported = getattr(package, "__all__", [])
        base = _module_base(module)
        prefix = base.get_table_prefix() if base else None  # type: ignore[attr-defined]
        for model in models:
            if (
                model.__name__ not in exported
                or getattr(package, model.__name__, None) is not model
            ):
                violations.append(
                    Violation(
                        rule="MODEL-002",
                        key=f"{module}.{model.__name__}.export",
                        message=f"{model.__name__} is not exported by {package.__name__}",
                        location=f"src/modules/{module}/infra/database/models/__init__.py",
                        fix=f"import {model.__name__} there and add it to __all__.",
                        why="alembic/env.py imports only the models package; unexported models "
                        "are invisible to autogenerate and their tables never get migrations.",
                    )
                )
            if prefix and not str(model.__tablename__).startswith(prefix):
                violations.append(
                    Violation(
                        rule="MODEL-002",
                        key=f"{module}.{model.__name__}.prefix",
                        message=f"Table '{model.__tablename__}' does not start with '{prefix}'",
                        location=location_of(model),
                        fix=(
                            "build the name with the prefix: `@declared_attr def __tablename__"
                            '(cls): return f"{cls.get_table_prefix()}<name>"`.'
                        ),
                        why="the prefix tells which module owns each table in the shared database.",
                    )
                )
    assert_no_violations("MODEL-002", violations)


def test_model_003_unique_table_prefix() -> None:
    owners: dict[str, list[str]] = defaultdict(list)
    for module in module_names():
        base = _module_base(module)
        if base is not None:
            owners[base.get_table_prefix()].append(module)  # type: ignore[attr-defined]
    violations = [
        Violation(
            rule="MODEL-003",
            key=prefix,
            message=f"Table prefix '{prefix}' is shared by modules {mods}",
            location="src/modules/*/infra/database/models/base.py",
            fix="give each module its own prefix, usually '<module>_'.",
            why="two modules with the same prefix can create colliding tables.",
        )
        for prefix, mods in owners.items()
        if len(mods) > 1
    ]
    assert_no_violations("MODEL-003", violations)
