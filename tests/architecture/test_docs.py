"""ARCH-DOC-002/003: use case sequence diagrams exist; generated docs are up to date.

DOC-002: every use case has docs/use-cases/<m>/<file>.md with a mermaid sequenceDiagram
         (hand-written: it carries intent), and no diagram is left for a use case that is gone.
DOC-003: the generated docs (docs/modules/<m>/er.md, the README index) match `make docs`.
DOC-005: what the guides describe grows with the code: every conftest is in skill how-to-test's
         table, every src/infra package is named in docs/architecture.md.
"""

import importlib.util
from pathlib import Path
from types import ModuleType

from harness.rules import Rule
from tests.architecture._harness import PROJECT_ROOT, Violation, assert_no_violations, rel


def _docs() -> ModuleType:
    spec = importlib.util.spec_from_file_location("docs_script", PROJECT_ROOT / "scripts/docs.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_doc_002_every_use_case_has_a_sequence_diagram() -> None:
    docs = _docs()
    violations: list[Violation] = []
    for module in docs.modules(PROJECT_ROOT):
        expected = set()
        for stem, name in docs.use_cases(PROJECT_ROOT, module):
            path = docs.sequence_path(PROJECT_ROOT, module, stem)
            expected.add(path)
            text = path.read_text() if path.is_file() else ""
            if "```mermaid" not in text or "sequenceDiagram" not in text:
                violations.append(
                    Violation(
                        rule=Rule.DOC_002,
                        key=f"missing:{module}.{name}",
                        message=f"use case {module}.{name} has no sequence diagram",
                        location=rel(path),
                        fix=f"write {rel(path)} with a ```mermaid sequenceDiagram (template: "
                        "skill `new-use-case`), then `make docs` to index it in the README.",
                        why="the diagram is how a reader sees the flow and its failure paths "
                        "without reading the code.",
                    )
                )
        folder = PROJECT_ROOT / "docs/use-cases" / module
        for orphan in sorted(set(folder.rglob("*.md")) - expected if folder.is_dir() else []):
            violations.append(
                Violation(
                    rule=Rule.DOC_002,
                    key=f"orphan:{rel(orphan)}",
                    message="sequence diagram of a use case that no longer exists",
                    location=rel(orphan),
                    fix="delete it, or rename it to match the use case file, then `make docs`.",
                    why="a diagram of removed code misleads whoever reads it.",
                )
            )
    assert_no_violations(Rule.DOC_002, violations)


def test_doc_003_generated_docs_are_up_to_date() -> None:
    docs = _docs()
    stale = [
        (docs.er_path(PROJECT_ROOT, module), docs.er_document(module))
        for module in docs.modules(PROJECT_ROOT)
    ]
    stale.append((PROJECT_ROOT / "README.md", docs.readme(PROJECT_ROOT)))
    stale.append((PROJECT_ROOT / "docs/architecture.md", docs.architecture(PROJECT_ROOT)))
    violations = [
        Violation(
            rule=Rule.DOC_003,
            key=rel(path),
            message="generated documentation is out of date",
            location=rel(path),
            fix="run `make docs` and commit the result (never edit generated files by hand).",
            why="the ER diagrams and the README index are derived from the code, so a stale "
            "copy is a lie that nobody notices.",
        )
        for path, content in stale
        if not path.is_file() or path.read_text() != content
    ]
    assert_no_violations(Rule.DOC_003, violations)


HOW_TO_TEST = ".claude/skills/how-to-test/SKILL.md"
ARCHITECTURE = "docs/architecture.md"


def undocumented_conftests(root: Path) -> list[str]:
    """Conftests under tests/ that the how-to-test conftest table doesn't name."""
    skill = root / HOW_TO_TEST
    text = skill.read_text() if skill.is_file() else ""
    paths = sorted(p.relative_to(root).as_posix() for p in (root / "tests").rglob("conftest.py"))
    return [path for path in paths if f"`{path}`" not in text]


def undocumented_infra_packages(root: Path) -> list[str]:
    """Packages of src/infra/ (folders with an __init__.py) docs/architecture.md doesn't name."""
    doc = root / ARCHITECTURE
    text = doc.read_text() if doc.is_file() else ""
    infra = root / "src/infra"
    packages = (
        sorted(
            p.relative_to(root).as_posix() for p in infra.iterdir() if (p / "__init__.py").is_file()
        )
        if infra.is_dir()
        else []
    )
    return [package for package in packages if package not in text]


def test_doc_005_guides_name_every_conftest_and_shared_infra_package() -> None:
    violations = [
        Violation(
            rule=Rule.DOC_005,
            key=f"conftest:{path}",
            message=f"{path} is not in the conftest table of skill how-to-test",
            location=HOW_TO_TEST,
            fix=f"add a row for `{path}` to the table under 'Where fixtures live', with the "
            "fixtures and helpers it offers.",
            why="the table is where a fixture is looked for before writing one (ARCH-TEST-002); "
            "a conftest missing from it gets its fixtures rebuilt.",
        )
        for path in undocumented_conftests(PROJECT_ROOT)
    ] + [
        Violation(
            rule=Rule.DOC_005,
            key=f"infra:{package}",
            message=f"{package} is not named in docs/architecture.md",
            location=ARCHITECTURE,
            fix=f"describe {package} in docs/architecture.md (what it offers, how modules use "
            "it), in the same PR that adds it.",
            why="shared infra is used by every module; a capability the guide doesn't name is "
            "rebuilt or misused.",
        )
        for package in undocumented_infra_packages(PROJECT_ROOT)
    ]
    assert_no_violations(Rule.DOC_005, violations)
