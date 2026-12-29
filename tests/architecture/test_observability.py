"""ARCH-OBS-*: observability is set up once, and every edge goes through it.

OBS-001: every Typer command in presentation/ goes through @async_command (the CLI edge).
OBS-002: every public async I/O method is @traced (or its client is traced as a whole).
OBS-003: only src/infra/observability configures logging; loggers are getLogger(__name__).
OBS-004: only src/infra/observability imports the OpenTelemetry SDK, instrumentations, exporters.
"""

import ast

from harness.rules import Rule
from tests.architecture._harness import (
    MODULES_DIR,
    SRC_DIR,
    Violation,
    assert_no_violations,
    module_names,
    rel,
)

OBSERVABILITY_DIR = SRC_DIR / "infra" / "observability"
LIFECYCLE = {"aclose", "close"}
SDK_PACKAGES = ("opentelemetry.sdk", "opentelemetry.instrumentation", "opentelemetry.exporter")
SETUP_CALLS = {"basicConfig", "StreamHandler", "FileHandler", "Formatter", "setLogRecordFactory"}


def _decorator_name(decorator: ast.expr) -> str:
    target = decorator.func if isinstance(decorator, ast.Call) else decorator
    if isinstance(target, ast.Attribute):
        return target.attr
    return getattr(target, "id", "")


def commands_without_edge(source: str) -> list[str]:
    """Functions decorated with `@<app>.command(...)` but not with `@async_command(...)`."""
    missing = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            names = {_decorator_name(d) for d in node.decorator_list}
            if "command" in names and "async_command" not in names:
                missing.append(node.name)
    return missing


def untraced_io_methods(source: str) -> list[str]:
    """`Class.method` for each public async method without @traced, in classes that don't hand
    their client to a `trace_*` function (a client traced as a whole)."""
    missing = []
    for cls in ast.parse(source).body:
        if not isinstance(cls, ast.ClassDef):
            continue
        traces_client = any(
            isinstance(node, ast.Call)
            and getattr(node.func, "id", getattr(node.func, "attr", "")).startswith("trace_")
            for node in ast.walk(cls)
        )
        if traces_client:
            continue
        for node in cls.body:
            if not isinstance(node, ast.AsyncFunctionDef):
                continue
            public = not node.name.startswith("_") or node.name == "__call__"
            if (
                public
                and node.name not in LIFECYCLE
                and "traced" not in {_decorator_name(d) for d in node.decorator_list}
            ):
                missing.append(f"{cls.name}.{node.name}")
    return missing


def _io_files() -> list:  # type: ignore[type-arg]
    shared = sorted((SRC_DIR / "infra" / "transports").rglob("adapters/*.py"))
    modules = [
        path
        for folder in ("transport", "transports")
        for path in sorted(MODULES_DIR.glob(f"*/infra/{folder}/**/*.py"))
    ]
    return [
        p for p in shared + modules if p.name not in ("__init__.py", "request.py", "response.py")
    ]


def test_obs_002_every_io_method_is_traced() -> None:
    violations = [
        Violation(
            rule=Rule.OBS_002,
            key=f"{rel(path)}:{method}",
            message=f"{method} does I/O without a span",
            location=rel(path),
            fix="decorate it with `@traced(Category.<DB|HTTP|STORAGE|QUEUE>)` "
            "(src/infra/observability/tracing.py), or, for a client every call goes "
            "through, trace the client once (`trace_http_client`).",
            why="I/O without its span is counted as code: the flow's time per category lies.",
        )
        for path in _io_files()
        for method in untraced_io_methods(path.read_text())
    ]
    assert_no_violations(Rule.OBS_002, violations)


def logging_setup_calls(source: str) -> list[str]:
    """Calls that configure logging, and loggers not named after their module."""
    found = []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
            continue
        name = node.func.attr
        owner = node.func.value
        is_logging = isinstance(owner, ast.Name) and owner.id == "logging"
        if is_logging and name in SETUP_CALLS:
            found.append(f"logging.{name}()")
        elif name == "addHandler":
            found.append(".addHandler()")
        elif is_logging and name == "getLogger":
            argument = node.args[0] if node.args else None
            if not (isinstance(argument, ast.Name) and argument.id == "__name__"):
                literal = ast.unparse(argument) if argument is not None else ""
                found.append(f"logging.getLogger({literal})".replace("'", '"'))
    return found


def test_obs_001_every_cli_command_goes_through_the_edge() -> None:
    violations = [
        Violation(
            rule=Rule.OBS_001,
            key=f"{rel(path)}:{command}",
            message=f"CLI command `{command}` is not decorated with @async_command",
            location=rel(path),
            fix="decorate it with `@async_command(container)` (src/cli_utils.py), right below "
            "`@app.command()`, and make it `async def`.",
            why="async_command is the CLI edge: the flow and its end2end id, and the "
            "unexpected error logged with its stack and turned into exit 1.",
        )
        for module in module_names()
        for path in sorted((MODULES_DIR / module / "presentation").rglob("*.py"))
        for command in commands_without_edge(path.read_text())
    ]
    assert_no_violations(Rule.OBS_001, violations)


def test_obs_003_only_observability_configures_logging() -> None:
    violations = [
        Violation(
            rule=Rule.OBS_003,
            key=f"{rel(path)}:{call}",
            message=f"{call} outside src/infra/observability",
            location=rel(path),
            fix="log with `logger = logging.getLogger(__name__)`; formats, levels and "
            "handlers belong to src/infra/observability/logging.py (configure_logging).",
            why="one configuration puts the end2end and trace ids on every line; a handler "
            "or a logger of its own escapes it.",
        )
        for path in sorted(SRC_DIR.rglob("*.py"))
        if not path.is_relative_to(OBSERVABILITY_DIR)
        for call in logging_setup_calls(path.read_text())
    ]
    assert_no_violations(Rule.OBS_003, violations)


def sdk_imports(source: str) -> list[str]:
    """Modules of the OpenTelemetry SDK, instrumentations or exporters that `source` imports."""
    found = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            found += [a.name for a in node.names if a.name.startswith(SDK_PACKAGES)]
        elif isinstance(node, ast.ImportFrom) and (node.module or "").startswith(SDK_PACKAGES):
            found.append(node.module or "")
    return found


def test_obs_004_only_observability_touches_the_sdk() -> None:
    violations = [
        Violation(
            rule=Rule.OBS_004,
            key=f"{rel(path)}:{module}",
            message=f"imports {module} outside src/infra/observability",
            location=rel(path),
            fix="use the API (`from opentelemetry import trace`) or a helper of "
            "src/infra/observability (`traced`, `trace_engine`, `trace_http_client`, "
            "`start_flow`); add a helper there if one is missing.",
            why="one place builds and wires the SDK; elsewhere a span costs nothing without "
            "it, and swapping a backend touches one package.",
        )
        for path in sorted(SRC_DIR.rglob("*.py"))
        if not path.is_relative_to(OBSERVABILITY_DIR)
        for module in sdk_imports(path.read_text())
    ]
    assert_no_violations(Rule.OBS_004, violations)
