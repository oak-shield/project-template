"""ARCH-DOC-005's checks on a throwaway tree: what they flag, and the near misses they don't."""

from pathlib import Path

from tests.architecture.test_docs import undocumented_conftests, undocumented_infra_packages

SKILL = ".claude/skills/how-to-test/SKILL.md"


def write(root: Path, path: str, content: str = "") -> None:
    file = root / path
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(content)


def test_a_conftest_missing_from_the_how_to_test_table_is_flagged(tmp_path: Path) -> None:
    write(tmp_path, "tests/conftest.py")
    write(tmp_path, "tests/unit/conftest.py")
    write(tmp_path, SKILL, "| `tests/conftest.py` | settings |\n")

    assert undocumented_conftests(tmp_path) == ["tests/unit/conftest.py"]


def test_a_conftest_named_in_the_table_passes(tmp_path: Path) -> None:
    write(tmp_path, "tests/unit/conftest.py")
    write(tmp_path, SKILL, "| `tests/unit/conftest.py` | `spans` |\n")

    assert undocumented_conftests(tmp_path) == []


def test_a_shared_infra_package_missing_from_the_architecture_is_flagged(tmp_path: Path) -> None:
    write(tmp_path, "src/infra/__init__.py")
    write(tmp_path, "src/infra/database/__init__.py")
    write(tmp_path, "src/infra/observability/__init__.py")
    write(tmp_path, "docs/architecture.md", "see `src/infra/database/session.py`\n")

    assert undocumented_infra_packages(tmp_path) == ["src/infra/observability"]


def test_a_folder_left_with_only_bytecode_is_not_a_package(tmp_path: Path) -> None:
    write(tmp_path, "src/infra/__init__.py")
    write(tmp_path, "src/infra/observability/__pycache__/setup.cpython-313.pyc")
    write(tmp_path, "docs/architecture.md", "nothing about it\n")

    assert undocumented_infra_packages(tmp_path) == []
