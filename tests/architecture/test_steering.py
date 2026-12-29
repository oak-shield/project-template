"""ARCH-STEER-*: the steering ledger stays a small, well-formed queue (docs/steering.md).

STEER-001: at most MAX_OPEN open incidents, each row well formed. Its age is not checked here
           (a date-dependent test would break unrelated PRs): `make steering` reports it weekly.
"""

import importlib.util
import sys
from types import ModuleType

from harness.rules import Rule
from tests.architecture._harness import PROJECT_ROOT, Violation, assert_no_violations


def _steering() -> ModuleType:
    path = PROJECT_ROOT / "scripts/steering.py"
    spec = importlib.util.spec_from_file_location("steering_script", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_steer_001_the_ledger_is_a_small_well_formed_queue() -> None:
    steering = _steering()
    _, problems = steering.parse(steering.LEDGER.read_text())
    violations = [
        Violation(
            rule=Rule.STEER_001,
            key=problem,
            message=problem,
            location="docs/steering.md",
            fix="fix the row (columns in docs/steering.md), or, over the cap, resolve open "
            "incidents into a guide or sensor, or dismiss them, deleting their rows.",
            why="the ledger is a queue to triage, not a history (git log keeps that).",
        )
        for problem in problems
    ]
    assert_no_violations(Rule.STEER_001, violations)
