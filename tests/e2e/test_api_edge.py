import json

from tests.e2e.conftest import RunApi


async def test_a_request_to_the_real_api_is_a_flow_logged_under_its_end2end_id(
    run_api: RunApi,
) -> None:
    response, output = await run_api(
        "GET", "/nowhere", headers={"X-End2End-Id": "api-123"}, env={"LOG_FORMAT": "json"}
    )

    assert response.status_code == 404
    assert response.headers["X-End2End-Id"] == "api-123"
    records = []
    for line in output.splitlines():
        try:
            records.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    [summary] = [r for r in records if str(r.get("message", "")).startswith("flow GET (unmatched)")]
    assert summary["end2end_id"] == "api-123"
