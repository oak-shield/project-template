"""scripts/docs.py: generated ER diagrams + README index, and the DOC-004 freshness check."""

import importlib.util
import subprocess
import sys
from types import ModuleType

from sqlalchemy import Column, Enum, ForeignKey, Integer, MetaData, String, Table, Uuid

from tests.unit.harness.conftest import PROJECT_ROOT, Repo

SCRIPT = PROJECT_ROOT / "scripts/docs.py"


def load_docs() -> ModuleType:
    spec = importlib.util.spec_from_file_location("docs_script", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class TestErDiagram:
    def test_renders_columns_keys_enums_and_relationships(self) -> None:
        metadata = MetaData()
        shop_order = Table(
            "shop_order",
            metadata,
            Column("id", Uuid, primary_key=True),
            Column("status", Enum("OPEN", "PAID", name="orderstatus"), nullable=False),
            Column("note", String, nullable=True),
        )
        Table(
            "shop_line",
            metadata,
            Column("id", Integer, primary_key=True),
            Column("order_id", Uuid, ForeignKey(shop_order.c.id), nullable=False),
        )

        er = load_docs().render_er(sorted(metadata.tables.values(), key=lambda t: t.name))

        assert er.startswith("```mermaid\nerDiagram\n")
        assert '    shop_order {\n        uuid id PK\n        enum status "OPEN | PAID"\n' in er
        assert '        string note "nullable"\n' in er
        assert "        uuid order_id FK\n" in er
        assert '    shop_order ||--o{ shop_line : "order_id"\n' in er
        assert er.endswith("```\n")


def git_repo_with_use_case(repo: Repo) -> None:
    repo.write("src/__init__.py", "")
    repo.write(
        "src/modules/shop/application/quote.py",
        "class Quote:\n    async def perform(self) -> int:\n        return 1\n",
    )
    repo.write("src/modules/shop/application/helpers.py", "def helper() -> int:\n    return 1\n")
    repo.write("docs/use-cases/shop/quote.md", "```mermaid\nsequenceDiagram\n```\n")
    repo.commit("use case with its diagram")


def run_diff(repo: Repo, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), "diff", *args],
        cwd=repo.root,
        capture_output=True,
        text=True,
        timeout=60,
    )


class TestDiffCheck:
    def test_use_case_changed_without_its_diagram_warns_locally(self, repo: Repo) -> None:
        git_repo_with_use_case(repo)
        repo.write(
            "src/modules/shop/application/quote.py",
            "class Quote:\n    async def perform(self) -> int:\n        return 2\n",
        )

        result = run_diff(repo)

        assert result.returncode == 0, result.stderr
        assert "[DOC-004]" in result.stdout
        assert "docs/use-cases/shop/quote.md" in result.stdout

    def test_use_case_changed_without_its_diagram_is_blocked_in_ci(self, repo: Repo) -> None:
        git_repo_with_use_case(repo)
        base = repo.git("rev-parse", "HEAD").strip()
        repo.write(
            "src/modules/shop/application/quote.py",
            "class Quote:\n    async def perform(self) -> int:\n        return 2\n",
        )
        repo.commit("change quote")

        result = run_diff(repo, "--ci", "--base", base)

        assert result.returncode == 1
        assert "[DOC-004]" in result.stdout

    def test_use_case_changed_with_its_diagram_passes(self, repo: Repo) -> None:
        git_repo_with_use_case(repo)
        repo.write(
            "src/modules/shop/application/quote.py",
            "class Quote:\n    async def perform(self) -> int:\n        return 2\n",
        )
        repo.write("docs/use-cases/shop/quote.md", "```mermaid\nsequenceDiagram\nA->>B: 2\n```\n")

        result = run_diff(repo, "--ci", "--base", "HEAD")

        assert result.returncode == 0, result.stdout
        assert "DOC-004" not in result.stdout

    def test_refactor_trailer_skips_it_in_ci(self, repo: Repo) -> None:
        git_repo_with_use_case(repo)
        base = repo.git("rev-parse", "HEAD").strip()
        repo.write(
            "src/modules/shop/application/quote.py",
            "class Quote:\n    async def perform(self) -> int:\n        return 1  # tidy\n",
        )
        repo.commit("tidy\n\nRefactor: no behaviour change")

        result = run_diff(repo, "--ci", "--base", base)

        assert result.returncode == 0, result.stdout

    def test_application_files_without_a_use_case_need_no_diagram(self, repo: Repo) -> None:
        git_repo_with_use_case(repo)
        repo.write(
            "src/modules/shop/application/helpers.py", "def helper() -> int:\n    return 2\n"
        )

        result = run_diff(repo, "--ci", "--base", "HEAD")

        assert result.returncode == 0, result.stdout

    def test_strict_blocks_locally_too(self, repo: Repo) -> None:
        git_repo_with_use_case(repo)
        repo.write(
            "src/modules/shop/application/quote.py",
            "class Quote:\n    async def perform(self) -> int:\n        return 2\n",
        )

        result = run_diff(repo, "--strict")

        assert result.returncode == 1
        assert "[DOC-004]" in result.stdout
        assert "warning" not in result.stdout

    def test_strict_respects_the_local_refactor_declaration(self, repo: Repo) -> None:
        git_repo_with_use_case(repo)
        repo.write(
            "src/modules/shop/application/quote.py",
            "class Quote:\n    async def perform(self) -> int:\n        return 1  # tidy\n",
        )
        repo.write(".claude/hooks/.no_behaviour_change", "renaming only\n")

        result = run_diff(repo, "--strict")

        assert result.returncode == 0, result.stdout


class TestRulesTable:
    def test_lists_every_arch_rule_once_in_registry_order(self) -> None:
        from harness.rules import Rule

        table = load_docs().rules_table()

        rows = [line for line in table.splitlines() if line.startswith("| ") and "---" not in line]
        arch = [rule for rule in Rule if rule.value.sensor == "arch"]
        assert rows[0] == "| ID | Rule | Why |"
        assert [row.split(" | ")[0].removeprefix("| ") for row in rows[1:]] == [r.id for r in arch]

    def test_escapes_pipes_inside_cells(self) -> None:
        table = load_docs().rules_table()

        [row] = [line for line in table.splitlines() if line.startswith("| RES-001 |")]
        assert r"Success \| Failure" in row
