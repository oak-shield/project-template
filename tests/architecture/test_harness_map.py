"""ARCH-DOC-001: every harness control is on the map (docs/harness.md).

An undocumented guide or sensor is invisible to whoever steers the harness, so the map
must name every skill, hook, import contract, ARCH rule family and sensor make target.
"""

import re
import tomllib
from pathlib import Path

from harness.rules import Rule
from tests.architecture._harness import PROJECT_ROOT, Violation, assert_no_violations

MAP = PROJECT_ROOT / "docs/harness.md"
REVIEW_RULES = PROJECT_ROOT / "docs/review-rules.md"
INF_RULE = re.compile(r"^### (INF-[A-Z]+-\d{3})\b", re.MULTILINE)
SENSOR_SECTION = re.compile(r"^# ---- SENSORS\b")
ANY_SECTION = re.compile(r"^# ---- ")
TARGET = re.compile(r"^([a-z][a-z0-9-]*):")


def _skills() -> list[str]:
    return sorted(p.parent.name for p in (PROJECT_ROOT / ".claude/skills").glob("*/SKILL.md"))


def _hooks() -> list[str]:
    return sorted(p.name for p in (PROJECT_ROOT / ".claude/hooks").glob("*.py"))


def _contracts() -> list[str]:
    config = tomllib.loads((PROJECT_ROOT / "pyproject.toml").read_text())
    return sorted(c["id"] for c in config["tool"]["importlinter"]["contracts"])


def _rule_families() -> list[str]:
    """Families from test names: test_repo_001_... -> REPO."""
    names = re.findall(
        r"^def test_([a-z]+)_\d{3}_",
        "\n".join(p.read_text() for p in Path(__file__).parent.glob("test_*.py")),
        re.MULTILINE,
    )
    return sorted({name.upper() for name in names})


def _sensor_targets() -> list[str]:
    """Make targets declared under a `# ---- SENSORS ...` section of the Makefile."""
    targets: list[str] = []
    in_sensors = False
    for line in (PROJECT_ROOT / "Makefile").read_text().splitlines():
        if ANY_SECTION.match(line):
            in_sensors = bool(SENSOR_SECTION.match(line))
        elif in_sensors and (match := TARGET.match(line)):
            targets.append(match.group(1))
    return targets


def _inferential_rules() -> list[str]:
    """IDs of the rules the inferential code reviewer checks (docs/review-rules.md)."""
    return INF_RULE.findall(REVIEW_RULES.read_text()) if REVIEW_RULES.is_file() else []


def _missing(kind: str, name: str, where: str, fix: str) -> Violation:
    return Violation(
        rule=Rule.DOC_001,
        key=f"{kind}:{name}",
        message=f"{kind} '{name}' is not in the harness map",
        location=where,
        fix=f"add it to docs/harness.md: {fix}",
        why="an undocumented control is invisible to whoever steers the harness.",
    )


def test_doc_001_every_control_is_on_the_harness_map() -> None:
    text = MAP.read_text()
    violations = [
        _missing("skill", s, f".claude/skills/{s}/", "a row in Guides and in the pairs table.")
        for s in _skills()
        if f".claude/skills/{s}/" not in text
    ]
    violations += [
        _missing("hook", h, f".claude/hooks/{h}", "mention it in the Sensors timing list.")
        for h in _hooks()
        if h not in text
    ]
    violations += [
        _missing(
            "import contract",
            c,
            "pyproject.toml [tool.importlinter]",
            "name it in Sensors and in the pairs table.",
        )
        for c in _contracts()
        if f"`{c}`" not in text
    ]
    violations += [
        _missing(
            "ARCH rule family",
            f,
            "tests/architecture/",
            f"list ARCH-{f}-NNN in the pairs table (with its guide).",
        )
        for f in _rule_families()
        if f"ARCH-{f}-" not in text
    ]
    violations += [
        _missing(
            "sensor make target",
            t,
            "Makefile (SENSORS section)",
            f"a row in Sensors with `make {t}`.",
        )
        for t in _sensor_targets()
        if f"make {t}" not in text and f"make -k {t}" not in text
    ]
    violations += [
        _missing(
            "inferential rule",
            r,
            "docs/review-rules.md",
            f"name {r} in the pairs table (with its guide).",
        )
        for r in _inferential_rules()
        if r not in text
    ]
    if not _inferential_rules():
        violations.append(
            _missing(
                "inferential rule catalog",
                "docs/review-rules.md",
                "docs/review-rules.md",
                "create the catalog with at least one `### INF-<AREA>-NNN` rule.",
            )
        )
    assert_no_violations(Rule.DOC_001, violations)
