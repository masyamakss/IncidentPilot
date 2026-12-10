"""Bounded local workspace. Writes serialize before checking their preconditions."""

import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from .investigation import analyze_log
from .models import InvestigationReport
from .runbooks import retrieve

SAMPLE_DIR = Path(__file__).with_name("samples")
SAMPLES = {
    "reconnect": ("RTSP reconnect loop", "reconnect.log"),
    "transport": ("Transport interruption", "transport.log"),
    "steady": ("Steady playback", "steady.jsonl"),
}
MAX_CASES = 40


class CaseNotFound(KeyError):
    pass


class WorkspaceFull(Exception):
    pass


class DecisionConflict(Exception):
    pass


def database_path() -> Path:
    return Path(os.getenv("INCIDENTPILOT_DB", "~/.incidentpilot/workspace.sqlite3")).expanduser()


@contextmanager
def connection():
    path = database_path()
    try:
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.close(os.open(path, os.O_CREAT | os.O_RDWR, 0o600))
    except OSError as exc:
        raise sqlite3.OperationalError("Cannot open the local workspace") from exc
    db = sqlite3.connect(path, timeout=5)
    db.execute("PRAGMA secure_delete=ON")
    db.row_factory = sqlite3.Row
    try:
        with db:
            yield db
    finally:
        db.close()


def initialize():
    with connection() as db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("""CREATE TABLE IF NOT EXISTS cases (
            id TEXT PRIMARY KEY, title TEXT NOT NULL, created TEXT NOT NULL,
            source TEXT NOT NULL, events INTEGER NOT NULL, report TEXT NOT NULL,
            decision TEXT NOT NULL DEFAULT 'pending', decided_at TEXT, replay TEXT, ai TEXT)""")
        db.execute("CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY)")
        if not db.execute("SELECT 1 FROM settings WHERE key='seeded'").fetchone():
            title, filename = SAMPLES["reconnect"]
            insert(db, analyze_log((SAMPLE_DIR / filename).read_bytes()), title, "sample")
            db.execute("INSERT INTO settings VALUES ('seeded')")


def insert(db, report: InvestigationReport, title: str, source: str) -> str:
    case_id = report.investigation_id.removeprefix("sha256:")
    if db.execute("SELECT 1 FROM cases WHERE id=?", (case_id,)).fetchone():
        return case_id
    if db.execute("SELECT count(*) FROM cases").fetchone()[0] >= MAX_CASES:
        raise WorkspaceFull
    db.execute(
        "INSERT INTO cases (id,title,source,created,events,report) VALUES (?,?,?,?,?,?)",
        (
            case_id,
            title,
            source,
            datetime.now(UTC).isoformat(),
            report.stats.parsed_events,
            report.model_dump_json(),
        ),
    )
    return case_id


def save(report, title: str, source: str):
    with connection() as db:
        db.execute("BEGIN IMMEDIATE")
        case_id = insert(db, report, title, source)
        return load(db, case_id)


def list_cases():
    with connection() as db:
        return [
            dict(row)
            for row in db.execute(
                "SELECT id,title,created,source,events FROM cases ORDER BY created DESC,id"
            )
        ]


def load(db, case_id: str):
    row = db.execute("SELECT * FROM cases WHERE id=?", (case_id,)).fetchone()
    if row is None:
        raise CaseNotFound(case_id)
    case = dict(row)
    report = case["report"] = json.loads(case["report"])
    case["replay"] = json.loads(case["replay"]) if case["replay"] else None
    case["ai"] = json.loads(case["ai"]) if case["ai"] else None
    case["runbooks"] = retrieve(list(report["stats"]["event_counts"]))
    return case


def get(case_id: str):
    with connection() as db:
        return load(db, case_id)


def remove(case_id: str):
    with connection() as db:
        if not db.execute("DELETE FROM cases WHERE id=?", (case_id,)).rowcount:
            raise CaseNotFound(case_id)


def decide(case_id: str, outcome: str):
    with connection() as db:
        db.execute("BEGIN IMMEDIATE")
        case = load(db, case_id)
        if case["decision"] not in ("pending", outcome):
            raise DecisionConflict
        if case["decision"] == outcome:
            return case
        replay = None
        if outcome == "approved":
            signals = [e for e in case["report"]["timeline"] if e["kind"] != "other"]
            last = signals[-1] if signals else None
            replay = json.dumps(
                {
                    "last_signal": last["kind"] if last else "unknown",
                    "evidence_id": last["evidence_id"] if last else None,
                }
            )
        db.execute(
            "UPDATE cases SET decision=?,decided_at=?,replay=? WHERE id=?",
            (outcome, datetime.now(UTC).isoformat(), replay, case_id),
        )
        return load(db, case_id)


def save_ai(case_id: str, result: dict, created: str):
    with connection() as db:
        if not db.execute(
            "UPDATE cases SET ai=? WHERE id=? AND created=?", (json.dumps(result), case_id, created)
        ).rowcount:
            raise CaseNotFound(case_id)
        return load(db, case_id)
