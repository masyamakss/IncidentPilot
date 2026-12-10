"""Capture a real failed RTSP open on loopback into a journal-compatible JSONL log."""

import argparse
import json
import re
import socket
import subprocess
import time
from pathlib import Path


def capture():
    # Bound but not listening, so no unrelated process can claim this TCP port.
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        url = f"rtsp://127.0.0.1:{sock.getsockname()[1]}/demo"
        command = [
            "ffmpeg",
            "-nostdin",
            "-hide_banner",
            "-loglevel",
            "level+error",
            "-rtsp_transport",
            "tcp",
            "-i",
            url,
            "-f",
            "null",
            "-",
        ]
        run = subprocess.run(command, capture_output=True, timeout=12, text=True)
    if run.returncode == 0 or "Connection refused" not in run.stderr:
        raise RuntimeError("FFmpeg did not report the expected loopback refusal")
    now = time.time_ns() // 1000
    return "".join(
        json.dumps(
            {
                "__REALTIME_TIMESTAMP": str(now),
                "PRIORITY": "3",
                "SYSLOG_IDENTIFIER": "ffmpeg",
                "MESSAGE": re.sub(r"0x[0-9a-fA-F]+", "<address>", line),
            }
        )
        + "\n"
        for line in run.stderr.splitlines()
        if line.strip()
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.write_text(capture(), encoding="utf-8")
