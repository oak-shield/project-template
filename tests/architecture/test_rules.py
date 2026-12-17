"""ARCH-RULE-001: the rule registry (harness/rules.py) and the sensors agree.

- every `arch` rule is asserted by exactly one test in tests/architecture, named after it
  (`test_uc_003_...` for Rule.UC_003);
- each test reports violations only of the rule it asserts;
- rule ids are never plaintext: `Rule.UC_003`, not "UC-003";
- every `script` rule is used by a script in scripts/.
"""

import ast
from pathlib import Path

from harness.rules import Rule
from tests.architecture._harness import PROJECT_ROOT, Violation, assert_no_violations, rel

TESTS = Path(__file__).parent
SCRIPTS = PROJECT_ROOT / "scripts"


def _rule_ref(node: ast.expr) -> str | None:
    """'UC_003' for `Rule.UC_003`, None for anything else."""
    if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
        return node.attr if node.value.id == "Rule" else None
    return None


def _violation(key: str, message: str, location: str, fix: str) -> Violation:
    return Violation(
        rule=Rule.RULE_001,
        key=key,
        message=message,
        location=location,
        fix=fix,
        why="one registry of rules keeps ids, sensors and docs from drifting apart; a typo "
        "in a plaintext id fails silently.",
    )


def _test_functions() -> list[tuple[Path, ast.FunctionDef]]:
    return [
        (path, node)
        for path in sorted(TESTS.glob("test_*.py"))
        for node in ast.parse(path.read_text()).body
        if isinstance(node, ast.FunctionDef) and node.name.startswith("test_")
    ]


def test_rule_001_registry_and_sensors_agree() -> None:
    violations: list[Violation] = []
    asserted: dict[str, list[str]] = {}

    for path, fn in _test_functions():
        where = f"{rel(path)}:{fn.lineno}"
        mine: set[str] = set()
        reported: set[str] = set()
        for call in ast.walk(fn):
            if not isinstance(call, ast.Call):
                continue
            name = getattr(call.func, "id", getattr(call.func, "attr", ""))
            if name == "assert_no_violations" and call.args:
                ref = _rule_ref(call.args[0])
                if ref is None:
                    violations.append(
                        _violation(
                            f"plain-assert:{fn.name}",
                            f"{fn.name} asserts a rule by plaintext id",
                            where,
                            "pass the registry member: assert_no_violations(Rule.<ID>, ...).",
                        )
                    )
                else:
                    mine.add(ref)
            if name == "Violation":
                kw = {k.arg: k.value for k in call.keywords}
                if "rule" in kw:
                    ref = _rule_ref(kw["rule"])
                    if ref is None:
                        violations.append(
                            _violation(
                                f"plain-violation:{fn.name}:{call.lineno}",
                                f"a Violation in {fn.name} names its rule by plaintext id",
                                f"{rel(path)}:{call.lineno}",
                                "use rule=Rule.<ID> (harness/rules.py).",
                            )
                        )
                    else:
                        reported.add(ref)
        for ref in mine:
            asserted.setdefault(ref, []).append(fn.name)
            expected = f"test_{Rule[ref].id.lower().replace('-', '_')}_"
            if not fn.name.startswith(expected):
                violations.append(
                    _violation(
                        f"name:{fn.name}",
                        f"{fn.name} asserts {Rule[ref].label} but is not named after it",
                        where,
                        f"rename it to {expected}<what it checks>.",
                    )
                )
        for ref in reported - mine:
            violations.append(
                _violation(
                    f"mixed:{fn.name}:{ref}",
                    f"{fn.name} reports {Rule[ref].label} but asserts {sorted(mine)}",
                    where,
                    "a test reports violations of the one rule it asserts.",
                )
            )

    for rule in Rule:
        tests = asserted.get(rule.name, [])
        if rule.value.sensor == "arch" and len(tests) != 1:
            violations.append(
                _violation(
                    f"tests:{rule.name}",
                    f"{rule.label} is asserted by {len(tests)} tests ({', '.join(tests) or 'none'})",
                    "harness/rules.py",
                    "exactly one test in tests/architecture asserts each arch rule.",
                )
            )

    script_refs = {
        node.attr
        for path in SCRIPTS.glob("*.py")
        for node in ast.walk(ast.parse(path.read_text()))
        if isinstance(node, ast.Attribute) and _rule_ref(node)
    }
    violations += [
        _violation(
            f"script:{rule.name}",
            f"{rule.label} is a script rule no script uses",
            "harness/rules.py",
            "use Rule.<ID> in the script that checks it, or remove the rule.",
        )
        for rule in Rule
        if rule.value.sensor == "script" and rule.name not in script_refs
    ]
    assert_no_violations(Rule.RULE_001, violations)
