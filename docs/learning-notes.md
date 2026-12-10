# Learning notes — IncidentPilot

Historical notes from v0.1.0. See the [current architecture](architecture.md) for v1.0.0.

## Lesson 1: Separate deterministic facts from model inference

The original raw log is *data*, not a command. A pure Python parser turns lines
into typed events, records line numbers and timestamps, and classifies a few
explicit phrases. The report retains these references as `log:N`.

**C++ analogy:** `LogEvent` is like a validated domain `struct`, and
`analyze_log(bytes) -> InvestigationReport` acts like a pure service function.
Pydantic validates runtime data contracts; FastAPI binds them to HTTP/OpenAPI.
The HTTP endpoint is intentionally thin: it only handles input and errors.

**Important distinction:** detecting timeouts every 30 seconds does not prove
that the camera, server, or network caused them. Correct diagnosis must report
unknown root cause when the available data is insufficient.

## Lesson 2 (next): Tool calling vs a normal function call

A normal function call is chosen by the program. In tool calling, the model
chooses *which declared tool to ask for*, and generates structured arguments.
Our program validates these arguments, invokes only allowlisted functions, and
returns the tool output to the model. The model never obtains arbitrary shell
access just because log text asks for it.

## Lesson 3 (later): RAG

RAG = Retrieval-Augmented Generation. Fetch relevant documentation fragments
before asking the model to answer. FTS5 is **lexical** (finds words);
embeddings-based search is **semantic** (uses a vector representation). Both
require retrieval evaluation and stable citation identifiers.

## Open learning questions

- How should we represent 'correlation' without inventing causality?
- How do we validate that a model's `log:N` citations actually exist?
- Which trace signals reliably expose tool-calling failures?
- When should the agent abstain instead of choosing another tool?
