"""ARCH-TRANSPORT-*: how a module talks to an external provider over HTTP (docs/architecture.md).

TRANSPORT-001: each provider is a package `infra/transports/http/<provider>/`: `transport.py`
               (only the transport class), `request.py` (how requests are built), `response.py`
               (what comes back, parsed), all re-exported by `__init__.py`.
"""

import ast
import importlib
from pathlib import Path

from harness.rules import Rule
from tests.architecture._harness import (
    PROJECT_ROOT,
    Violation,
    assert_no_violations,
    ast_of,
    module_names,
    rel,
)

FIX = (
    "make it a package infra/transports/http/<provider>/: the transport class in transport.py, "
    "request building (params, paths, headers) in request.py, what it returns (response models, "
    "parsing) in response.py, and re-export them from <provider>/__init__.py."
)
WHY = (
    "each provider's contract, what we send and what comes back, is found by name and apart "
    "from the code that calls it."
)


def _public_names(path: Path) -> list[str]:
    """Top-level classes and functions of a file, private ones (`_x`) excluded."""
    if not path.is_file():
        return []
    return [
        node.name
        for node in ast_of(path).body
        if isinstance(node, ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef)
        and not node.name.startswith("_")
    ]


def _violation(key: str, message: str, location: Path, fix: str = FIX) -> Violation:
    return Violation(
        rule=Rule.TRANSPORT_001,
        key=key,
        message=message,
        location=rel(location),
        fix=fix,
        why=WHY,
    )


def test_transport_001_a_provider_is_a_package_with_request_response_and_transport() -> None:
    violations = []
    for module in module_names():
        http = PROJECT_ROOT / "src/modules" / module / "infra/transports/http"
        if not http.is_dir():
            continue
        for loose in sorted(http.glob("*.py")):
            if loose.name != "__init__.py":
                violations.append(
                    _violation(
                        f"loose:{module}.{loose.stem}",
                        f"transports/http/{loose.name} is not a provider package",
                        loose,
                    )
                )
        for provider in sorted(p for p in http.iterdir() if (p / "__init__.py").is_file()):
            transport = provider / "transport.py"
            if not transport.is_file():
                violations.append(
                    _violation(
                        f"missing:{module}.{provider.name}",
                        f"provider {provider.name} has no transport.py",
                        provider,
                    )
                )
                continue
            for node in ast_of(transport).body:
                if isinstance(node, ast.ClassDef) and not node.name.endswith("Transport"):
                    violations.append(
                        _violation(
                            f"class:{module}.{provider.name}.{node.name}",
                            f"{node.name} is defined in {provider.name}/transport.py",
                            transport,
                            fix=f"move it to {provider.name}/request.py (what we send) or "
                            f"{provider.name}/response.py (what comes back) and re-export it "
                            "from the package __init__.py.",
                        )
                    )
            package = importlib.import_module(
                f"src.modules.{module}.infra.transports.http.{provider.name}"
            )
            for part in ("transport", "request", "response"):
                for name in _public_names(provider / f"{part}.py"):
                    if not hasattr(package, name):
                        violations.append(
                            _violation(
                                f"export:{module}.{provider.name}.{name}",
                                f"{provider.name}/__init__.py does not re-export {name}",
                                provider / "__init__.py",
                                fix=f"add `from {package.__name__}.{part} import {name}` to the "
                                "package __init__.py, with __all__.",
                            )
                        )
    assert_no_violations(Rule.TRANSPORT_001, violations)
