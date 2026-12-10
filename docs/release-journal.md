# Development and verification journal

## 1.1.0 · 2026-12-10

**Product goal.** Show an investigator’s complete workflow in under a minute and measure whether an optional model selects an action relevant to the operator’s question.

| Work performed | Outcome |
|---|---|
| Reviewed the v1.0 outputs | A model could supply an internal tool name as a follow-up check. Added eight concrete actions across four runbooks. The server verifies that the action belongs to the cited runbook and resolves the instruction from its catalog. |
| Added an optional investigation question | The UI explains what goes to the configured provider. The API accepts a bodyless request or up to 240 characters. The export preserves the question, selected action and citations. Old free-text assessments still display. |
| Defined the evaluation before inference | Wrote six fixed fixtures and answer keys, then ran both verified Q4_K_M weights on CPU through the same assistant entry point. The small model matched all three criteria in 3/6 and the larger in 4/6. Both missed the FFmpeg refusal. The larger model speculated about a logging fault on a steady capture. [Rubric, raw outputs and interpretation](evaluation/README.md). |
| Recorded the default investigation | Drove a real Chromium session against Uvicorn, inspected Findings and source line 2, clicked Export JSON, then opened the downloaded file. Verified the 30, 30 values in that file. Encoded captions over the browser capture. FFprobe measured 38.13 seconds at 1360 × 916. The inline GIF starts with the opened case. |
| Exercised the new UI with a real model | In Chromium, submitted the timeout-spacing question to local Qwen2.5 1.5B. Reloaded the saved case, checked the question and exported it. The three-step trace selected log:2, rb:timeout and compare_deadline. Captured the assistant screenshot from this run. |
| Ran regression and integration checks | 82 tests passed on Linux with CPython 3.12.16, FFmpeg and Chromium. This includes the real FFmpeg → CLI and HTTP comparison, case persistence, API boundary/error handling and five browser tests. One existing Starlette TestClient deprecation warning remains. |
| Investigated a failing browser test | The new test initially constructed a URL with two slashes from the page’s initial route and received an unexpected response. Switched its setup to the live server fixture’s canonical origin, then reran the complete suite. |
| Checked packaging and source quality | Installed the release wheel into a separate environment outside the checkout. The installed CLI matched the golden report and served the UI, bundled sample, API and question schema. Verified the source distribution contains the benchmark and GIF. Ruff lint and formatting, JS syntax, bytecode compilation and the dependency consistency check passed. |
| Rechecked pinned runtime dependencies | pip-audit reported no known advisories for the versions in constraints.txt at the time checked. The assistant’s external model endpoint was tested live with llama.cpp on loopback. Hosted function calling was exercised with controlled responses. |

## 1.0.0


## 2026-12-10 · Starting point

Recovered the existing `IncidentPilot_v0.1.0.zip` prototype and recorded its source in Git before making changes. The archive contained an empty local Git scaffold, a FastAPI multipart endpoint, CLI, parser, evidence model, golden JSON, example log and tests. The original implementation had no UI for investigators, persistent cases, model runtime or retrieval. Upload size was enforced only after multipart parsing.

Installed the prototype with `python -m pip install --no-build-isolation --no-deps -e .`. The first test invocation found no pytest in the environment. Installed pytest and reran the original suite: **28 passed**. The untouched CLI produced JSON equal to the original golden fixture, including three timeouts and two 30-second intervals.

## Implementation decisions

| Change | Reason and result |
|---|---|
| Kept deterministic evidence as the common API/CLI core | The original golden report remains a regression oracle. JSONL journal records use the same event model and line-ID scheme. |
| Added a single-process FastAPI UI and private local SQLite workspace | A fresh install runs without accounts, a cloud service or a JS toolchain. Original input bytes are used for identification. Only the derived report and case metadata are retained. |
| Bounded request bodies before multipart parsing | Tests exercise streamed over-limit uploads, file and line limits, bad UTF-8, unavailable storage, empty files, dates, offsets and malformed journal fields. |
| Serialized writes | Duplicate imports and opposing decisions were submitted concurrently. Retrying approval gives the original decision timestamp. A late model result cannot attach to a replacement case. |
| Indexed four operator runbooks with SQLite FTS5 | A small versioned corpus has inspectable retrieval behavior. Exact IDs accompany retrieved text. |
| Limited model tools to classified evidence and runbooks | Only observed event kinds can be queried. The model never receives raw message strings. Both local JSON actions and native function arguments pass the same Python validation. |
| Added an explicit replay decision | The application computes and records the last classified signal locally. There are no tools for shell execution, arbitrary network access or changing live services. |
| Used a real browser for UI checks and screenshots | Workflow assertions cover source navigation, filtering, pagination, import errors, mobile sizing, JSON download, replay, history and deletion. Local Swagger assets allow the API explorer to work offline. |

## Failures found during verification

