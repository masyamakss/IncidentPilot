import json
from datetime import datetime

import pytest

from incidentpilot.investigation import analyze_log
from incidentpilot.runbooks import retrieve


def journal(message="stream started", priority="6", **extra):
    return json.dumps(
        {
            "__REALTIME_TIMESTAMP": "1700000000123456",
            "PRIORITY": priority,
            "_COMM": "ffmpeg",
            "MESSAGE": message,
            **extra,
        }
    )


def line(msg, clock="2024-01-03T02:01:00Z"):
    return f"{clock} INFO worker {msg}"


@pytest.mark.parametrize(
    "records,counts,skips",
    [
        ([line("stream started")], {"stream_started": 1}, 0),
        (
            [line("read timeout"), line("reconnect attempt")],
            {"connection_timeout": 1, "reconnect_attempt": 1},
            0,
        ),
        ([line("connection restored")], {"connection_recovered": 1}, 0),
        (
            [line("transport error"), line("connection lost")],
            {"connection_lost": 1, "transport_error": 1},
            0,
        ),
        ([line("heartbeat")], {"other": 1}, 0),
        (["unstructured", line("heartbeat")], {"other": 1}, 1),
        ([line("oops", "2024-01-03T02:01:00"), line("ok")], {"other": 1}, 1),
        ([journal(priority="3", message="read timeout")], {"connection_timeout": 1}, 0),
        ([journal(), journal("heartbeat", "7")], {"stream_started": 1, "other": 1}, 0),
        ([journal(MESSAGE=[65, 66]), journal("heartbeat")], {"other": 1}, 1),
        ([journal(PRIORITY=""), journal("connection lost")], {"connection_lost": 1}, 1),
        ([journal(MESSAGE="\ud800"), line("stream started")], {"stream_started": 1}, 1),
    ],
    ids=[
        "startup",
        "retry",
        "recovery",
        "transport",
        "unknown",
        "mixed",
        "naive-clock",
        "journald-timeout",
        "journald-healthy",
        "binary-journal-field",
        "invalid-priority",
        "invalid-unicode",
    ],
)
def test_scenario_matrix(records, counts, skips):
    report = analyze_log("\n".join(records).encode())
    assert report.stats.event_counts == counts
    assert report.stats.skipped_lines == skips
    assert report.root_cause is None
    actual = {e.evidence_id for e in report.timeline}
    assert all(set(f.evidence_ids) <= actual for f in report.facts)
    assert retrieve(list(counts))


def test_journal_preserves_fractional_timestamp_and_redacts():
    data = journal('rtsp://operator:demo@sample.invalid/a password="two words"', priority="3")
    event = analyze_log(data.encode()).timeline[0]
    assert event.timestamp == datetime.fromisoformat("2023-11-14T22:13:20.123456+00:00")
    assert event.level == "ERROR" and event.component == "ffmpeg"
    assert "operator" not in event.message and "words" not in event.message


def test_runbooks_are_ranked_and_stable():
    for k, i in [
        ("transport_error", "rb:transport"),
        ("connection_timeout", "rb:timeout"),
        ("other", "rb:baseline"),
    ]:
        assert retrieve([k], 1)[0]["id"] == i
    assert retrieve(["unrecognized"])[0]["id"] == "rb:baseline"


def test_invalid_offset_is_skipped_before_normalization():
    report = analyze_log((line("ok") + "\n" + line("bad", "2024-01-03T02:01:00+02:99")).encode())
    assert report.stats.parsed_events == report.stats.skipped_lines == 1
