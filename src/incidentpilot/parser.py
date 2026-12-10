"""Parse timestamped service records and journal exports as untrusted text."""

import json
import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from .models import EventKind, LogEvent, ParseWarning

MAX_LINE_LENGTH = 8_192
MAX_WARNING_SAMPLES = 20

# Intentionally strict: this parser does NOT claim to support arbitrary log formats.
LOG_PATTERN = re.compile(
    r"^(?P<timestamp>\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?"
    r"(?:Z|[+-](?:[01]\d|2[0-3]):[0-5]\d))\s+"
    r"(?P<level>DEBUG|INFO|WARNING|ERROR|CRITICAL)\s+"
    r"(?P<component>[A-Za-z0-9_.-]+)\s+"
    r"(?P<message>.+)$",
    re.IGNORECASE,
)

REDACTIONS = [
    re.compile(r"(?i)(\bAuthorization\s*[:=]\s*(?:Bearer|Basic)\s+)\S+"),
    re.compile(
        r"""(?i)(["']?\b(?:api[_-]?key|password|token|secret)["']?\s*[:=]\s*)(?:"[^"]*"|'[^']*'|[^\s&,;]+)"""
    ),
    re.compile(r"(?i)(\b(?:rtsp[s]?|https?)://)[^/\s@]+@"),
]
PRIORITIES = ["CRITICAL", "CRITICAL", "CRITICAL", "ERROR", "WARNING", "INFO", "INFO", "DEBUG"]


def record(line: str):
    if line.startswith("{"):
        entry = json.loads(line)
        if not isinstance(entry, dict):
            raise ValueError
        micros = str(entry.get("__REALTIME_TIMESTAMP", ""))
        priority = str(entry.get("PRIORITY", "6"))
        component = entry.get("SYSLOG_IDENTIFIER") or entry.get("_COMM") or "journal"
        message = entry.get("MESSAGE")
        if (
            not re.fullmatch(r"[0-9]{1,18}", micros)
            or priority not in {"0", "1", "2", "3", "4", "5", "6", "7"}
            or not isinstance(component, str)
            or not re.fullmatch(r"[\w.@-]{1,128}", component)
            or not isinstance(message, str)
            or not message.strip()
        ):
            raise ValueError
        message.encode("utf-8")  # JSON escapes can encode unpaired surrogates.
        stamp = datetime(1970, 1, 1, tzinfo=UTC) + timedelta(microseconds=int(micros))
        return stamp, PRIORITIES[int(priority)], component, message
    match = LOG_PATTERN.fullmatch(line)
    if match is None:
        raise ValueError
    try:
        stamp = datetime.fromisoformat(match["timestamp"].upper().replace("Z", "+00:00"))
        stamp.astimezone(UTC)  # Reject offsets outside Python's representable UTC range.
    except (ValueError, OverflowError) as exc:
        raise ValueError("invalid timestamp") from exc
    return stamp, match["level"].upper(), match["component"], match["message"]


@dataclass(frozen=True)
class ParseResult:
    total_lines: int
    skipped_lines: int
    timeline: list[LogEvent]
    warning_samples: list[ParseWarning]


def redact_message(message: str) -> str:
    """Basic best-effort secret masking, NOT a general DLP guarantee."""
    for pattern in REDACTIONS:
        message = pattern.sub(
            lambda match: match.group(1) + "[REDACTED]" + ("@" if match[0].endswith("@") else ""),
            message,
        )
    return message


def classify(message: str) -> EventKind:
    """Deterministic demonstration rules, not root-cause inference."""
    normalized = message.casefold()
    if "reconnect attempt" in normalized:
        return EventKind.RECONNECT_ATTEMPT
    if "connection timeout" in normalized or "read timeout" in normalized:
        return EventKind.CONNECTION_TIMEOUT
    if "connection restored" in normalized or "stream recovered" in normalized:
        return EventKind.CONNECTION_RECOVERED
    if "transport error" in normalized or "connection refused" in normalized:
        return EventKind.TRANSPORT_ERROR
    if "connection lost" in normalized:
        return EventKind.CONNECTION_LOST
    if "stream started" in normalized:
        return EventKind.STREAM_STARTED
    return EventKind.OTHER


def parse_logs(text: str) -> ParseResult:
    lines = text.splitlines()
    events: list[LogEvent] = []
    warnings: list[ParseWarning] = []
    skipped = 0

    def skip(line_no: int, reason: str) -> None:
        nonlocal skipped
        skipped += 1
        if len(warnings) < MAX_WARNING_SAMPLES:
            warnings.append(ParseWarning(line_number=line_no, reason=reason))

    for line_number, line in enumerate(lines, start=1):
        if len(line) > MAX_LINE_LENGTH:
            skip(line_number, "line exceeds 8192 characters")
            continue
        try:
            timestamp, level, component, message = record(line.strip())
        except (ValueError, OverflowError, RecursionError) as exc:
            reason = (
                "invalid timestamp"
                if str(exc) == "invalid timestamp"
                else "unsupported or empty log line"
            )
            skip(line_number, reason)
            continue

        message = redact_message(message)
        events.append(
            LogEvent(
                evidence_id=f"log:{line_number}",
                line_number=line_number,
                timestamp=timestamp,
                level=level,
                component=component,
                kind=classify(message),
                message=message,
            )
        )

    # Timeline is chronological, while evidence IDs retain original line locations.
    events.sort(key=lambda event: (event.timestamp, event.line_number))
    return ParseResult(
        total_lines=len(lines),
        skipped_lines=skipped,
        timeline=events,
        warning_samples=warnings,
    )
