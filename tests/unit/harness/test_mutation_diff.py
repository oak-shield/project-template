"""scripts/mutation_diff.py: mutants of the changed lines only, reported per surviving mutant."""

import subprocess
import sys

from tests.unit.harness.conftest import DOUBLE, PROJECT_ROOT, Repo

SCRIPT = PROJECT_ROOT / "scripts/mutation_diff.py"

ADULT = "\n\ndef is_adult(age: int) -> bool:\n    return age >= 18\n"
WEAK_TEST_ADULT = (
    "from src.app.calc import is_adult\n\n\ndef test_adult():\n    assert is_adult(30)\n"
)
STRONG_TEST_ADULT = (
    "from src.app.calc import is_adult\n\n\n"
    "def test_adult():\n"
    "    assert is_adult(18)\n"
    "    assert not is_adult(17)\n"
)


def run(repo: Repo, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        cwd=repo.root,
        capture_output=True,
        text=True,
        timeout=300,
    )


def test_survivor_on_a_changed_line_is_reported(mutmut_repo: Repo) -> None:
    mutmut_repo.write("src/app/calc.py", DOUBLE + ADULT)
    mutmut_repo.write("tests/unit/test_adult.py", WEAK_TEST_ADULT)

    result = run(mutmut_repo)

    assert result.returncode == 0, result.stdout + result.stderr
    assert "[MUT-001]" in result.stdout
    assert "src/app/calc.py:6" in result.stdout
    assert "age > 18" in result.stdout  # the surviving mutant's diff
    assert "Fix:" in result.stdout


def test_strict_blocks_on_a_survivor(mutmut_repo: Repo) -> None:
    mutmut_repo.write("src/app/calc.py", DOUBLE + ADULT)
    mutmut_repo.write("tests/unit/test_adult.py", WEAK_TEST_ADULT)

    result = run(mutmut_repo, "--strict")

    assert result.returncode == 1, result.stdout + result.stderr
    assert "[MUT-001]" in result.stdout


def test_killed_mutants_report_no_survivor(mutmut_repo: Repo) -> None:
    mutmut_repo.write("src/app/calc.py", DOUBLE + ADULT)
    mutmut_repo.write("tests/unit/test_adult.py", STRONG_TEST_ADULT)

    result = run(mutmut_repo, "--strict")

    assert result.returncode == 0, result.stdout + result.stderr
    assert "[MUT-001]" not in result.stdout
    assert "0 survived" in result.stdout


def test_lines_the_change_did_not_touch_are_not_mutated(mutmut_repo: Repo) -> None:
    mutmut_repo.write("src/app/calc.py", DOUBLE + ADULT)
    mutmut_repo.write("tests/unit/test_adult.py", WEAK_TEST_ADULT)
    mutmut_repo.commit("weak test, already on the base")
    mutmut_repo.write("src/app/calc.py", DOUBLE.replace("x * 2", "2 * x") + ADULT)

    result = run(mutmut_repo, "--strict")

    assert result.returncode == 0, result.stdout + result.stderr
    assert "src/app/calc.py:6" not in result.stdout


def test_branch_is_diffed_against_its_base(mutmut_repo: Repo) -> None:
    base = mutmut_repo.git("rev-parse", "HEAD").strip()
    mutmut_repo.write("src/app/calc.py", DOUBLE + ADULT)
    mutmut_repo.write("tests/unit/test_adult.py", WEAK_TEST_ADULT)
    mutmut_repo.commit("feature")

    result = run(mutmut_repo, "--base", base)

    assert "src/app/calc.py:6" in result.stdout, result.stdout + result.stderr


def test_change_outside_the_mutated_paths_has_nothing_to_mutate(mutmut_repo: Repo) -> None:
    mutmut_repo.write("src/other.py", "def untouched() -> int:\n    return 2\n")

    result = run(mutmut_repo, "--strict")

    assert result.returncode == 0, result.stdout + result.stderr
    assert "nothing to mutate" in result.stdout


def test_working_tree_is_never_touched(mutmut_repo: Repo) -> None:
    mutmut_repo.write("src/app/calc.py", DOUBLE + ADULT)
    mutmut_repo.write("tests/unit/test_adult.py", WEAK_TEST_ADULT)

    result = run(mutmut_repo)

    assert "[MUT-001]" in result.stdout, result.stdout + result.stderr
    assert (mutmut_repo.root / "src/app/calc.py").read_text() == DOUBLE + ADULT
    assert not (mutmut_repo.root / ".mutmut-cache").exists()
    assert mutmut_repo.git("status", "--porcelain").splitlines() == [
        " M src/app/calc.py",
        "?? tests/unit/test_adult.py",
    ]
