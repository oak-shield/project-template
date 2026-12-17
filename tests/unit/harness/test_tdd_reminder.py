""".claude/hooks/tdd_reminder.py: a non-blocking nudge before editing src/ with no test change."""

import json
import subprocess
import sys

from tests.unit.harness.conftest import (
    PRICE,
    PRICE_TEST,
    PROJECT_ROOT,
    QUOTE_TEST,
    ROW,
    Repo,
)

HOOK = PROJECT_ROOT / ".claude/hooks/tdd_reminder.py"


def edit(repo: Repo, path: str) -> subprocess.CompletedProcess[str]:
    payload = {
        "cwd": str(repo.root),
        "tool_name": "Edit",
        "tool_input": {"file_path": str(repo.root / path)},
    }
    return subprocess.run(
        [sys.executable, str(HOOK)],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        timeout=30,
    )


def test_reminds_when_editing_src_with_no_test_changed(repo: Repo) -> None:
    result = edit(repo, "src/greeting.py")

    assert result.returncode == 0
    output = json.loads(result.stdout)["hookSpecificOutput"]
    assert output["hookEventName"] == "PreToolUse"
    assert "TDD" in output["additionalContext"]
    assert "permissionDecision" not in output  # a reminder never decides permissions


def test_silent_once_a_test_changed(repo: Repo) -> None:
    repo.write("tests/unit/test_new.py", "def test_new():\n    assert False\n")

    result = edit(repo, "src/greeting.py")

    assert result.returncode == 0
    assert result.stdout.strip() == ""


def test_silent_when_editing_tests(repo: Repo) -> None:
    result = edit(repo, "tests/unit/test_greeting.py")

    assert result.stdout.strip() == ""


def test_silent_with_refactor_marker(repo: Repo) -> None:
    repo.write(".claude/hooks/.no_behaviour_change", "renaming only\n")

    result = edit(repo, "src/greeting.py")

    assert result.stdout.strip() == ""


class TestInsideOut:
    def test_reminds_to_test_the_lower_layer_first(self, layered_repo: Repo) -> None:
        layered_repo.write("src/modules/shop/infra/prices.py", PRICE.format(11))
        layered_repo.write(
            "tests/unit/modules/shop/application/test_quote.py", QUOTE_TEST.format(22)
        )

        result = edit(layered_repo, "src/modules/shop/application/quote.py")

        context = json.loads(result.stdout)["hookSpecificOutput"]["additionalContext"]
        assert "inside-out" in context
        assert "shop/infra" in context

    def test_silent_when_the_lower_layer_has_its_test(self, layered_repo: Repo) -> None:
        layered_repo.write("src/modules/shop/infra/prices.py", PRICE.format(11))
        layered_repo.write("tests/unit/modules/shop/infra/test_prices.py", PRICE_TEST.format(11))

        result = edit(layered_repo, "src/modules/shop/application/quote.py")

        assert result.stdout.strip() == ""

    def test_silent_when_editing_the_lowest_layer(self, layered_repo: Repo) -> None:
        layered_repo.write("tests/unit/modules/shop/infra/test_prices.py", PRICE_TEST.format(11))

        result = edit(layered_repo, "src/modules/shop/infra/prices.py")

        assert result.stdout.strip() == ""

    def test_reminds_when_persistence_changed_without_its_integration_test(
        self, layered_repo: Repo
    ) -> None:
        layered_repo.write("src/modules/shop/infra/database/rows.py", ROW.format(11))
        layered_repo.write(
            "tests/unit/modules/shop/application/test_quote.py", QUOTE_TEST.format(22)
        )

        result = edit(layered_repo, "src/modules/shop/application/quote.py")

        context = json.loads(result.stdout)["hookSpecificOutput"]["additionalContext"]
        assert "shop/infra/database" in context

    def test_editing_persistence_itself_does_not_crash(self, layered_repo: Repo) -> None:
        layered_repo.write("tests/unit/modules/shop/infra/test_prices.py", PRICE_TEST.format(11))

        result = edit(layered_repo, "src/modules/shop/infra/database/rows.py")

        assert result.returncode == 0, result.stderr
