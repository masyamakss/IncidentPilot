"""Offline demo/diagnostics CLI; no API keys required."""

import argparse
import sys
from pathlib import Path

from .investigation import MAX_LOG_BYTES, InvalidLog, analyze_log


def main() -> int:
    parser = argparse.ArgumentParser(description="Analyze a timestamped incident log")
    parser.add_argument("log_file", type=Path)
    args = parser.parse_args()
    try:
        with args.log_file.open("rb") as handle:
            data = handle.read(MAX_LOG_BYTES + 1)
        report = analyze_log(data)
    except (OSError, InvalidLog) as exc:
        print(f"IncidentPilot error: {exc}", file=sys.stderr)
        return 2
    print(report.model_dump_json(indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
