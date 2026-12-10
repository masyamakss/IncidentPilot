# IncidentPilot

Investigate a streaming incident from the lines that recorded it. IncidentPilot turns a service log or a systemd journal export into a chronological timeline, measures gaps between timeouts, and links observations to their source lines. The workbench runs locally with Python and SQLite. An optional model can investigate a case using read-only tools.

Built through **vibe coding with OpenAI Codex under human direction**. The human set the product goals. Codex implemented, tested and released the workbench.

[![Recorded IncidentPilot walkthrough showing the timeout findings, original log line and exported JSON](docs/demo/workbench.gif)](https://github.com/masyamakss/IncidentPilot/releases/download/v1.1.0/incidentpilot-workbench.mp4)

**[Watch the 38-second demo in full resolution](https://github.com/masyamakss/IncidentPilot/releases/download/v1.1.0/incidentpilot-workbench.mp4)** · [Static screenshot](docs/screenshots/workbench.png) · [Model evaluation](docs/evaluation/README.md)

The recording follows one case from three RTSP timeouts through two 30-second gaps, the original message at `log:2`, and the downloaded JSON.

## Run it

From the extracted release source or repository root, use Python 3.11+ with SQLite FTS5. On Linux or macOS:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -c constraints.txt .
python -m uvicorn incidentpilot.api:app --host 127.0.0.1 --port 8000
```

On Windows PowerShell, create the environment with `py -3 -m venv .venv` and use `.\.venv\Scripts\python.exe` for the two `python -m` commands. A prebuilt wheel can also be installed with `python -m pip install path/to/incidentpilot-1.1.0-py3-none-any.whl`. No JavaScript build step is required.

Open **[the local workbench](http://127.0.0.1:8000)**. The first launch opens **RTSP reconnect loop**. Select **log:2** to read the first timeout, then **Findings** to see two 30-second gaps. **Runbooks** explains what to check next. **Export JSON** includes the original evidence report, runbooks, model assessment and replay decision when present.

## Bring a case

Choose **New investigation** and upload a UTF-8 file or paste text. Each timestamped service record has the form:

```text
2026-11-12T10:00:30Z ERROR rtsp.client connection timeout waiting for RTP packets
```

A UTC offset is required. The parser also accepts one journal object per line, as produced by `journalctl -u YOUR_SERVICE --since '10 minutes ago' -o json > incident.jsonl`. It reads `__REALTIME_TIMESTAMP` in microseconds, `MESSAGE`, `PRIORITY`, and the identifier or process name. Binary journal fields and malformed records produce line-numbered warnings. An entirely unparseable file produces a validation error.

| Try this case | What to look for |
|---|---|
| RTSP reconnect loop | Ten messages, three timeouts, three retries, three recoveries. |
| Transport interruption | A socket error and a loss message followed by a retry and recovery. |
| Steady playback | Three journal records with no classified timeout. |
| [Captured FFmpeg refusal](examples/ffmpeg-refused.jsonl) | A real FFmpeg client attempted to open a closed loopback TCP port. Multiple diagnostic messages describe the same failed open. |

Use **Case history** to reopen or delete reports. Identical bytes reopen the original case. The workspace holds up to 40 distinct cases. Reaching capacity leaves existing cases intact and returns an actionable conflict. The case ID is the original upload's SHA-256, so line numbers remain stable even after chronological sorting.

## Optional model investigation

Choose an OpenAI-compatible **Chat Completions** endpoint and set its URL and model identifier in the server environment. For a local llama.cpp server listening on port 8080 with alias `local-qwen`:

```bash
export INCIDENTPILOT_MODEL_URL=http://127.0.0.1:8080/v1
export INCIDENTPILOT_MODEL=local-qwen
python -m uvicorn incidentpilot.api:app --host 127.0.0.1 --port 8000
```

Open **Assistant**, optionally enter an investigation question, then choose **Run assistant**. The model chooses which event kind to inspect, retrieves a runbook and selects one of its operator checks. Python verifies the cited IDs and checks that the selected action belongs to the cited runbook. The UI shows the model’s unverified hypothesis alongside the source line and the selected instruction. The deterministic findings remain available throughout.

Local endpoints default to JSON Schema output for tool selection. Remote HTTPS endpoints default to native function calls. Set `INCIDENTPILOT_MODEL_PROTOCOL` to `json` or `functions` to override. If required, set `INCIDENTPILOT_MODEL_KEY` in the server environment. The browser never receives this value. Hosted providers may charge per request. Each explicit run has a four-request budget, a 90-second deadline, token accounting when the provider supplies usage, and a persisted tool trace on success.

On six fixed incident questions, Qwen2.5 0.5B selected the expected evidence, runbook and action in **3/6** cases, and 1.5B in **4/6**. Both missed the recorded FFmpeg connection refusal. [Case-by-case results and reproduction](docs/evaluation/README.md) · [Live assistant screenshot](docs/screenshots/assistant.png).

## Command line and API

```bash
incidentpilot examples/rtsp_connection_failure.log
curl -F 'file=@examples/rtsp_connection_failure.log' \
  http://127.0.0.1:8000/api/v1/incidents/analyze
```

The CLI and original multipart endpoint return the same deterministic report without saving a case. Interactive API documentation is bundled at **[/docs](http://127.0.0.1:8000/docs)**. The machine-readable contract is at `/openapi.json`.

| Endpoint | Operation |
|---|---|
| `GET /api/v1/workspace` | List case summaries, samples and configured model. |
| `POST /api/v1/cases` | Analyze and save multipart `file` and optional `title`. |
| `GET` or `DELETE /api/v1/cases/{id}` | Read or delete a saved case by its 64-character digest. |
| `POST /api/v1/samples/{sample}` | Open the named sample. |
| `POST /api/v1/cases/{id}/assistant` | Run the model with an optional JSON body such as `{"question":"Investigate the timeout spacing."}` (240-character limit). |
| `POST /api/v1/cases/{id}/decision` | Send `{"outcome":"approved"}` or `{"outcome":"rejected"}` for a local replay. |

## Operating limits

- Designed for one operator on loopback. The app has no accounts, tenant isolation or public hosting configuration. Any local process able to reach it can use the API.
- Uploads are limited to 1 MiB and 10,000 lines. A line over 8,192 characters is skipped. Up to 20 warning details are kept. English phrase rules classify recorded messages; counts represent matching records, and intervals cover the entire file. Use a single stream per file for stream-specific timing.
- The SQLite database defaults to `~/.incidentpilot/workspace.sqlite3`. Set `INCIDENTPILOT_DB` to choose another path. Case titles, timestamps and redacted event messages are stored locally in plaintext. Masking common credentials is best effort. Review real logs and JSON exports before sharing.
- The model receives the optional question as typed, event kinds and counts, up to eight relative timeout gaps, severity levels, line IDs and retrieved runbook content. The app excludes raw messages, filenames, components and absolute event timestamps from the automatically assembled context. Enter only information you intend to send to the configured provider.
- **Replay** records an explicit decision and, when approved, computes the last recorded lifecycle signal. It never connects to or restarts a camera. A missing root cause remains `null`.

## Verify the release

The full suite needs Chromium and FFmpeg on the test machine. They are optional for ordinary use.

```bash
python -m pip install -c constraints.txt -e '.[dev]'
python -m playwright install chromium --only-shell
python -m pytest -q
```

Install FFmpeg using your system package manager. In minimal Linux environments, use `python -m playwright install --with-deps chromium --only-shell`. To select an existing compatible Chromium executable, set `INCIDENTPILOT_CHROMIUM`. To regenerate the three deterministic UI screenshots, set `INCIDENTPILOT_SCREENSHOTS=docs/screenshots` and run `python -m pytest -q tests/test_browser.py`.

To reproduce the real loopback failure, run `python scripts/capture_ffmpeg.py capture.jsonl`. To evaluate the configured model, run `python scripts/evaluate_model.py`; use `--sample reconnect` for one run. This last command makes real model requests. The pytest suite uses controlled provider responses.

[Architecture](docs/architecture.md) · [Development and verification journal](docs/release-journal.md) · [Release notes](CHANGELOG.md) · [Mobile screenshot](docs/screenshots/mobile.png)

## Authorship

IncidentPilot was created through **vibe coding with OpenAI Codex under human direction**. The human defined the product and release goals. Codex audited the original v0.1.0 prototype, designed and implemented this release, ran the tests, investigated failures, and prepared the documentation and screenshots. The optional runtime model is independent of the development tool.

Swagger UI is bundled with its upstream license and notices in [web/vendor](src/incidentpilot/web/vendor).
