#!/usr/bin/env python3
"""Harness · **sensor** (feedback, computational) · MUT-001: mutation testing of the diff.

Mutates only the lines a change adds or modifies inside the mutated paths
(`[tool.mutmut] paths_to_mutate`), runs the unit tests against each mutant and reports every
mutant that survives: a changed line the tests run without asserting what it does.

How: copy the working tree (tracked and untracked, not ignored) to a temporary directory, write
the diff against `--base` as a patch, and run `mutmut run --use-patch-file` there. Your working
directory and its `.mutmut-cache` are never touched, so it is safe while you keep editing.

    scripts/mutation_diff.py                       # local: uncommitted changes vs HEAD
    scripts/mutation_diff.py --base origin/main    # CI: the branch vs its base

Exit: 0 ok or survivors reported (informative), 1 survivors with --strict, 2 the check broke.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
import tomllib
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from harness.rules import Rule

PATCH = "mutation-diff.patch"
TAIL_LINES = 30


@dataclass(frozen=True)
class Mutant:
    location: str  # "src/x.py:12"
    status: str  # "survived" | "timeout"
    diff: str


def git(root: Path, *args: str, check: bool = True) -> str:
    return subprocess.run(
        ["git", *args], cwd=root, check=check, capture_output=True, text=True
    ).stdout


def mutated_paths(root: Path) -> list[str]:
    config = tomllib.loads((root / "pyproject.toml").read_text())
    raw = config["tool"]["mutmut"]["paths_to_mutate"]
    return [p.strip() for p in raw.replace("\n", ",").split(",") if p.strip()]


def is_source(path: str) -> bool:
    name = Path(path).name
    return name.endswith(".py") and not name.startswith("test_")


def diff_patch(root: Path, base: str, paths: list[str]) -> tuple[list[str], str]:
    """(changed source files, a -U0 patch of them vs `base`), the working tree included."""
    tracked = git(
        root, "diff", "--name-only", "--no-renames", "--diff-filter=AM", base, "--", *paths
    ).splitlines()
    untracked = git(root, "ls-files", "--others", "--exclude-standard", "--", *paths).splitlines()
    files = sorted(p for p in {*tracked, *untracked} if is_source(p))
    patch = ""
    if tracked_files := [p for p in files if p in tracked]:
        patch += git(root, "diff", "-U0", "--no-prefix", "--no-renames", base, "--", *tracked_files)
    for path in (p for p in files if p not in tracked):
        # exit 1 means "they differ": always, against /dev/null
        patch += git(
            root, "diff", "--no-index", "-U0", "--no-prefix", "/dev/null", path, check=False
        )
    return files, patch


def added_lines(patch: str) -> int:
    return sum(
        1 for line in patch.splitlines() if line.startswith("+") and not line.startswith("+++")
    )


def copy_tree(root: Path, target: Path) -> None:
    """Tracked and untracked files that are not ignored, as they are in the working tree."""
    listed = git(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard")
    for path in filter(None, listed.split("\0")):
        source = root / path
        if source.is_file():
            (target / path).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target / path)


def read_mutants(tree: Path) -> tuple[int, list[Mutant]]:
    """(mutants tested, the ones the tests did not kill), from mutmut's junitxml report."""
    report = subprocess.run(
        [sys.executable, "-m", "mutmut", "junitxml"],
        cwd=tree,
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    cases = ET.fromstring(report).iter("testcase")
    total = 0
    bad: list[Mutant] = []
    for case in cases:
        total += 1
        for tag, status in (("failure", "survived"), ("error", "timeout")):
            if (found := case.find(tag)) is not None:
                location = f"{case.get('file')}:{case.get('line')}"
                bad.append(Mutant(location, status, (found.text or "").strip()))
    return total, bad


def violation(mutant: Mutant) -> str:
    diff = "\n".join(f"    {line}" for line in mutant.diff.splitlines())
    return (
        f"[{Rule.MUT_001.label}] mutant {mutant.status} at {mutant.location}\n{diff}\n"
        "  Fix: add an assertion that fails with this mutant (the boundary, the other branch, "
        "the exact value); if it is equivalent (no test could tell them apart), mark the line "
        "`# pragma: no mutate`.\n"
        f"  Why: {Rule.MUT_001.value.why}."
    )


def check(root: Path, base: str, strict: bool) -> tuple[int, list[str]]:
    files, patch = diff_patch(root, base, mutated_paths(root))
    changed = added_lines(patch)
    if not changed:
        return 0, [
            f"{Rule.MUT_001.label}: no changed line in the mutated paths, nothing to mutate."
        ]

    tree = Path(tempfile.mkdtemp(prefix="mutation-diff-"))
    try:
        copy_tree(root, tree)
        (tree / PATCH).write_text(patch)
        run = subprocess.run(
            [
                sys.executable, "-m", "mutmut", "run", "--no-progress",
                "--paths-to-mutate", ",".join(files),
                "--use-patch-file", PATCH,
            ],
            cwd=tree,
            capture_output=True,
            text=True,
        )  # fmt: skip
        if run.returncode & 1:  # bit 1: fatal (e.g. the tests fail without any mutant)
            tail = "\n".join((run.stdout + run.stderr).splitlines()[-TAIL_LINES:])
            return 2, [f"mutation diff failed: mutmut exited {run.returncode}\n{tail}"]
        total, bad = read_mutants(tree)
    finally:
        shutil.rmtree(tree, ignore_errors=True)

    survived = sum(m.status == "survived" for m in bad)
    timeouts = len(bad) - survived
    summary = (
        f"{Rule.MUT_001.label}: {total} mutants of {changed} changed lines in {len(files)} files: "
        f"{total - len(bad)} killed, {survived} survived, {timeouts} timed out."
    )
    return (1 if strict and bad else 0), [*map(violation, bad), summary]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[1])
    parser.add_argument("--base", default="HEAD", help="git ref the change is diffed against")
    parser.add_argument("--strict", action="store_true", help="exit 1 when a mutant survives")
    args = parser.parse_args()

    root = Path(git(Path.cwd(), "rev-parse", "--show-toplevel").strip())
    try:
        code, messages = check(root, args.base, args.strict)
    except (subprocess.CalledProcessError, ET.ParseError, KeyError) as exc:
        stderr = getattr(exc, "stderr", "") or ""
        code, messages = 2, [f"mutation diff failed: {exc!r}\n{stderr}"]
    print("\n\n".join(messages))
    return code


if __name__ == "__main__":
    sys.exit(main())
