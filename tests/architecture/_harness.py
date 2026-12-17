"""Harness · **sensors** (feedback, computational): discovery and reporting for ARCH rules.

Each ARCH-ID has its guide in docs/architecture.md; the full map is docs/harness.md.

Every architecture test collects `Violation`s and hands them to `assert_no_violations`.
Failure messages are written for whoever fixes them (human or coding agent):
rule id, where, how to fix, and why. Rules are documented in docs/architecture.md.
"""

from __future__ import annotations

import ast
import importlib
import inspect
import pkgutil
from collections.abc import Iterator
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from types import ModuleType

import pytest

from harness.rules import Rule
from tests.architecture.known_gaps import KNOWN_GAPS

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SRC_DIR = PROJECT_ROOT / "src"
MODULES_DIR = SRC_DIR / "modules"


# --------------------------------------------------------------------------- reporting


@dataclass(frozen=True)
class Violation:
    rule: Rule
    key: str  # stable identifier, used by KNOWN_GAPS (e.g. "example.CreateNote")
    message: str
    location: str
    fix: str
    why: str

    def render(self) -> str:
        return (
            f"[{self.rule.label}] {self.message}\n"
            f"  at {self.location}\n"
            f"  Fix: {self.fix}\n"
            f"  Why: {self.why}"
        )


def assert_no_violations(rule: Rule, violations: list[Violation]) -> None:
    """Fail on violations not listed in KNOWN_GAPS, and on stale KNOWN_GAPS entries."""
    gaps = KNOWN_GAPS.get(rule, {})
    found_keys = {v.key for v in violations}

    unexpected = [v for v in violations if v.key not in gaps]
    stale = sorted(set(gaps) - found_keys)

    problems = [v.render() for v in unexpected]
    problems += [
        f"[{rule.label}] Known gap '{key}' is fixed (or renamed) but still listed\n"
        f"  at tests/architecture/known_gaps.py\n"
        f"  Fix: remove '{key}' from KNOWN_GAPS[Rule.{rule.name}].\n"
        f"  Why: the allowlist must only contain real, current debt."
        for key in stale
    ]
    if problems:
        # pytrace=False: print only the actionable message, not the test's traceback.
        pytest.fail("\n\n".join(problems), pytrace=False)


# --------------------------------------------------------------------------- discovery


def rel(path: str | Path) -> str:
    return str(Path(path).resolve().relative_to(PROJECT_ROOT))


def location_of(obj: object) -> str:
    target = inspect.unwrap(obj) if callable(obj) else obj  # type: ignore[arg-type]
    try:
        file = inspect.getsourcefile(target)  # type: ignore[arg-type]
        _, line = inspect.getsourcelines(target)  # type: ignore[arg-type]
    except (TypeError, OSError):
        return getattr(obj, "__module__", "?")
    return f"{rel(file or '?')}:{line}"


def module_names() -> list[str]:
    return sorted(
        p.name for p in MODULES_DIR.iterdir() if p.is_dir() and (p / "__init__.py").exists()
    )


@cache
def import_all_src() -> tuple[ModuleType, ...]:
    """Import every module under src/ so registries (models, tasks) are complete."""
    import src

    imported = [src]
    for info in pkgutil.walk_packages(src.__path__, prefix="src."):
        imported.append(importlib.import_module(info.name))
    return tuple(imported)


def module_of(obj: object) -> str | None:
    """Business module name ("example") that defines `obj`, or None if outside src.modules."""
    parts = getattr(obj, "__module__", "").split(".")
    if len(parts) >= 3 and parts[:2] == ["src", "modules"]:
        return parts[2]
    return None


def classes_in(package: str) -> Iterator[type]:
    """Classes defined (not just imported) inside `package` and its submodules."""
    for mod in import_all_src():
        if mod.__name__ == package or mod.__name__.startswith(package + "."):
            for _, obj in inspect.getmembers(mod, inspect.isclass):
                if obj.__module__ == mod.__name__:
                    yield obj


def use_cases(module: str) -> list[type]:
    """A use case is a class in src/modules/<m>/application/ that defines `perform`."""
    return [
        cls for cls in classes_in(f"src.modules.{module}.application") if "perform" in cls.__dict__
    ]


def container_class(module: str) -> type | None:
    try:
        mod = importlib.import_module(f"src.modules.{module}.container")
    except ModuleNotFoundError:
        return None
    from dependency_injector import containers

    for _, obj in inspect.getmembers(mod, inspect.isclass):
        if obj.__module__ == mod.__name__ and issubclass(obj, containers.DeclarativeContainer):
            return obj
    return None


def ast_of(path: Path) -> ast.Module:
    return ast.parse(path.read_text(), filename=str(path))


def models_by_module() -> dict[str, list[type]]:
    """Mapped SQLAlchemy models, grouped by the business module that defines them."""
    from collections import defaultdict

    from src.infra.database.models.base import BaseModel

    import_all_src()
    found: dict[str, list[type]] = defaultdict(list)
    for mapper in BaseModel.registry.mappers:
        module = module_of(mapper.class_)
        if module is not None:
            found[module].append(mapper.class_)
    return found


def module_role(module: str) -> str | None:
    """`ROLE` declared in src/modules/<m>/__init__.py (partner, application, platform)."""
    return getattr(importlib.import_module(f"src.modules.{module}"), "ROLE", None)
