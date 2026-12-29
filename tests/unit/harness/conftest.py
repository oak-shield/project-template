"""Throwaway git repositories shaped like this project (src/ + tests/unit/)."""

import subprocess
import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[3]


class Repo:
    def __init__(self, root: Path) -> None:
        self.root = root

    def git(self, *args: str) -> str:
        return subprocess.run(
            [
                "git",
                "-c",
                "user.name=test",
                "-c",
                "user.email=test@example.com",
                "-c",
                "commit.gpgsign=false",
                *args,
            ],
            cwd=self.root,
            check=True,
            capture_output=True,
            text=True,
        ).stdout

    def write(self, path: str, content: str) -> Path:
        file = self.root / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(content)
        return file

    def commit(self, message: str) -> str:
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message)
        return self.git("rev-parse", "HEAD").strip()


@pytest.fixture
def repo(tmp_path: Path) -> Repo:
    """Committed base: `greet()` returns "hi" and a test pins it."""
    r = Repo(tmp_path)
    r.git("init", "-q", "-b", "main")
    r.write("pyproject.toml", '[tool.pytest.ini_options]\npythonpath = ["."]\n')
    r.write("src/__init__.py", "")
    r.write("src/greeting.py", 'def greet() -> str:\n    return "hi"\n')
    r.write("tests/__init__.py", "")
    r.write("tests/unit/__init__.py", "")
    r.write(
        "tests/unit/test_greeting.py",
        "from src.greeting import greet\n\n\ndef test_greet():\n    assert greet() == 'hi'\n",
    )
    r.commit("base")
    return r


@pytest.fixture
def layered_repo(tmp_path: Path) -> Repo:
    """Committed base shaped like a module: shop/infra (price) <- shop/application (quote)."""
    r = Repo(tmp_path)
    r.git("init", "-q", "-b", "main")
    r.write("pyproject.toml", '[tool.pytest.ini_options]\npythonpath = ["."]\n')
    for package in (
        "src",
        "src/modules",
        "src/modules/shop",
        "src/modules/shop/infra",
        "src/modules/shop/application",
        "tests",
        "tests/unit",
        "tests/unit/modules",
        "tests/unit/modules/shop",
        "tests/unit/modules/shop/infra",
        "tests/unit/modules/shop/application",
        "src/modules/shop/infra/database",
        "tests/unit/modules/shop/infra/database",
        "tests/integration",
        "tests/integration/modules",
        "tests/integration/modules/shop",
        "tests/integration/modules/shop/infra",
        "tests/integration/modules/shop/infra/database",
    ):
        r.write(f"{package}/__init__.py", "")
    r.write("src/modules/shop/container.py", "WIRED = 1\n")
    r.write("src/modules/shop/infra/prices.py", PRICE.format(10))
    r.write("src/modules/shop/application/quote.py", QUOTE.format(2))
    r.write("src/modules/shop/infra/database/rows.py", ROW.format(10))
    r.write("tests/unit/modules/shop/infra/test_prices.py", PRICE_TEST.format(10))
    r.write("tests/unit/modules/shop/application/test_quote.py", QUOTE_TEST.format(20))
    r.commit("base")
    return r


@pytest.fixture
def mutmut_repo(tmp_path: Path) -> Repo:
    """Committed base: `double()` in the mutated path, pinned by a test that kills its mutants."""
    r = Repo(tmp_path)
    r.git("init", "-q", "-b", "main")
    r.write("pyproject.toml", PYPROJECT)
    for package in ("src", "src/app", "tests", "tests/unit"):
        r.write(f"{package}/__init__.py", "")
    r.write("src/app/calc.py", DOUBLE)
    r.write("src/other.py", "def untouched() -> int:\n    return 1\n")
    r.write("tests/unit/test_double.py", TEST_DOUBLE)
    r.commit("base")
    return r


PRICE = "def price() -> int:\n    return {}\n"
QUOTE = (
    "from src.modules.shop.infra.prices import price\n\n\n"
    "def quote() -> int:\n    return price() * {}\n"
)
PRICE_TEST = (
    "from src.modules.shop.infra.prices import price\n\n\n"
    "def test_price():\n    assert price() == {}\n"
)
QUOTE_TEST = (
    "from src.modules.shop.application.quote import quote\n\n\n"
    "def test_quote():\n    assert quote() == {}\n"
)
ROW = 'def row() -> dict:\n    return {{"price": {}}}\n'
ROW_TEST = (
    "from src.modules.shop.infra.database.rows import row\n\n\n"
    'def test_row():\n    assert row() == {{"price": {}}}\n'
)
PYPROJECT = f"""\
[tool.pytest.ini_options]
pythonpath = ["."]

[tool.mutmut]
paths_to_mutate = "src/app/"
runner = "{sys.executable} -m pytest tests/unit -x -q -p no:cacheprovider"
tests_dir = "tests/unit/"
"""
DOUBLE = "def double(x: int) -> int:\n    return x * 2\n"
TEST_DOUBLE = "from src.app.calc import double\n\n\ndef test_double():\n    assert double(2) == 4\n"
