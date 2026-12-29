""".claude/hooks/integration_guard.py + scripts/integration_stamp.py (INT-001): the agent's
`git commit` / `git push` need a green `make test-integration` of the same content."""

import json
import subprocess
import sys

from tests.unit.harness.conftest import PROJECT_ROOT, Repo

HOOK = PROJECT_ROOT / ".claude/hooks/integration_guard.py"
STAMP = PROJECT_ROOT / "scripts/integration_stamp.py"


def bash(repo: Repo, command: str) -> dict[str, str] | None:
    """The hook's decision for a Bash command: None when it lets it run."""
    payload = {"cwd": str(repo.root), "tool_name": "Bash", "tool_input": {"command": command}}
    result = subprocess.run(
        [sys.executable, str(HOOK)],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        timeout=30,
        check=True,
    )
    if not result.stdout.strip():
        return None
    output: dict[str, str] = json.loads(result.stdout)["hookSpecificOutput"]
    return output


def integration_green(repo: Repo) -> None:
    """What `make test-integration` does after its tests pass."""
    subprocess.run(
        [sys.executable, str(STAMP), "write"], cwd=repo.root, check=True, capture_output=True
    )


def change_src(repo: Repo, word: str = "hello") -> None:
    repo.write("src/greeting.py", f'def greet() -> str:\n    return "{word}"\n')


def test_a_commit_of_code_integration_never_ran_on_is_denied(repo: Repo) -> None:
    change_src(repo)

    decision = bash(repo, 'git add -A && git commit -m "feat: hello"')

    assert decision is not None
    assert decision["permissionDecision"] == "deny"
    assert "[INT-001]" in decision["permissionDecisionReason"]
    assert "docker compose up -d" in decision["permissionDecisionReason"]


def test_a_commit_of_the_content_integration_passed_on_runs(repo: Repo) -> None:
    change_src(repo)
    integration_green(repo)

    assert bash(repo, 'git commit -am "feat: hello"') is None


def test_a_code_change_after_the_green_run_is_denied_again(repo: Repo) -> None:
    change_src(repo)
    integration_green(repo)
    change_src(repo, "hey")

    decision = bash(repo, "git commit -am wip")

    assert decision is not None
    assert decision["permissionDecision"] == "deny"


def test_a_commit_without_code_changes_needs_no_integration(repo: Repo) -> None:
    repo.write("docs/notes.md", "only docs\n")

    assert bash(repo, 'git commit -am "docs: notes"') is None


def test_a_push_of_commits_integration_never_ran_on_is_denied(repo: Repo) -> None:
    change_src(repo)
    integration_green(repo)
    repo.commit("feat: hello")
    change_src(repo, "hey")
    repo.commit("feat: hey (committed by hand, no integration)")

    decision = bash(repo, "git push -u origin feature")

    assert decision is not None
    assert "[INT-001]" in decision["permissionDecisionReason"]


def test_a_push_of_the_content_integration_passed_on_runs(repo: Repo) -> None:
    change_src(repo)
    integration_green(repo)
    repo.commit("feat: hello")

    assert bash(repo, "git push") is None


def test_other_commands_and_mentions_of_git_in_text_are_left_alone(repo: Repo) -> None:
    change_src(repo)

    assert bash(repo, "git status && git log --oneline -3") is None
    assert bash(repo, 'gh pr create --title t --body "then git push && git commit"') is None
    assert bash(repo, "uv run pytest -q") is None
