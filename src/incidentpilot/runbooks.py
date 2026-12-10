"""Small versioned runbook corpus retrieved with SQLite FTS5."""

import sqlite3

from .models import EventKind

BOOKS = (
    (
        "rb:timeout",
        "RTSP timeout cadence",
        "connection_timeout read timeout keepalive",
        "Compare observed gaps with the configured client read timeout. "
        "Align server logs and a packet capture to the same clock before attributing packet loss.",
    ),
    (
        "rb:retry",
        "Reconnect and recovery",
        "reconnect_attempt connection_recovered backoff retry",
        "Compare retry timestamps with the backoff policy. "
        "Verify that a recovery message is followed by decoded frames "
        "before declaring playback healthy.",
    ),
    (
        "rb:transport",
        "Transport interruption",
        "transport_error connection_lost socket",
        "Check the transport error code on each endpoint. "
        "Compare TCP closure or UDP loss counters with the first failed read.",
    ),
    (
        "rb:baseline",
        "Baseline and clock alignment",
        "stream_started other baseline",
        "Verify clock synchronization and capture a known-good interval from the same component. "
        "Absence of classified errors alone cannot establish service health.",
    ),
)


CHECKS = {
    "rb:timeout": {
        "compare_deadline": (
            "Compare the measured gaps between timeouts with the configured client read deadline."
        ),
        "align_packet_capture": (
            "Align client and server clocks, then inspect a packet capture around "
            "the first timed-out read."
        ),
    },
    "rb:retry": {
        "verify_frames": (
            "Inspect the decoder output immediately after recovery and verify "
            "that frame timestamps advance."
        ),
        "measure_backoff": (
            "Measure the intervals between reconnect attempts and compare them "
            "with the configured backoff policy."
        ),
    },
    "rb:transport": {
        "inspect_socket": (
            "Compare the client socket error with the server listener state at "
            "the time of the failed connection."
        ),
        "compare_counters": (
            "Compare transport error and drop counters on both endpoints across "
            "the first interrupted read."
        ),
    },
    "rb:baseline": {
        "compare_baseline": (
            "Compare this interval with a known-good capture from the same "
            "component under similar load."
        ),
        "verify_clock": (
            "Verify the clock offsets on the recording hosts before interpreting "
            "cross-host event timing."
        ),
    },
}


def retrieve(kinds: list[str], limit: int = 4) -> list[dict[str, str]]:
    # All match terms come from the public event-kind vocabulary.
    terms = [kind for kind in set(kinds) if kind in EventKind._value2member_map_]
    query = " OR ".join(f'"{term}"' for term in sorted(terms)) or '"baseline"'
    db = sqlite3.connect(":memory:")
    try:
        db.execute("CREATE VIRTUAL TABLE docs USING fts5(id UNINDEXED,title,tags,body)")
        db.executemany("INSERT INTO docs VALUES (?,?,?,?)", BOOKS)
        rows = db.execute(
            "SELECT id,title,body FROM docs WHERE docs MATCH ? ORDER BY rank,id LIMIT ?",
            (query, limit),
        )
        return [dict(id=i, title=t, body=b) for i, t, b in rows]
    finally:
        db.close()
