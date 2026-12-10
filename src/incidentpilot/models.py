"""Typed public data contracts. These are also FastAPI response models."""

from datetime import datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field


class EventKind(StrEnum):
    CONNECTION_TIMEOUT = "connection_timeout"
    RECONNECT_ATTEMPT = "reconnect_attempt"
    CONNECTION_RECOVERED = "connection_recovered"
    TRANSPORT_ERROR = "transport_error"
    CONNECTION_LOST = "connection_lost"
    STREAM_STARTED = "stream_started"
    OTHER = "other"


class LogEvent(BaseModel):
    evidence_id: str
    line_number: int = Field(ge=1)
    timestamp: datetime
    level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]
    component: str
    kind: EventKind
    message: str


class ParseWarning(BaseModel):
    line_number: int = Field(ge=1)
    reason: str


class Fact(BaseModel):
    claim: str
    evidence_ids: list[str]


class Interval(BaseModel):
    seconds: float = Field(ge=0)
    from_evidence_id: str
    to_evidence_id: str


class IncidentStats(BaseModel):
    total_lines: int
    parsed_events: int
    skipped_lines: int
    event_counts: dict[str, int]
    timeout_intervals: list[Interval]


class InvestigationReport(BaseModel):
    investigation_id: str
    mode: Literal["deterministic"] = "deterministic"
    root_cause: None = None
    stats: IncidentStats
    facts: list[Fact]
    timeline: list[LogEvent]
    parse_warnings: list[ParseWarning]
    recommended_checks: list[str]
