"""scripts/revert_check.py, TDD-003: each changed layer is proven by its own tests (inside-out)."""

from tests.unit.harness.conftest import (
    PRICE,
    PRICE_TEST,
    QUOTE,
    QUOTE_TEST,
    ROW,
    ROW_TEST,
    Repo,
)
from tests.unit.harness.test_revert_check import run

INFRA = "src/modules/shop/infra/prices.py"
APPLICATION = "src/modules/shop/application/quote.py"
INFRA_TEST = "tests/unit/modules/shop/infra/test_prices.py"
APPLICATION_TEST = "tests/unit/modules/shop/application/test_quote.py"


def change_both_layers(repo: Repo) -> None:
    """price 10 -> 11 (infra) and quote x2 -> x3 (application): quote() becomes 33."""
    repo.write(INFRA, PRICE.format(11))
    repo.write(APPLICATION, QUOTE.format(3))


def test_each_layer_with_its_own_failing_test_passes(layered_repo: Repo) -> None:
    change_both_layers(layered_repo)
    layered_repo.write(INFRA_TEST, PRICE_TEST.format(11))
    layered_repo.write(APPLICATION_TEST, QUOTE_TEST.format(33))

    result = run(layered_repo, "--ci", "--base", "HEAD")

    assert result.returncode == 0, result.stdout + result.stderr
    assert "TDD-003" not in result.stdout


def test_layer_without_its_own_test_only_warns_locally(layered_repo: Repo) -> None:
    change_both_layers(layered_repo)
    layered_repo.write(APPLICATION_TEST, QUOTE_TEST.format(33))  # no infra test

    result = run(layered_repo)

    assert result.returncode == 0, result.stdout + result.stderr
    assert "[TDD-003]" in result.stdout
    assert "shop/infra" in result.stdout


def test_layer_without_its_own_test_is_blocked_in_ci(layered_repo: Repo) -> None:
    base = layered_repo.git("rev-parse", "HEAD").strip()
    change_both_layers(layered_repo)
    layered_repo.write(APPLICATION_TEST, QUOTE_TEST.format(33))
    layered_repo.commit("change both layers")

    result = run(layered_repo, "--ci", "--base", base)

    assert result.returncode == 1
    assert "[TDD-003]" in result.stdout
    assert "shop/infra" in result.stdout
    assert "shop/application" not in result.stdout.split("[TDD-003]", 1)[1].split("Fix:")[0]


def test_layer_test_that_passes_without_the_layer_change_is_blocked_in_ci(
    layered_repo: Repo,
) -> None:
    change_both_layers(layered_repo)
    # The infra test changed but still pins the old price: it can't fail on the old infra.
    layered_repo.write(INFRA_TEST, PRICE_TEST.format(10).replace("== 10", "> 0"))
    layered_repo.write(APPLICATION_TEST, QUOTE_TEST.format(33))

    result = run(layered_repo, "--ci", "--base", "HEAD")

    assert result.returncode == 1
    assert "[TDD-003]" in result.stdout
    assert INFRA_TEST in result.stdout


def test_wiring_files_need_no_test_of_their_own(layered_repo: Repo) -> None:
    layered_repo.write("src/modules/shop/container.py", "WIRED = 2\n")
    layered_repo.write("src/modules/shop/infra/__init__.py", "# exported\n")
    layered_repo.write(APPLICATION, QUOTE.format(3))
    layered_repo.write(APPLICATION_TEST, QUOTE_TEST.format(30))

    result = run(layered_repo, "--ci", "--base", "HEAD")

    assert result.returncode == 0, result.stdout + result.stderr
    assert "TDD-003" not in result.stdout


ROWS = "src/modules/shop/infra/database/rows.py"


class TestPersistenceSubLayer:
    """infra/database is its own layer, proven only by tests/integration/.../infra/database/."""

    def test_persistence_change_proven_only_by_a_unit_test_is_blocked_in_ci(
        self, layered_repo: Repo
    ) -> None:
        layered_repo.write(ROWS, ROW.format(11))
        layered_repo.write(
            "tests/unit/modules/shop/infra/database/test_rows.py", ROW_TEST.format(11)
        )

        result = run(layered_repo, "--ci", "--base", "HEAD", "--scope", "all")

        assert result.returncode == 1, result.stdout
        assert "[TDD-003]" in result.stdout
        assert "shop/infra/database" in result.stdout
        assert "tests/integration/modules/shop/infra/database/" in result.stdout

    def test_persistence_change_with_its_integration_test_passes(self, layered_repo: Repo) -> None:
        layered_repo.write(ROWS, ROW.format(11))
        layered_repo.write(
            "tests/integration/modules/shop/infra/database/test_rows.py", ROW_TEST.format(11)
        )

        result = run(layered_repo, "--ci", "--base", "HEAD", "--scope", "all")

        assert result.returncode == 0, result.stdout + result.stderr
        assert "TDD-003" not in result.stdout
