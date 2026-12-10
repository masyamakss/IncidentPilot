# IncidentPilot

**Evidence-first AI Incident Investigator — a practical Applied AI Engineering project.**

> Version 0.1.0 is intentionally **deterministic**. It does not yet call any LLM.
> The current implementation proves that log parsing, evidence tracking, and the
> HTTP boundary work before adding an agent.

## Current capabilities

- Upload a UTF-8, timestamped technical log via FastAPI.
- Parse a strict log grammar; record malformed lines without evaluating their contents.
- Classify RTSP reconnect, timeout, recovery, and transport error events.
- Sort events chronologically, preserving source line numbers (`log:LINE`).
- Compute timeout intervals and generate verifiable, evidence-linked observations.
- Refuse to assert a root cause when the data does not establish one.
- Basic masking of common `token=`, `password=`, and `Authorization: Bearer` patterns.
- Reject inputs larger than 1 MiB; never write client-supplied filenames to disk.
- Run unit + FastAPI endpoint tests offline without paid API access.

## Quick start (Linux/macOS)

Requirements: Python 3.11+.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev]'
python -m pytest -q
python -m incidentpilot.cli examples/rtsp_connection_failure.log
```

Start the API in another terminal:

```bash
uvicorn incidentpilot.api:app --host 127.0.0.1 --port 8000 --reload
```

Open http://127.0.0.1:8000/docs, use **POST /api/v1/incidents/analyze**
and upload `examples/rtsp_connection_failure.log`.

Alternatively:

```bash
curl -F 'file=@examples/rtsp_connection_failure.log;type=text/plain' \
  http://127.0.0.1:8000/api/v1/incidents/analyze
```

The sample has three timeouts, three reconnect attempts, and three recoveries.
The observed gaps between timeouts are 30 and 30 seconds.
The system does **not** claim to know why the connection timed out.
A complete reference result is saved in `examples/rtsp_connection_failure.report.json`.

## Input format

Each nonempty line currently uses this strict form:

```text
2026-11-12T10:00:30Z ERROR rtsp.client connection timeout waiting for RTP packets
```

`ISO8601_TIMESTAMP LEVEL COMPONENT MESSAGE`

Timestamps must contain `Z` or a numeric timezone offset. Lines outside
this grammar are skipped and counted. This is not yet a general-purpose log parser.

## Safety and trust boundaries

All uploaded logs are untrusted data. The current implementation executes no
commands, writes no uploaded files to disk, and makes no LLM/network calls.
Messages are redacted on a **best-effort basis only**: masking is not a complete
secret scanner and raw bytes exist transiently in process memory. Do not upload
real credentials or sensitive production logs. For now, run the demo on localhost.
File-size enforcement occurs in the application handler; a public deployment
will additionally need an HTTP reverse-proxy body-size limit, authentication,
rate limiting, and a security review.

## Roadmap

See [docs/roadmap.md](docs/roadmap.md) and [PROJECT_STATE.md](PROJECT_STATE.md).
Our next stage adds **one real agent** with a bounded tool-calling loop and
mock-based tests. SQLite-backed investigations, RAG, approvals, evaluation and
simple Web UI follow incrementally.

## Architecture

See [docs/architecture.md](docs/architecture.md).

## Transparency

Code in this initial scaffold was AI-assisted. All functionality should be
reviewed and understood before it is represented as independently authored.
The archive includes a locally initialized Git repository (`main` branch, no
commits). Configure your own Git author identity before the first commit.
No external GitHub repository or deployment is claimed. An open-source license
has not yet been selected.
