import tomllib

from dependency_injector import providers

from src.appcontainer import AppContainer
from tests.architecture._harness import (
    MODULES_DIR,
    PROJECT_ROOT,
    Violation,
    assert_no_violations,
    container_class,
    module_names,
)

REQUIRED = ("container.py", "application", "infra")


def test_mod_001_module_skeleton() -> None:
    violations = [
        Violation(
            rule="MOD-001",
            key=f"{module}.{entry}",
            message=f"Module '{module}' is missing '{entry}'",
            location=f"src/modules/{module}/",
            fix=(
                f"create src/modules/{module}/{entry} following src/modules/example "
                "(the new-module skill scaffolds the full skeleton)."
            ),
            why="every module has the same shape, so code and rules can be located predictably.",
        )
        for module in module_names()
        for entry in REQUIRED
        if not (MODULES_DIR / module / entry).exists()
    ]
    assert_no_violations("MOD-001", violations)


def test_mod_002_container_registered_in_app_container() -> None:
    registered = {
        p.container.declarative_parent
        for p in AppContainer.providers.values()
        if isinstance(p, providers.Container)
    }
    violations = []
    for module in module_names():
        cls = container_class(module)
        if cls is None or cls in registered:
            continue
        violations.append(
            Violation(
                rule="MOD-002",
                key=module,
                message=f"{cls.__name__} is not registered in AppContainer",
                location=f"src/modules/{module}/container.py",
                fix=(
                    f"add `{module} = providers.Container({cls.__name__}, ...)` to "
                    "src/appcontainer.py, wiring its providers.Dependency() inputs."
                ),
                why="an unregistered module container is dead code: nothing can reach its use cases.",
            )
        )
    assert_no_violations("MOD-002", violations)


def test_mod_003_module_covered_by_layers_contract() -> None:
    config = tomllib.loads((PROJECT_ROOT / "pyproject.toml").read_text())
    contracts = config["tool"]["importlinter"]["contracts"]
    layered = {
        c
        for contract in contracts
        if contract.get("id") == "module-layers"
        for c in contract.get("containers", [])
    }
    violations = [
        Violation(
            rule="MOD-003",
            key=module,
            message=f"Module '{module}' is not checked by the 'module-layers' import contract",
            location="pyproject.toml [tool.importlinter] id = module-layers",
            fix=f'add "src.modules.{module}" to `containers` of the module-layers contract.',
            why="layer rules only protect modules listed in the contract.",
        )
        for module in module_names()
        if f"src.modules.{module}" not in layered
    ]
    assert_no_violations("MOD-003", violations)
