import json
import subprocess
import sys
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]


def test_ffmpeg_capture_cli_and_http(live_server, tmp_path):
    path = tmp_path / "capture.jsonl"
    subprocess.run([sys.executable, str(ROOT / "scripts/capture_ffmpeg.py"), str(path)], check=True)
    cli = subprocess.run(
        [sys.executable, "-m", "incidentpilot.cli", str(path)], capture_output=True, check=True
    )
    with httpx.Client(trust_env=False) as client:
        case = client.post(
            live_server + "/api/v1/cases",
            files={"file": path.read_bytes()},
            data={"title": "FFmpeg loopback"},
        ).json()
    report = case["report"]
    assert report == json.loads(cli.stdout)
    assert report["stats"]["event_counts"]["transport_error"] >= 1
    assert report["root_cause"] is None
    assert [b for b in case["runbooks"] if b["id"] == "rb:transport"]


def test_cli_error_exit(tmp_path):
    p = subprocess.run(
        [sys.executable, "-m", "incidentpilot.cli", str(tmp_path / "missing")], capture_output=True
    )
    assert p.returncode == 2 and b"IncidentPilot error" in p.stderr and not p.stdout
