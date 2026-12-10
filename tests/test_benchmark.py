import importlib.util
import json
from pathlib import Path

from incidentpilot.investigation import analyze_log
from incidentpilot.runbooks import CHECKS

root = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("benchmark", root / "scripts" / "benchmark.py")
benchmark = importlib.util.module_from_spec(spec)
spec.loader.exec_module(benchmark)


def test_reference_cases_parse_and_check_catalog_matches_rubric():
    cases = json.loads(benchmark.SUITE.read_bytes())
    assert len({case["id"] for case in cases}) == len(cases)
    for case in cases:
        data = (
            (root / case["file"]).read_bytes()
            if "file" in case
            else "\n".join(case["lines"]).encode()
        )
        parsed = analyze_log(data)
        assert not parsed.parse_warnings
        assert set(case["evidence"]) <= {e.evidence_id for e in parsed.timeline}
        assert set(case["checks"]) <= CHECKS[case["runbook"]].keys()


def test_resolving_a_real_line_can_still_fail_the_question():
    case = json.loads(benchmark.SUITE.read_bytes())[0]
    draft = {"evidence_id": "log:1", "runbook_id": "rb:timeout", "check_id": "align_packet_capture"}
    assert benchmark.grade(case, draft) == {
        "evidence": False,
        "runbook": True,
        "check": False,
        "all": False,
    }
    assert not any(benchmark.grade(case, {}).values())
