# Release notes

## 1.1.0 · 2026-12-10

- Focus an assistant run with an optional question and select a concrete check from a retrieved runbook. The saved assessment includes the question, action ID and readable instruction. Earlier case files and bodyless API requests remain supported.
- Added a six-incident benchmark with predefined evidence and action criteria, results from two local Qwen2.5 models and a case-by-case review of misses.
- Added a captioned, 38-second browser walkthrough showing measured timeout gaps, the source message and a real JSON export.

## 1.0.0 · 2026-12-10

First release of the local IncidentPilot investigation workbench.

- Added a responsive browser UI, case history, clickable line evidence, search, filters, JSON export and mobile layouts.
- Added journalctl JSONL input, FFmpeg refusal recognition, and stronger best-effort masking.
- Added SQLite case storage, lexical runbook retrieval, explicit replay approvals, and an opt-in model assistant with source validation and execution traces.
- Preserved the original stateless endpoint, CLI and golden RTSP report. The initial prototype had no saved-case schema to migrate.
- Bundled interactive API docs, deterministic samples, a captured loopback failure, browser screenshots and repeatable tests.

See the verification journal for the tested environments and observed model limitations.
