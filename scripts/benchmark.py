"""Grade the configured assistant against the versioned incident questions."""

import argparse
import asyncio
import hashlib
import json
import sys
import time
from pathlib import Path

from incidentpilot import assistant
from incidentpilot.investigation import analyze_log

ROOT = Path(__file__).resolve().parents[1]
SUITE = ROOT / "evaluation" / "cases.json"


def grade(spec, assessment):
    matches = {
        "evidence": assessment.get("evidence_id") in spec["evidence"],
        "runbook": assessment.get("runbook_id") == spec["runbook"],
        "check": assessment.get("check_id") in spec["checks"],
    }
    return {**matches, "all": all(matches.values())}


async def benchmark():
    config = assistant.configuration()
    if not config:
        raise SystemExit("Set INCIDENTPILOT_MODEL_URL and INCIDENTPILOT_MODEL first.")
    suite = SUITE.read_bytes()
    results = []
    for spec in json.loads(suite):
        content = (
            (ROOT / spec["file"]).read_bytes()
            if "file" in spec
            else "\n".join(spec["lines"]).encode()
        )
        report = analyze_log(content).model_dump(mode="json")
        if not set(spec["evidence"]) <= {event["evidence_id"] for event in report["timeline"]}:
            raise ValueError(f"Unknown reference in {spec['id']}")
        started = time.monotonic()
        row = {"case": spec["id"], "input_sha256": hashlib.sha256(content).hexdigest()}
        try:
            row["assessment"] = await assistant.run({"report": report}, spec["question"])
        except assistant.ModelFailure as exc:
            row["error"] = str(exc)
        row["elapsed_ms"] = round(1000 * (time.monotonic() - started))
        row["matches"] = grade(spec, row.get("assessment", {}))
        results.append(row)
        print(f"{spec['id']}: {row['matches']}", file=sys.stderr, flush=True)
    return {
        "model": config[1],
        "protocol": config[2],
        "suite_sha256": hashlib.sha256(suite).hexdigest(),
        "results": results,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="Write JSON here (defaults to stdout).")
    args = parser.parse_args()
    output = json.dumps(asyncio.run(benchmark()), ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.write_text(output, encoding="utf-8")
    else:
        print(output, end="")
