import json

from sqlalchemy.ext.asyncio import AsyncEngine

from tests.e2e.conftest import RunCli


def _json_lines(output: str) -> list[dict[str, str]]:
    lines = []
    for line in output.splitlines():
        try:
            data = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(data, dict):
            lines.append(data)
    return lines


async def test_with_log_format_json_the_cli_logs_one_object_per_line_with_the_ids(
    run_cli: RunCli, committed: AsyncEngine
) -> None:
    code, output = await run_cli("outbox", "run", env={"LOG_FORMAT": "json"})

    assert code == 0, output
    [record] = [r for r in _json_lines(output) if r.get("message") == "nothing to run"]
    assert record["level"] == "INFO"
    assert record["logger"] == "src.modules.outbox.presentation.presenters.run"
    assert {"end2end_id", "trace_id", "span_id", "timestamp"} <= set(record)


async def test_every_line_of_a_command_carries_the_end2end_id_its_caller_chose(
    run_cli: RunCli, committed: AsyncEngine
) -> None:
    code, output = await run_cli(
        "--end2end-id", "demo-123", "outbox", "run", env={"LOG_FORMAT": "json"}
    )

    assert code == 0, output
    records = [r for r in _json_lines(output) if r.get("logger", "").startswith("src.")]
    assert records
    assert {r["end2end_id"] for r in records} == {"demo-123"}
    [summary] = [r for r in records if r["message"].startswith("flow outbox.run ok ")]
    assert "code" in summary["message"]


async def test_the_end2end_id_can_come_from_the_environment(
    run_cli: RunCli, committed: AsyncEngine
) -> None:
    code, output = await run_cli(
        "outbox", "run", env={"LOG_FORMAT": "json", "END2END_ID": "from-env"}
    )

    assert code == 0, output
    assert {r["end2end_id"] for r in _json_lines(output) if "end2end_id" in r} == {"from-env"}


async def test_sql_is_echoed_only_when_database_echo_is_on(
    run_cli: RunCli, committed: AsyncEngine
) -> None:
    quiet_code, quiet = await run_cli("outbox", "run")
    loud_code, loud = await run_cli("outbox", "run", env={"DATABASE_ECHO": "true"})

    assert (quiet_code, loud_code) == (0, 0), quiet + loud
    assert "sqlalchemy.engine.Engine" not in quiet
    assert "sqlalchemy.engine.Engine" in loud
