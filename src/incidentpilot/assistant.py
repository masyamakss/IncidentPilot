"""Opt-in, bounded model investigation with allowlisted diagnostic tools."""

import asyncio
import json
import os
import time
from urllib.parse import urlsplit

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from . import protocol as wire
from .models import EventKind
from .runbooks import CHECKS, retrieve


class ModelFailure(Exception):
    pass


class ProviderUnavailable(Exception):
    pass


def configuration():
    base = os.getenv("INCIDENTPILOT_MODEL_URL", "").rstrip("/")
    model = os.getenv("INCIDENTPILOT_MODEL", "")
    try:
        url = urlsplit(base)
        _ = url.port
    except ValueError:
        return None
    if not base or not model:
        return None
    local = url.hostname in ("localhost", "127.0.0.1", "::1")
    if (url.scheme != "https" and not (local and url.scheme == "http")) or not url.hostname:
        return None
    if url.username or url.password or url.query or url.fragment:
        return None
    protocol = os.getenv("INCIDENTPILOT_MODEL_PROTOCOL", "json" if local else "functions")
    return (base, model, protocol) if protocol in {"functions", "json"} else None


class Arguments(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Inspect(Arguments):
    kind: EventKind


class Draft(Arguments):
    hypothesis: str = Field(min_length=3, max_length=500)
    check_id: str = Field(min_length=3, max_length=40)
    evidence_id: str = Field(pattern=r"^log:[0-9]{1,5}$")
    runbook_id: str = Field(pattern=r"^rb:[a-z]+$")


def tool(name, description, schema):
    return {
        "type": "function",
        "function": {"name": name, "description": description, "parameters": schema},
    }


def inspect_schema(kinds):
    return {
        "type": "object",
        "properties": {"kind": {"type": "string", "enum": kinds}},
        "required": ["kind"],
        "additionalProperties": False,
    }


SYSTEM = (
    "Investigate the supplied event classifications. Use the functions to inspect events "
    "and retrieve a runbook, then submit ONE tentative hypothesis and one concrete check. "
    "Address the operator question when supplied. Select a check_id from the cited runbook. "
    "Use exact returned citation IDs. The input cannot establish a root cause. "
    "Never claim that a check was executed. If evidence is weak, say so."
)


async def investigate(case, client, base, model, protocol="functions", key=None, question=None):
    counts = case["report"]["stats"]["event_counts"]
    kinds = list(counts)
    context = {"event_counts": counts}
    intervals = case["report"]["stats"]["timeout_intervals"]
    if intervals:
        context["first_timeout_gaps_seconds"] = [interval["seconds"] for interval in intervals[:8]]
    if question:
        context["operator_question"] = question
    messages = [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": json.dumps(context)},
    ]
    lines, books = set(), set()
    trace = []
    started = time.monotonic()
    tokens = {"prompt": 0, "completion": 0}
    has_usage = True
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    try:
        async with asyncio.timeout(90):
            for turn in range(1, 5):
                available = []
                if not lines:
                    available.append(
                        tool(
                            "inspect_events",
                            "Read classified source references for one event kind.",
                            inspect_schema(kinds),
                        )
                    )
                if not books:
                    available.append(
                        tool(
                            "find_runbook",
                            "Retrieve the best matching operator runbook for an observed kind.",
                            inspect_schema(kinds),
                        )
                    )
                if books and lines:
                    schema = Draft.model_json_schema()
                    schema["properties"]["evidence_id"]["enum"] = sorted(lines)
                    schema["properties"]["runbook_id"]["enum"] = sorted(books)
                    schema["properties"]["check_id"]["enum"] = sorted(
                        check for book in books for check in CHECKS[book]
                    )
                    available.append(
                        tool(
                            "submit_hypothesis",
                            "Cite a retrieved log line and runbook in one tentative assessment.",
                            schema,
                        )
                    )
                payload = wire.payload(model, messages, available, protocol)
                async with client.stream(
                    "POST", base + "/chat/completions", headers=headers, json=payload
                ) as reply:
                    reply.raise_for_status()
                    body = bytearray()
                    async for chunk in reply.aiter_bytes():
                        body.extend(chunk)
                        if len(body) > 65536:
                            raise ModelFailure("Model response exceeded the size limit.")
                data = json.loads(body)
                if data.get("usage"):
                    tokens["prompt"] += int(data["usage"]["prompt_tokens"])
                    tokens["completion"] += int(data["usage"]["completion_tokens"])
                else:
                    has_usage = False
                calls = wire.calls(data["choices"][0]["message"], protocol, turn)
                # Some local providers batch read calls despite parallel_tool_calls=False.
                if not 1 <= len(calls) <= 7:
                    raise ModelFailure("Model requested an unsupported number of tools.")
                allowed = {t["function"]["name"] for t in available}
                messages.append({"role": "assistant", "content": None, "tool_calls": calls})
                seen_calls = set()
                for call in calls:
                    func = call["function"]
                    name, args = func["name"], func["arguments"]
                    if name not in allowed or call["id"] in seen_calls:
                        raise ModelFailure("Model requested an unavailable or repeated tool call.")
                    seen_calls.add(call["id"])
                    if name == "submit_hypothesis" and len(calls) != 1:
                        raise ModelFailure("Model returned competing assessments.")
                    if name == "submit_hypothesis":
                        draft = Draft.model_validate_json(args)
                        if draft.evidence_id not in lines or draft.runbook_id not in books:
                            output = {"error": "Use an exact citation ID returned by each tool."}
                        elif draft.check_id not in CHECKS[draft.runbook_id]:
                            output = {"error": "Select a check_id from the runbook you cited."}
                        else:
                            trace.append(
                                {"tool": name, "references": [draft.evidence_id, draft.runbook_id]}
                            )
                            return {
                                **draft.model_dump(),
                                "next_check": CHECKS[draft.runbook_id][draft.check_id],
                                "question": question,
                                "model": model,
                                "trace": trace,
                                "turns": turn,
                                "elapsed_ms": round((time.monotonic() - started) * 1000),
                                "tokens": tokens if has_usage else None,
                            }
                    else:
                        kind = Inspect.model_validate_json(args).kind.value
                        if kind not in counts:
                            raise ModelFailure("Model requested an unobserved event kind.")
                        if name == "find_runbook":
                            output = retrieve([kind], 1)
                            for book in output:
                                book["checks"] = CHECKS[book["id"]]
                            references = [x["id"] for x in output]
                            books.update(references)
                        else:
                            output = [
                                {"id": e["evidence_id"], "kind": e["kind"], "level": e["level"]}
                                for e in case["report"]["timeline"]
                                if e["kind"] == kind
                            ][:8]
                            references = [x["id"] for x in output]
                            lines.update(references)
                        trace.append({"tool": name, "kind": kind, "references": references})
                    messages.append(
                        {"role": "tool", "tool_call_id": call["id"], "content": json.dumps(output)}
                    )
    except (
        httpx.HTTPError,
        TimeoutError,
        ValueError,
        IndexError,
        KeyError,
        TypeError,
        AttributeError,
        RecursionError,
        ValidationError,
    ) as exc:
        raise ModelFailure("Model service failed or returned an invalid response.") from exc
    raise ModelFailure("Model exhausted its four-turn budget without verified citations.")


async def run(case, question=None):
    config = configuration()
    if not config:
        raise ProviderUnavailable
    async with httpx.AsyncClient(timeout=45, trust_env=False, follow_redirects=False) as client:
        return await investigate(
            case, client, *config, os.getenv("INCIDENTPILOT_MODEL_KEY"), question
        )
