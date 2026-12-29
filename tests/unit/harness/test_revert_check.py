"""scripts/revert_check.py: changed tests must fail without the change in src/."""

import subprocess
import sys

from tests.unit.harness.conftest import PROJECT_ROOT, Repo

SCRIPT = PROJECT_ROOT / "scripts/revert_check.py"


def run(repo: Repo, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        cwd=repo.root,
        capture_output=True,
        text=True,
        timeout=120,
    )


def change_greeting(repo: Repo) -> None:
    repo.write("src/greeting.py", 'def greet() -> str:\n    return "hello"\n')


class TestLocal:
    def test_test_that_fails_without_the_change_passes(self, repo: Repo) -> None:
        change_greeting(repo)
        repo.write(
            "tests/unit/test_greeting.py",
            "from src.greeting import greet\n\n\ndef test_greet():\n    assert greet() == 'hello'\n",
        )

        result = run(repo)

        assert result.returncode == 0, result.stdout + result.stderr

    def test_test_that_passes_without_the_change_is_blocked(self, repo: Repo) -> None:
        change_greeting(repo)
        repo.write(
            "tests/unit/test_weak.py",
            "from src.greeting import greet\n\n\ndef test_weak():\n    assert greet()\n",
        )

        result = run(repo)

        assert result.returncode == 1
        assert "[TDD-001]" in result.stdout
        assert "tests/unit/test_weak.py" in result.stdout
        assert "Fix:" in result.stdout

    def test_new_module_failing_on_import_counts_as_red(self, repo: Repo) -> None:
        repo.write("src/farewell.py", 'def bye() -> str:\n    return "bye"\n')
        repo.write(
            "tests/unit/test_farewell.py",
            "from src.farewell import bye\n\n\ndef test_bye():\n    assert bye() == 'bye'\n",
        )

        result = run(repo)

        assert result.returncode == 0, result.stdout + result.stderr

    def test_src_change_without_tests_only_notes_locally(self, repo: Repo) -> None:
        change_greeting(repo)

        result = run(repo)

        assert result.returncode == 0
        assert "no test" in result.stdout.lower()

    def test_no_src_change_has_nothing_to_prove(self, repo: Repo) -> None:
        repo.write("tests/unit/test_extra.py", "def test_extra():\n    assert True\n")

        result = run(repo)

        assert result.returncode == 0

    def test_refactor_marker_skips_the_check(self, repo: Repo) -> None:
        change_greeting(repo)
        repo.write("tests/unit/test_weak.py", "def test_weak():\n    assert True\n")
        repo.write(".claude/hooks/.no_behaviour_change", "renaming only\n")

        result = run(repo)

        assert result.returncode == 0
        assert "renaming only" in result.stdout

    def test_unit_scope_ignores_e2e_tests(self, repo: Repo) -> None:
        change_greeting(repo)
        repo.write("tests/e2e/__init__.py", "")
        repo.write("tests/e2e/test_weak.py", "def test_weak():\n    assert True\n")

        result = run(repo, "--scope", "unit")

        assert result.returncode == 0
        assert "no test" in result.stdout.lower()

    def test_leaves_working_tree_and_worktrees_untouched(self, repo: Repo) -> None:
        change_greeting(repo)
        repo.write("tests/unit/test_weak.py", "def test_weak():\n    assert True\n")
        status_before = repo.git("status", "--porcelain")
        source_before = (repo.root / "src/greeting.py").read_text()

        run(repo)

        assert repo.git("status", "--porcelain") == status_before
        assert (repo.root / "src/greeting.py").read_text() == source_before
        assert len(repo.git("worktree", "list").splitlines()) == 1


class TestCi:
    def test_src_change_without_tests_is_blocked(self, repo: Repo) -> None:
        base = repo.git("rev-parse", "HEAD").strip()
        change_greeting(repo)
        repo.commit("change greeting")

        result = run(repo, "--ci", "--base", base)

        assert result.returncode == 1
        assert "[TDD-002]" in result.stdout

    def test_refactor_trailer_allows_src_change_without_tests(self, repo: Repo) -> None:
        base = repo.git("rev-parse", "HEAD").strip()
        change_greeting(repo)
        repo.commit("tidy greeting\n\nRefactor: no behaviour change")

        result = run(repo, "--ci", "--base", base)

        assert result.returncode == 0, result.stdout

    def test_refactor_trailer_also_skips_changed_tests(self, repo: Repo) -> None:
        # A refactor that moves code changes the tests' imports, and those tests pass on the
        # old code too: the trailer declares it, as the local marker does.
        base = repo.git("rev-parse", "HEAD").strip()
        change_greeting(repo)
        repo.write("tests/unit/test_weak.py", "def test_weak():\n    assert True\n")
        repo.commit("move greeting\n\nRefactor: no behaviour change")

        result = run(repo, "--ci", "--base", base)

        assert result.returncode == 0, result.stdout
        assert "revert check skipped" in result.stdout
        assert "[TDD-001]" not in result.stdout

    def test_committed_weak_test_is_blocked(self, repo: Repo) -> None:
        base = repo.git("rev-parse", "HEAD").strip()
        change_greeting(repo)
        repo.write("tests/unit/test_weak.py", "def test_weak():\n    assert True\n")
        repo.commit("change greeting")

        result = run(repo, "--ci", "--base", base)

        assert result.returncode == 1
        assert "[TDD-001]" in result.stdout