- The system `chromium` launcher existed but its binary was absent. The Playwright CDN returned HTTP 403 in this environment. Used the packaged Chromium 158.0.8127.0 headless executable from `@sparticuz/chromium` via `INCIDENTPILOT_CHROMIUM`. Re-ran real Chromium tests; screenshots come from the running app.
- A first local provider probe could not connect because the model and client ran in separate execution namespaces. Started both in the same process environment, waited for the health endpoint, then repeated the request.
- Qwen2.5 0.5B and 1.5B produced malformed or overlong native function-call sequences on this llama.cpp build. The assistant rejected them. Added bounded batch handling for native read calls and a schema-constrained action adapter for localhost. Native function calling has controlled-provider tests. Live validation reported below uses the JSON adapter.
- The system FFmpeg did not support the proposed wall-clock log flag. The capture helper now wraps actual stderr from a failed RTSP open in the journal JSON envelope, timestamps it at capture completion and normalizes memory addresses. The bundled capture is a real client failure with a generated envelope. It is not exported by journald.
- Invalid escaped Unicode in journal messages and noncanonical timezone offsets needed explicit handling. They now produce skipped-line diagnostics. Moving the size check before parsing also avoids constructing a report for over-limit line counts.
- Upstream Starlette emits a test-only deprecation warning for the HTTPX transport in TestClient. The warning was visible on all three Python versions. The actual TCP and browser tests do not use that transport.

## Executed checks

| Check | Observed result |
|---|---|
| Full suite, CPython 3.11.18, Linux | 76 passed, one upstream test-client warning. |
| Full suite, CPython 3.12.16, Linux | 76 passed, one upstream test-client warning. |
| Full suite, CPython 3.13.5, Linux | 76 passed, one upstream test-client warning. |
| Parser evaluation | Twelve named scenario fixtures assert exact counts and skipped records, valid fact citations and abstention on root cause. Additional regressions cover offsets, credential masking and source ordering. |
| Real FFmpeg, CLI and HTTP | FFmpeg 7.1.6 opened a deliberately closed loopback port. A fresh Uvicorn process accepted the resulting log. Its report matched CLI output and retrieved the transport runbook. Several FFmpeg messages described one refusal. |
| Browser flows | Playwright drove Chromium against live Uvicorn at 1440 × 1000 and 390 × 844. The API explorer loaded with zero off-origin requests. |
| Browser to real model | Clicked Run assistant in Chromium, waited for a tool trace, reloaded and exported JSON. The saved result had three model turns, log:10 and rb:retry. |
| Runtime dependency audit | `python -m pip_audit --no-deps --disable-pip -r constraints.txt` reported no known vulnerabilities in the pinned Linux runtime set at the time checked. |
| Vendored documentation UI | npm audit reported zero advisories for the installed swagger-ui-dist 5.36.0 package tree. Upstream license, bundle notices and version are included. |
| Upload ceiling | Imported 10,000 valid records (400,000 input bytes) through the saved-case endpoint in 0.352 s in one local TestClient run. Adding one line returned HTTP 413. This is a smoke measurement, not a throughput benchmark. |
| Packaging | Built the sdist and wheel. Installed the wheel and constrained runtime dependencies in a fresh environment outside the checkout. The installed CLI matched the golden JSON. A separate Uvicorn process served the UI, local API docs, OpenAPI, bundled assets and samples. Dependency consistency check passed. |
| Static checks | `python -m ruff check src tests scripts`, `python -m ruff format --check src tests scripts`, Python bytecode compilation and the UI JavaScript syntax check passed. |

The full pytest run includes unit, API integration, real process and browser tests. Use `python -m pytest -q tests/test_scenarios.py` for the deterministic scenario set and `python -m pytest -q tests/test_browser.py` for the browser checks. The model run below is separate from those 76 tests.

## Live model evaluation

Ran `python scripts/evaluate_model.py` with Qwen2.5-0.5B-Instruct Q4_K_M under the alias `local-qwen` on CPU, llama.cpp build b13132, four threads and a 4096-token context. The binary and GGUF were verified against their published SHA-256 digests. Only bundled diagnostic samples were used.

| Sample | Turns | Input / output tokens | Wall time | Cited line and document |
|---|---:|---:|---:|---|
| Reconnect loop | 3 | 655 / 132 | 14.1 s | log:10 · rb:retry |
| Transport interruption | 3 | 577 / 139 | 15.5 s | log:3 · rb:transport |
| Steady playback | 3 | 545 / 135 | 9.9 s | log:3 · rb:baseline |

All three runs returned references retrieved during that run. The reconnect response was generic and the other responses largely repeated runbook advice. These cases measure successful tool use and citation resolution. Diagnostic precision on production incidents has not been measured. No paid provider calls were made. Full model outputs are in [evaluation-local.json](evaluation-local.json).

## Release boundaries

The deliverables target a local, single-operator workbench. Linux was exercised directly. The Windows and macOS instructions have not been independently executed. The sample corpus is small and the parser is specific to the documented formats. No production deployment or independent security audit was performed. Hosted Actions execution and GitHub release publication are distinct from the local checks recorded here.
