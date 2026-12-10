# IncidentPilot project state

- **Version:** 0.1.0
- **Date:** 2026-11-12
- **Stage:** 0–1 (first deterministic end-to-end slice)
- **Source:** local Git repository on branch `main` (no commits yet); no public GitHub remote or deployment created
- **Runtime AI:** not installed, not integrated; no paid API calls made

## Implemented

- Pydantic-typed events, facts, intervals, and reports.
- ISO-8601 aware, strict timestamp parser; skip counters and warning samples.
- RTSP timeout/reconnect/recovery rules and evidence-linked observations.
- UTF-8 validation, 1 MiB and 10,000-line limits, heuristic token masking.
- FastAPI health endpoint and POST upload/analyze endpoint.
- Offline CLI and deterministic RTSP fixture.
- Offline unit/API tests (see verified results below).

## Verified results

- Executed `python -m pytest -q`: **28 passed** (Python 3.13.5).
- Executed `python -m incidentpilot.cli examples/rtsp_connection_failure.log`: 3 timeouts, 3 reconnect attempts, 3 recoveries, `[30.0, 30.0]` second intervals, 10 events, `root_cause=null`.
- Installed editable package with `python -m pip install --no-build-isolation --no-deps -e .` in the pre-provisioned testing environment.
- Executed `python -m compileall -q src` successfully.
- Started a loopback Uvicorn server and verified real `GET /health` plus multipart `POST /api/v1/incidents/analyze` via curl; returned 10 events with expected counts.

## Known limitations

- No LLM, no tool calling, no RAG, no approvals, no web frontend.
- No SQLite persistence or saved investigations yet.
- Parser supports only one synthetic timestamped log grammar.
- Regex-based event classification may omit or misclassify real logs.
- Best-effort token masking is NOT comprehensive secret protection.
- No reverse proxy request-size limit / auth / rate limit (localhost only).
- Uploaded evidence is in-memory only; `log:N` citations refer to one upload.
- No meaningful causal root-cause inference yet; intentionally null.

## Architecture decisions

- Python 3.11+, FastAPI + Pydantic, pytest + HTTPX, no additional services.
- Strict input grammar before extending to real-world formats.
- Facts always reference actual source line IDs.
- Model, storage and network I/O excluded from core parsing and analysis.
- Future: one OpenAI Agents SDK agent with bounded read-only tools.

## Next priority

1. Add tool calling with bounded turns; validate tool outputs/citations.
2. Integrate the single agent into an explicit-cost, opt-in real LLM run.

## Reproduction commands

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev]'
python -m pytest -q
python -m incidentpilot.cli examples/rtsp_connection_failure.log
uvicorn incidentpilot.api:app --host 127.0.0.1 --port 8000
```
