import asyncio
import json

import httpx
import pytest

from incidentpilot import assistant, store
from incidentpilot.investigation import analyze_log

CASE = {
    "report": analyze_log((store.SAMPLE_DIR / "reconnect.log").read_bytes()).model_dump(mode="json")
}
DRAFT = {
    "hypothesis": "A read deadline could explain the observed cadence.",
    "check_id": "compare_deadline",
    "evidence_id": "log:2",
    "runbook_id": "rb:timeout",
}


def simulate(steps, captured, question=None):
    async def reply(request):
        payload = json.loads(request.content)
        captured.append(payload)
        step = steps[len(captured) - 1]
        if isinstance(step, int):
            return httpx.Response(step)
        name, args = step
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "tool_calls": [
                                {
                                    "id": "call1",
                                    "type": "function",
                                    "function": {"name": name, "arguments": json.dumps(args)},
                                }
                            ]
                        }
                    }
                ],
                "usage": {"prompt_tokens": 12, "completion_tokens": 9},
            },
        )

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(reply)) as client:
            return await assistant.investigate(
                CASE, client, "http://127.0.0.1/v1", "test", question=question
            )

    return asyncio.run(run())


def tools():
    return [
        ("inspect_events", {"kind": "connection_timeout"}),
        ("find_runbook", {"kind": "connection_timeout"}),
    ]


def test_tools_citations_budget_privacy_and_usage():
    requests = []
    question = "Could the read deadline account for these gaps?"
    result = simulate([*tools(), ("submit_hypothesis", DRAFT)], requests, question)
    sent = json.loads(requests[0]["messages"][1]["content"])
    assert sent["operator_question"] == result["question"] == question
    assert sent["first_timeout_gaps_seconds"] == [30, 30]
    assert result["trace"][0]["references"] == ["log:2", "log:5", "log:8"]
    assert result["turns"] == 3 and result["tokens"] == {"prompt": 36, "completion": 27}
    body = json.dumps(requests)
    for private in [
        "rtsp.client",
        "demo.invalid",
        "waiting for RTP",
        "session=A",
        "investigation_id",
    ]:
        assert private not in body
    assert requests[0]["tools"][0]["type"] == "function"


def test_invalid_citation_can_recover():
    steps = [
        *tools(),
        ("submit_hypothesis", {**DRAFT, "evidence_id": "log:1"}),
        ("submit_hypothesis", DRAFT),
    ]
    assert simulate(steps, [])["turns"] == 4


@pytest.mark.parametrize(
    "steps",
    [
        [("unknown_tool", {})],
        [("inspect_events", {"kind": "transport_error"})],
        [("find_runbook", {"kind": "other", "extra": 1})],
        [503],
        [*tools(), *(("submit_hypothesis", {**DRAFT, "runbook_id": "rb:baseline"}),) * 2],
    ],
)
def test_bad_tool_or_provider_fails_closed(steps):
    with pytest.raises(assistant.ModelFailure):
        simulate(steps, [])


@pytest.mark.parametrize(
    "base,ok",
    [
        ("http://127.0.0.1:8080/v1", True),
        ("https://example.invalid/v1", True),
        ("http://example.invalid/v1", False),
        ("https://user:pass@example.invalid/v1", False),
        ("https://example.invalid?key=fake", False),
        ("", False),
    ],
)
def test_operator_endpoint_policy(monkeypatch, base, ok):
    monkeypatch.setenv("INCIDENTPILOT_MODEL_URL", base)
    monkeypatch.setenv("INCIDENTPILOT_MODEL", "test")
    assert bool(assistant.configuration()) is ok


def test_local_schema_mode_validates_provider_choices():
    expected = [*tools(), ("submit_hypothesis", DRAFT)]
    requests = []

    async def reply(request):
        payload = json.loads(request.content)
        assert payload["response_format"]["type"] == "json_schema"
        name, arguments = expected[len(requests)]
        requests.append(payload)
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": json.dumps({"call": {"name": name, "arguments": arguments}})
                        }
                    }
                ]
            },
        )

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(reply)) as client:
            return await assistant.investigate(CASE, client, "http://127.0.0.1/v1", "test", "json")

    result = asyncio.run(run())
    assert result["evidence_id"] == "log:2" and result["tokens"] is None
    schema = requests[-1]["response_format"]["json_schema"]["schema"]
    props = schema["properties"]["call"]["anyOf"][0]["properties"]["arguments"]["properties"]
    assert props["evidence_id"]["enum"] == ["log:2", "log:5", "log:8"]


def test_native_read_batch_is_bounded_and_resolved():
    seen = []

    async def reply(request):
        payload = json.loads(request.content)
        seen.append(payload)
        items = tools() if len(seen) == 1 else [("submit_hypothesis", DRAFT)]
        calls = [
            {
                "id": f"call-{i}",
                "type": "function",
                "function": {"name": name, "arguments": json.dumps(args)},
            }
            for i, (name, args) in enumerate(items)
        ]
        return httpx.Response(200, json={"choices": [{"message": {"tool_calls": calls}}]})

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(reply)) as client:
            return await assistant.investigate(CASE, client, "http://127.0.0.1/v1", "test")

    assert asyncio.run(run())["turns"] == 2
    assert [m["role"] for m in seen[-1]["messages"]][-2:] == ["tool", "tool"]


def test_timeout_and_oversize_response():
    async def slow(request):
        raise httpx.ReadTimeout("provider timed out")

    async def oversized(request):
        return httpx.Response(200, content=b" " * 65537)

    async def check(handler):
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            with pytest.raises(assistant.ModelFailure):
                await assistant.investigate(CASE, client, "http://127.0.0.1/v1", "test")

    for handler in (slow, oversized):
        asyncio.run(check(handler))


@pytest.mark.parametrize("bad_check", ["find_runbook", "measure_backoff"])
def test_check_must_belong_to_cited_runbook_and_can_be_corrected(bad_check):
    steps = [
        *tools(),
        ("submit_hypothesis", {**DRAFT, "check_id": bad_check}),
        ("submit_hypothesis", DRAFT),
    ]
    result = simulate(steps, [])
    assert result["turns"] == 4
    assert result["next_check"] == assistant.CHECKS["rb:timeout"]["compare_deadline"]
