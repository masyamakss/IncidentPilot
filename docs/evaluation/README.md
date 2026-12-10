# Does the next check address the operator’s question?

We asked each model the same six questions through the assistant used by the workbench. **Qwen2.5 0.5B matched the expected source, runbook and action in 3/6 cases. Qwen2.5 1.5B matched all three in 4/6.** Both returned valid source references on every case. The captured FFmpeg refusal exposed the difference. Both models cited the generic error line and recommended a baseline comparison, overlooking the classified refusal lines.

| One attempt per case | Qwen2.5 0.5B | Qwen2.5 1.5B |
|---|---:|---:|
| Resolvable citations | 6/6 | 6/6 |
| Source line relevant to the question | 4/6 | 5/6 |
| Expected runbook | 4/6 | 5/6 |
| Expected operator check | 3/6 | 4/6 |
| All three rubric criteria matched | 3/6 | 4/6 |
| Median elapsed time per case on this host | 5.4 s | 13.6 s |
| Prompt / completion tokens across six cases | 4,324 / 789 | 4,633 / 851 |

## Case-level results

Each cell gives the selected check. Bold indicates that all three rubric criteria matched.

| Operator goal | Expected check | 0.5B | 1.5B |
|---|---|---|---|
| Explain repeated timeout spacing | Compare the read deadline | Verify frames | **Compare deadline** |
| Investigate the captured failed open | Inspect the server listener | Compare baseline | Compare baseline |
| Verify playback after recovery | Verify decoded frames | **Verify frames** | **Verify frames** |
| Investigate retry spacing | Measure backoff | Verify frames | **Measure backoff** |
| Assess a steady capture | Compare a known-good baseline | **Compare baseline** | **Compare baseline** |
| Correlate transport counters | Compare counters | **Compare counters** | Inspect listener |

The score grades the proposed action and its references. The interpretation needs separate review. On steady playback the 1.5B model chose a reasonable baseline check but suggested a logging fault without supporting evidence. On the timeout case it suggested a misconfigured deadline without knowing the configured value. The 0.5B model frequently repeated a runbook instruction as its hypothesis. The workbench labels these interpretations as unverified and keeps the deterministic report’s root cause unset.

## Method and reproduction

The [six-case rubric](../../evaluation/cases.json) defines the question, fixture, acceptable evidence IDs, runbook ID, check IDs and rationale. It was written before either measured run. The assistant receives the question, event counts, up to eight relative timeout gaps, and the outputs of the read tools it selects. The evaluator alone sees the answer key. Matching requires an exact line from the accepted set, the expected runbook and an accepted check. A provider failure earns zero on every criterion. The model generates the hypothesis and selects a check from the retrieved runbook. The operator-facing check text comes from the bundled catalog.

These six curated cases cover this workbench’s supported scenarios. Two are short purpose-written sequences, three use bundled demonstration logs, and one uses a captured FFmpeg loopback refusal. Each model saw each case once. Differences of one case on this set are too small to rank model families or estimate production accuracy. Latency reflects this host and includes the assistant’s HTTP and tool overhead.

Both runs used the official Qwen2.5 Instruct GGUF, Q4_K_M, llama.cpp build b13132, CPU, four inference threads, one request slot, a 4,096-token context, temperature zero and the local JSON Schema protocol. The exact model identifier, case and suite digests, raw hypotheses, check IDs, citations, traces, timings and token usage are in [0.5B results](qwen2.5-0.5b-instruct-q4_k_m.json) and [1.5B results](qwen2.5-1.5b-instruct-q4_k_m.json).

| Model weights | SHA-256 of the GGUF |
|---|---|
| Qwen2.5-0.5B-Instruct Q4_K_M | `74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db` |
| Qwen2.5-1.5B-Instruct Q4_K_M | `6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e` |

Run from the repository root or extracted source distribution after installing IncidentPilot. Start a compatible local endpoint with one of the model files, then use a second terminal for the evaluation.

```bash
llama-server -m path/to/model.gguf --alias local-qwen --host 127.0.0.1 \
  --port 8080 -c 4096 -t 4 --parallel 1 --jinja --no-webui
```

```bash
export INCIDENTPILOT_MODEL_URL=http://127.0.0.1:8080/v1
export INCIDENTPILOT_MODEL=local-qwen
python scripts/benchmark.py --output results.json
```

The runner reports every case, including misses, and writes the comparison data on completion. The [v1.0 evaluation](../evaluation-local.json) used three different prompts and measured citation resolution only. Its scores cover a different task.
