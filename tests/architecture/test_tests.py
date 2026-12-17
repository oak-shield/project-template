"""ARCH-TEST-*: rules about the tests themselves.

TEST-001: unit tests use the fakes in tests/fakes/, not mocks (classic, inside-out TDD).
TEST-002: a fixture, or a conftest helper, is defined in one file only (no duplication).
"""

import ast
from collections import defaultdict
from pathlib import Path

from harness.rules import Rule
from tests.architecture._harness import PROJECT_ROOT, Violation, assert_no_violations, rel

TESTS = PROJECT_ROOT / "tests"
UNIT_TESTS = TESTS / "unit"
MOCK_MODULES = ("unittest.mock", "mock", "pytest_mock")


def _mock_usages(path: Path) -> list[str]:
    found: list[str] = []
    for node in ast.walk(ast.parse(path.read_text(), filename=str(path))):
        if isinstance(node, ast.Import):
            found += [a.name for a in node.names if a.name.startswith(MOCK_MODULES)]
        elif isinstance(node, ast.ImportFrom) and (node.module or "").startswith(MOCK_MODULES):
            found.append(node.module or "")
        elif isinstance(node, ast.ImportFrom) and node.module == "unittest":
            found += [f"unittest.{a.name}" for a in node.names if a.name == "mock"]
        elif isinstance(node, ast.arguments):
            found += ["mocker fixture" for a in node.args if a.arg == "mocker"]
    return found


def test_test_001_unit_tests_use_fakes_not_mocks() -> None:
    violations = [
        Violation(
            rule=Rule.TEST_001,
            key=rel(path),
            message=f"unit test uses mocks ({', '.join(sorted(set(usages)))})",
            location=rel(path),
            fix="use the doubles in tests/fakes/ (FakeUnitOfWork, FakeHttpTransport, "
            "FakeBlobStorage) and real collaborators where they are cheap; add a fake there "
            "if one is missing (skill `how-to-test`).",
            why="inside-out TDD tests behaviour through real objects; mocks pin the calls "
            "between layers and break on every refactor (docs/architecture.md).",
        )
        for path in sorted(UNIT_TESTS.rglob("*.py"))
        if (usages := _mock_usages(path))
    ]
    assert_no_violations(Rule.TEST_001, violations)


def _is_fixture(function: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    """`@pytest.fixture`, `@pytest_asyncio.fixture` or `@fixture`, with or without arguments."""
    for decorator in function.decorator_list:
        target = decorator.func if isinstance(decorator, ast.Call) else decorator
        name = target.attr if isinstance(target, ast.Attribute) else getattr(target, "id", "")
        if name == "fixture":
            return True
    return False


def _shared_definitions(path: Path) -> list[str]:
    """Names other tests could reuse: fixtures anywhere, and every top-level conftest function."""
    tree = ast.parse(path.read_text(), filename=str(path))
    return [
        node.name
        for node in tree.body
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)
        and (_is_fixture(node) or path.name == "conftest.py")
    ]


def test_test_002_no_duplicated_fixtures_or_conftest_helpers() -> None:
    defined_in: dict[str, list[str]] = defaultdict(list)
    for path in sorted(TESTS.rglob("*.py")):
        for name in _shared_definitions(path):
            defined_in[name].append(rel(path))

    violations = [
        Violation(
            rule=Rule.TEST_002,
            key=name,
            message=f"'{name}' is defined in {len(files)} files",
            location=", ".join(files),
            fix="keep one definition in the conftest.py at the lowest directory both tests "
            "share (tests/conftest.py for integration + e2e infra) and delete the copies "
            "(skill `how-to-test`, Where fixtures live).",
            why="duplicated fixtures drift apart: a fix to one copy (cleanup, isolation) "
            "silently misses the others.",
        )
        for name, files in sorted(defined_in.items())
        if len(files) > 1
    ]
    assert_no_violations(Rule.TEST_002, violations)
