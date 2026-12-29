"""scripts/revert_check.py, TDD-004: each changed file of shared code or an entrypoint is proven
by some changed test that fails with only that file back at the base."""

from tests.unit.harness.conftest import Repo
from tests.unit.harness.test_revert_check import run

GREETING_TEST = (
    "from src.greeting import greet\n\n\ndef test_greet():\n    assert greet() == 'hello'\n"
)


def change_greeting(repo: Repo) -> None:
    repo.write("src/greeting.py", 'def greet() -> str:\n    return "hello"\n')
    repo.write("tests/unit/test_greeting.py", GREETING_TEST)


def add_entrypoint(repo: Repo) -> None:
    repo.write("src/main_api.py", "def create_app() -> dict:\n    return {}\n")
    repo.commit("entrypoint")


def change_entrypoint_untested(repo: Repo) -> None:
    repo.write(
        "src/main_api.py",
        "def create_app() -> dict:\n    configure = True\n    return {'logging': configure}\n",
    )


def test_a_changed_file_no_test_proves_only_warns_locally(repo: Repo) -> None:
    add_entrypoint(repo)
    change_greeting(repo)
    change_entrypoint_untested(repo)

    result = run(repo)

    assert result.returncode == 0, result.stdout + result.stderr
    assert "[TDD-004]" in result.stdout
    assert "src/main_api.py" in result.stdout
    assert "src/greeting.py" not in result.stdout.split("[TDD-004]")[1]


def test_a_changed_file_no_test_proves_is_blocked_in_ci(repo: Repo) -> None:
    add_entrypoint(repo)
    change_greeting(repo)
    change_entrypoint_untested(repo)

    result = run(repo, "--ci", "--base", "HEAD")

    assert result.returncode == 1
    assert "[TDD-004]" in result.stdout
    assert "src/main_api.py" in result.stdout
    assert "Fix:" in result.stdout


def test_every_changed_file_with_a_test_failing_without_it_passes(repo: Repo) -> None:
    add_entrypoint(repo)
    change_greeting(repo)
    change_entrypoint_untested(repo)
    repo.write(
        "tests/unit/test_main_api.py",
        "from src.main_api import create_app\n\n\n"
        "def test_logging():\n    assert create_app() == {'logging': True}\n",
    )

    result = run(repo, "--ci", "--base", "HEAD")

    assert result.returncode == 0, result.stdout + result.stderr
    assert "[TDD-004]" not in result.stdout


def test_new_files_wiring_and_pure_deletions_need_no_proof_of_their_own(repo: Repo) -> None:
    repo.write("src/appcontainer.py", "WIRED = 1\n")
    repo.write(
        "src/helpers.py", "def a() -> int:\n    return 1\n\n\ndef b() -> int:\n    return 2\n"
    )
    repo.commit("wiring and helpers")
    change_greeting(repo)
    repo.write("src/appcontainer.py", "WIRED = 2\n")  # wiring
    repo.write("src/helpers.py", "def a() -> int:\n    return 1\n")  # only removes code
    repo.write("src/farewell.py", "def bye() -> str:\n    return 'bye'\n")  # new file

    result = run(repo, "--ci", "--base", "HEAD")

    assert result.returncode == 0, result.stdout + result.stderr
    assert "[TDD-004]" not in result.stdout
