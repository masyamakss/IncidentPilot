"""Pure, deterministic incident investigation service (no LLM or network I/O)."""

import hashlib
from collections import Counter

from .models import EventKind, Fact, IncidentStats, Interval, InvestigationReport
from .parser import parse_logs

MAX_LOG_BYTES = 1_048_576  # 1 MiB; upload is read with an additional byte to enforce it.
MAX_LOG_LINES = 10_000


class InvalidLog(ValueError):
    """The file cannot be interpreted as a supported log."""


class LogTooLarge(InvalidLog):
    """Uploaded log exceeds the supported file or line limit."""


def analyze_log(content: bytes) -> InvestigationReport:
    if not content:
        raise InvalidLog("log file is empty")
    if len(content) > MAX_LOG_BYTES:
        raise LogTooLarge("log file exceeds 1 MiB")
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise InvalidLog("log file must be UTF-8 text") from exc
    if "\x00" in text:
        raise InvalidLog("binary/NUL bytes are not allowed")

    result = parse_logs(text)
    if result.total_lines > MAX_LOG_LINES:
        raise LogTooLarge("log file exceeds 10000 lines")
    if not result.timeline:
        raise InvalidLog("no valid timestamped log records found")

    counts = Counter(event.kind.value for event in result.timeline)
    timeouts = [
        event for event in result.timeline if event.kind is EventKind.CONNECTION_TIMEOUT
    ]
    intervals = [
        Interval(
            seconds=(next_event.timestamp - current_event.timestamp).total_seconds(),
            from_evidence_id=current_event.evidence_id,
            to_evidence_id=next_event.evidence_id,
        )
        for current_event, next_event in zip(timeouts, timeouts[1:])
    ]
    facts = []
    for kind, wording in [
        (EventKind.CONNECTION_TIMEOUT, "Connection timeout"),
        (EventKind.RECONNECT_ATTEMPT, "Reconnect attempt"),
        (EventKind.CONNECTION_RECOVERED, "Connection recovery"),
        (EventKind.TRANSPORT_ERROR, "Transport error"),
        (EventKind.CONNECTION_LOST, "Connection loss"),
    ]:
        evidence_ids = [
            event.evidence_id for event in result.timeline if event.kind is kind
        ]
        if evidence_ids:
            facts.append(
                Fact(
                    claim=f"{wording}: {len(evidence_ids)} recorded event(s).",
                    evidence_ids=evidence_ids,
                )
            )
    if intervals:
        facts.append(
            Fact(
                claim="Seconds between consecutive observed connection timeouts: "
                + ", ".join(f"{interval.seconds:g}" for interval in intervals)
                + ".",
                evidence_ids=[event.evidence_id for event in timeouts],
            )
        )

    checks = ["Confirm that application and host clocks are synchronized."]
    if timeouts:
        checks.extend(
            [
                "Correlate timeout timestamps with network packet captures and server logs.",
                "Check RTSP keepalive behavior and client/server timeout settings.",
            ]
        )
    if counts[EventKind.TRANSPORT_ERROR.value]:
        checks.append("Inspect transport error codes and TCP/UDP packet loss.")
    if counts[EventKind.RECONNECT_ATTEMPT.value]:
        checks.append("Review reconnect backoff settings and session lifecycle.")

    return InvestigationReport(
        investigation_id="sha256:" + hashlib.sha256(content).hexdigest(),
        stats=IncidentStats(
            total_lines=result.total_lines,
            parsed_events=len(result.timeline),
            skipped_lines=result.skipped_lines,
            event_counts=dict(sorted(counts.items())),
            timeout_intervals=intervals,
        ),
        facts=facts,
        timeline=result.timeline,
        parse_warnings=result.warning_samples,
        recommended_checks=checks,
    )
