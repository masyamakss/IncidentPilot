# Architecture

The CLI and legacy analysis endpoint share `analyze_log(bytes)`. Text and journal records converge on one typed event representation. The classifier assigns at most one event kind per source line. Sorting changes display order only. Facts and timeout intervals reference the original line numbers. Parsers never infer root cause.

| Boundary | Implementation and contract |
|---|---|
| Input | `boundary.py` counts actual ASGI body bytes before multipart parsing, including chunked uploads. File bytes and line counts have separate limits. Only localhost hostnames are accepted, and cross-origin browser writes are rejected. |
| Analysis | `parser.py`, `investigation.py`, `models.py`. The output is deterministic and independent of storage and providers. The case digest is based on the original bytes. |
| Saved cases | `store.py` uses short SQLite transactions and one connection per operation. An immediate write transaction covers deduplication and capacity checks. Approval and replay output commit together. Approval retries are idempotent and a conflicting decision returns HTTP 409. |
| Retrieval | `runbooks.py` indexes four bundled operator notes with SQLite FTS5. The MATCH expression uses the observed event-kind vocabulary. Results have stable IDs and a deterministic tie break. |
| Model | `assistant.py` and `protocol.py` support native function calls and JSON Schema actions. Python validates the selected tools, input kinds, returned citations, response size and turn budget. Reading up to eight references per kind keeps requests bounded. The optional 240-character question and the first eight relative timeout gaps give the model context. Each runbook exposes two stable check IDs. Python verifies the chosen action belongs to the cited runbook and resolves the display text locally. Free-text interpretation remains model-generated. |
| Interface | FastAPI serves the workbench, local Swagger UI and API under one origin. Plain JavaScript renders untrusted values as text nodes. The chart bins source timestamps, and filtering and pagination operate on the full timeline in memory. |
| Local replay | A user decision authorizes one deterministic computation over the saved case. The stored result reports the last non-generic event and its line reference. |

A successful assistant run can update only its original case generation. The generation check protects a deleted and reimported case against a late result. Provider errors leave the deterministic report and any earlier successful assessment available. One server process admits one model run at a time. Use the documented single-worker launch.

The workbench does not retain the original uploaded file. The multipart framework can spool uploads temporarily, and the redacted report can still contain sensitive information. Workspace deletion is an application operation, not a forensic erasure guarantee.

The initial corpus is deliberately small. Embedding retrieval, fleet administration, authenticated multi-user hosting and executing operational commands would change the scope or need separate evaluation.
