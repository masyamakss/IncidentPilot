# Incremental release plan and acceptance criteria

| Stage | Deliverable | Measurable exit criterion |
|---|---|---|
| 0-1 | Environment, API, parser, synthetic RTSP case | `pytest` passes offline; demo reports 3 timeouts, 3 reconnects, 3 recoveries, `[30, 30]` second gaps; every fact links to real line IDs; `root_cause` remains null |
| 2a | Single real LLM agent with safe read-only tools | One real end-to-end call using an explicitly configured paid API key; tracing shows tool choice, arguments, results, bounded agent loop; mock tests cost $0 |
| 2b | API integration and typed AI report | JSON report with facts vs hypotheses, source ID validation, error/timeout handling and end-to-end test |
| 3a | SQLite FTS5 documentation retrieval | Test documents are indexed, exact matches link to stable chunk IDs; retrieval tests pass |
| 3b | Semantic retrieval | Embeddings added, quality compared against keyword baseline; limitations documented |
| 4 | Approval workflow (simulated only) | Proposed state-changing tool cannot run until approved; reject, retry and replay tests pass |
| 5 | Evaluation and reliability | 10–15 scenario fixtures; rule-based metrics and budgeted live LLM evals; negative injection/error tests |
| 6 | Simple web demo | Upload → investigation → timeline → tool trace → report → citations → approval works interactively |
| 7 | Portfolio release | English README, screenshots, demo video, GitHub publication and reproducible setup |

Do not build stage 3/4/5/6/7 before the previous core works. Production
hardening is out of scope until requirements demand it.

## Next two priority tasks

1. Complete real tool-calling runtime (read-only): parser and timeline are
   callable from a **single** agent; limit steps and tool outputs.
2. Add answer evidence validation: model citations must resolve to existing
   `log:N` IDs, with unknown IDs rejected and root-cause statements treated
   as hypotheses unless supported by explicit evidence.
