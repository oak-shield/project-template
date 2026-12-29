#!/usr/bin/env python3
"""Harness · **sensor** (feedback, computational) · TDD-001..004: the revert check.

TDD's red step, checked after the fact: the tests you changed must FAIL without your change
in src/. A test that also passes on the old code doesn't prove the new behaviour.

TDD-004: shared code and entrypoints (src/infra, src/types, src/config, src/main_*.py,
src/cli_utils.py), one file at a time: with only that file back at the base, some changed test
must fail. New files, pure deletions and wiring are exempt. Locally it warns; with --ci it blocks.

TDD-003 (inside-out): the same, one layer at a time. For each module layer you changed
(infra, application, presentation), only that layer goes back to the base, and its own tests
(tests/<kind>/modules/<m>/<layer>/, e2e for presentation) must fail. Persistence
(infra/database: models, repositories) is a layer of its own, proven only by integration tests
(tests/integration/modules/<m>/infra/database/). Locally it warns; with --ci it blocks.

How: build a temporary git worktree at the base (old src/), copy every other change into it
(tests, fakes, fixtures, config), run only the changed tests there and expect a failure.
Your working directory is never touched.

    scripts/revert_check.py                       # local: uncommitted changes vs HEAD, unit tests
    scripts/revert_check.py --ci --base origin/main --scope all   # CI: the branch vs main

Exit: 0 ok (notes on stdout), 1 violation ([TDD-*] with Fix/Why), 2 the check itself broke.
Escape hatches for a pure refactor (no behaviour change):
  local: .claude/hooks/.no_behaviour_change with the reason (git-ignored, removed by the Stop
         hook once the tree is clean);
  CI:    a commit trailer `Refactor: no behaviour change` (skips the whole check, TDD-001..004).
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from harness.rules import Rule

MARKER = ".claude/hooks/.no_behaviour_change"
TRAILER = "Refactor: no behaviour change"
SCOPES = {
    "unit": ("tests/unit/",),
    "all": ("tests/unit/", "tests/integration/", "tests/e2e/"),
}
# Files the worktree needs but git doesn't track.
UNTRACKED_EXTRAS = (".env.test",)
TAIL_LINES = 30
LAYERS = ("infra", "application", "presentation")
PERSISTENCE = "infra/database"  # a sub-layer of infra, proven only by integration tests
# Composition only: no behaviour of their own to prove (TDD-004).
WIRING = ("__init__.py", "appcontainer.py", "container.py", "public.py")


def git(root: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=root, check=True, capture_output=True, text=True
    ).stdout


def changed_paths(root: Path, base: str) -> tuple[set[str], set[str]]:
    """(modified or added, deleted) paths relative to the repo, working tree vs `base`."""
    present: set[str] = set()
    deleted: set[str] = set()
    for line in git(root, "diff", "--name-status", "--no-renames", base).splitlines():
        status, path = line.split("\t", 1)
        (deleted if status.startswith("D") else present).add(path)
    present.update(git(root, "ls-files", "--others", "--exclude-standard").splitlines())
    return present, deleted


def is_test_file(path: str, scope: tuple[str, ...]) -> bool:
    name = Path(path).name
    return path.startswith(scope) and name.startswith("test_") and name.endswith(".py")


def src_layer(path: str) -> str | None:
    """'example/application' for src/modules/example/application/x.py, 'example/infra/database' for models and
    repositories; None for wiring and shared code."""
    parts = Path(path).parts
    if len(parts) >= 5 and parts[:2] == ("src", "modules") and parts[3] in LAYERS:
        if parts[-1] == "__init__.py":
            return None
        if len(parts) >= 6 and "/".join(parts[3:5]) == PERSISTENCE:
            return f"{parts[2]}/{PERSISTENCE}"
        return f"{parts[2]}/{parts[3]}"
    return None


def test_layer(path: str) -> str | None:
    """The layer a test proves: tests mirror src (tests/<kind>/modules/<m>/<layer>/...)."""
    parts = Path(path).parts
    if len(parts) >= 5 and parts[0] == "tests" and parts[2] == "modules":
        if parts[1] == "e2e":
            return f"{parts[3]}/presentation"
        if parts[1] == "integration" and "/".join(parts[4:6]) == PERSISTENCE and len(parts) >= 7:
            return f"{parts[3]}/{PERSISTENCE}"
        if len(parts) >= 6 and parts[4] in LAYERS:
            return f"{parts[3]}/{parts[4]}"
    return None


def violation(rule: Rule, message: str, where: str, fix: str, why: str) -> str:
    return f"[{rule.label}] {message}\n  at {where}\n  Fix: {fix}\n  Why: {why}"


def run_in_worktree(
    root: Path,
    base: str,
    present: set[str],
    deleted: set[str],
    tests: list[str],
    keep_old: Callable[[str], bool],
) -> subprocess.CompletedProcess[str]:
    """Run `tests` at `base` with every change applied, except the paths `keep_old` selects."""
    tmp = Path(tempfile.mkdtemp(prefix="revert-check-"))
    tree = tmp / "tree"
    git(root, "worktree", "add", "--detach", "--quiet", str(tree), base)
    try:
        for path in sorted(present):
            if keep_old(path):
                continue  # the point: this code stays as it was at the base
            source = root / path
            if source.is_file():
                (tree / path).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, tree / path)
        for path in deleted:
            if not keep_old(path):
                (tree / path).unlink(missing_ok=True)
        for extra in UNTRACKED_EXTRAS:
            if (root / extra).is_file():
                shutil.copy2(root / extra, tree / extra)

        env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
        return subprocess.run(
            [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *tests],
            cwd=tree,
            env=env,
            capture_output=True,
            text=True,
            timeout=900,
        )
    finally:
        subprocess.run(
            ["git", "worktree", "remove", "--force", str(tree)],
            cwd=root,
            capture_output=True,
            check=False,
        )
        shutil.rmtree(tmp, ignore_errors=True)
        git(root, "worktree", "prune")


def _declares_refactor(root: Path, base: str) -> bool:
    """A commit of the branch carries the refactor trailer (the CI escape hatch)."""
    messages = git(root, "log", "--format=%B", f"{base}..HEAD")
    return any(line.strip() == TRAILER for line in messages.splitlines())


def check(root: Path, base: str, scope: tuple[str, ...], ci: bool) -> tuple[int, list[str]]:
    marker = root / MARKER
    if not ci and marker.is_file():
        reason = marker.read_text().strip() or "(no reason given)"
        return 0, [f"revert check skipped, declared no behaviour change: {reason}"]
    # Same as the local marker: a declared refactor skips the whole check. Moving code changes
    # the tests' imports, and those tests pass on the old code too (TDD-001 would block).
    if ci and _declares_refactor(root, base):
        return 0, [f"revert check skipped: a commit declares '{TRAILER}'."]

    present, deleted = changed_paths(root, base)
    src_changes = sorted(p for p in present | deleted if p.startswith("src/"))
    if not src_changes:
        return 0, []

    tests = sorted(p for p in present if is_test_file(p, scope))
    if not tests:
        if not ci:
            return 0, [
                f"revert check: src/ changed but no test in {', '.join(scope)} changed. "
                "If this changes behaviour, start with a test that fails (skill `tdd`)."
            ]
        return 1, [
            violation(
                Rule.TDD_002,
                "src/ changed but no test changed",
                ", ".join(src_changes[:5]),
                "add a test that fails without the change (skill `tdd`). If it is a pure "
                f"refactor, add the trailer '{TRAILER}' to a commit message.",
                "a behaviour change without a test can silently regress.",
            )
        ]

    code, messages = whole_src_check(root, base, present, deleted, tests)
    if code == 2:
        return code, messages
    problems = layer_check(root, base, present, deleted, tests)
    problems += shared_file_check(root, base, present, deleted, tests)
    if problems and ci:
        return 1, messages + problems
    if problems:
        messages += [f"warning (blocks in CI):\n{p}" for p in problems]
    return code, messages


def whole_src_check(
    root: Path, base: str, present: set[str], deleted: set[str], tests: list[str]
) -> tuple[int, list[str]]:
    """TDD-001: the changed tests fail with all of src/ back at the base."""
    result = run_in_worktree(
        root, base, present, deleted, tests, keep_old=lambda p: p.startswith("src/")
    )
    # pytest: 0 all passed, 1 some failed, 2 collection error (e.g. ImportError), 5 no tests.
    if result.returncode in (1, 2):
        return 0, []
    if result.returncode == 5:
        return 0, ["revert check: the changed test files collected no tests."]
    if result.returncode == 0:
        return 1, [
            violation(
                Rule.TDD_001,
                "the changed tests pass even without your change in src/, so they don't test it",
                ", ".join(tests),
                "assert on the new behaviour (the value, the stored row, the exit code), "
                "not just that it ran: the test must fail on the old code.",
                "a test that passes either way gives false confidence and lets the change regress.",
            )
        ]
    return 2, [pytest_error(result)]


def pytest_error(result: subprocess.CompletedProcess[str]) -> str:
    out = "\n".join((result.stdout + result.stderr).strip().splitlines()[-TAIL_LINES:])
    return f"revert check could not run pytest (exit {result.returncode}):\n{out}"


def layer_check(
    root: Path, base: str, present: set[str], deleted: set[str], tests: list[str]
) -> list[str]:
    """TDD-003 (inside-out): every changed layer is proven by its own changed tests."""
    changed: dict[str, list[str]] = {}
    for path in sorted(present | deleted):
        if layer := src_layer(path):
            changed.setdefault(layer, []).append(path)

    problems: list[str] = []
    for layer, files in changed.items():
        module, name = layer.split("/", 1)
        own = [t for t in tests if test_layer(t) == layer]
        if not own:
            where = {
                "presentation": f"tests/e2e/modules/{module}/",
                PERSISTENCE: f"tests/integration/modules/{module}/{PERSISTENCE}/ (real Postgres, "
                "assert the stored row)",
            }.get(name, f"tests/unit/modules/{module}/{name}/")
            problems.append(
                violation(
                    Rule.TDD_003,
                    f"layer {layer} changed but none of its own tests changed",
                    ", ".join(files[:5]),
                    f"inside-out: add a test under {where} that fails without this layer's "
                    "change (skill `tdd`).",
                    "a layer proven only through the layers above it breaks without a test "
                    "pointing at it.",
                )
            )
            continue
        result = run_in_worktree(
            root, base, present, deleted, own, keep_old=lambda p, lay=layer: src_layer(p) == lay
        )
        if result.returncode == 0:
            problems.append(
                violation(
                    Rule.TDD_003,
                    f"the tests of {layer} pass without the change in {layer}",
                    ", ".join(own),
                    f"assert on what changed in {layer} itself; the layers above have their "
                    "own tests.",
                    "inside-out: each layer is proven on its own before the next one is built.",
                )
            )
        elif result.returncode not in (1, 2, 5):
            problems.append(pytest_error(result))
    return problems


def shared_files(root: Path, base: str) -> list[str]:
    """Shared code and entrypoints changed with added lines (TDD-004): files of src/ outside the
    module layers that existed at the base, minus wiring."""
    files: list[str] = []
    for line in git(root, "diff", "--numstat", "--no-renames", base, "--", "src/").splitlines():
        added, _, path = line.split("\t", 2)
        if (
            added in ("0", "-")
            or not path.endswith(".py")
            or Path(path).name in WIRING
            or src_layer(path) is not None
            or (len(Path(path).parts) > 2 and Path(path).parts[1] == "modules")
        ):
            continue
        if git(root, "ls-tree", "--name-only", base, "--", path).strip():
            files.append(path)
    return sorted(files)


def shared_file_check(
    root: Path, base: str, present: set[str], deleted: set[str], tests: list[str]
) -> list[str]:
    """TDD-004: each changed shared file is proven by a test that fails without it alone."""
    problems: list[str] = []
    for path in shared_files(root, base):
        result = run_in_worktree(
            root, base, present, deleted, tests, keep_old=lambda p, file=path: p == file
        )
        if result.returncode == 0:
            problems.append(
                violation(
                    Rule.TDD_004,
                    f"no changed test fails with only {path} back at the base",
                    path,
                    f"add a test that exercises what changed in {path} (an entrypoint: drive it "
                    "the way a user does, e.g. the CLI process in tests/e2e/); if the change has "
                    f"no behaviour, declare a refactor ('{TRAILER}').",
                    "TDD-001 reverts all of src/ at once: one proven file lets an untested "
                    "change in another pass with it.",
                )
            )
        elif result.returncode not in (1, 2, 5):
            problems.append(pytest_error(result))
    return problems


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[1])
    parser.add_argument("--base", default="HEAD", help="git ref with the old code")
    parser.add_argument("--scope", choices=sorted(SCOPES), default="unit")
    parser.add_argument("--ci", action="store_true", help="also block src/ changes w/o tests")
    args = parser.parse_args()

    root = Path(git(Path.cwd(), "rev-parse", "--show-toplevel").strip())
    try:
        code, messages = check(root, args.base, SCOPES[args.scope], args.ci)
    except subprocess.CalledProcessError as exc:
        code, messages = 2, [f"revert check failed: {exc}\n{exc.stderr}"]
    if messages:
        print("\n\n".join(messages))
    return code


if __name__ == "__main__":
    sys.exit(main())
