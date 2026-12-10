"""Measure one real opt-in assistant run per selected built-in sample."""

import argparse
import asyncio
import json

from incidentpilot import assistant, store
from incidentpilot.investigation import analyze_log


async def evaluate(names):
    if not assistant.configuration():
        raise SystemExit("Set INCIDENTPILOT_MODEL_URL and INCIDENTPILOT_MODEL first.")
    results = []
    for name in names:
        filename = store.SAMPLES[name][1]
        r = analyze_log((store.SAMPLE_DIR / filename).read_bytes())
        case = {"report": r.model_dump(mode="json")}
        try:
            result = await assistant.run(case)
            real_ids = {e.evidence_id for e in r.timeline}
            cited = result["evidence_id"] in real_ids
            results.append({"sample": name, "valid_line_citation": cited, "assessment": result})
        except assistant.ModelFailure as exc:
            results.append({"sample": name, "error": str(exc)})
    print(json.dumps(results, indent=2))
    return int(any(not row.get("valid_line_citation") for row in results))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sample", choices=store.SAMPLES, action="append")
    args = parser.parse_args()
    raise SystemExit(asyncio.run(evaluate(args.sample or list(store.SAMPLES))))
