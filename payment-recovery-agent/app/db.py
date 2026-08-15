"""
app/db.py
SQLite storage for the pilot (Postgres later, not now — CLAUDE.md). Two
tables in M1: `calls` (every call attempt + outcome) and
`suppression_list` (hard rule 6: checked before every single call, no
exceptions). `promises` / `outstanding` are added when M3/M4 first need
them — not before.
"""

import sqlite3
from pathlib import Path
from typing import Optional

from app.time_utils import now_ist_iso

SCHEMA = """
CREATE TABLE IF NOT EXISTS calls (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    call_uuid         TEXT,
    pharmacy_name     TEXT NOT NULL,
    phone_e164        TEXT NOT NULL,
    status            TEXT NOT NULL,
    initiated_at_ist  TEXT NOT NULL,
    ended_at_ist      TEXT,
    notes             TEXT
);

CREATE TABLE IF NOT EXISTS suppression_list (
    phone_e164   TEXT PRIMARY KEY,
    reason       TEXT,
    added_at_ist TEXT NOT NULL
);
"""

# Valid values for calls.status — kept as a plain set (not an enum) so the
# non-programmer editing hindi_lines.py never has to touch this file, but
# db.log_call still rejects typos early rather than storing garbage.
VALID_STATUSES = {
    "initiated", "answered", "no-answer", "busy", "failed", "completed",
}


def get_connection(db_path: Path) -> sqlite3.Connection:
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def is_suppressed(conn: sqlite3.Connection, phone_e164: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM suppression_list WHERE phone_e164 = ?", (phone_e164,)
    ).fetchone()
    return row is not None


def add_suppression(conn: sqlite3.Connection, phone_e164: str, reason: str = "") -> None:
    conn.execute(
        "INSERT OR REPLACE INTO suppression_list (phone_e164, reason, added_at_ist) "
        "VALUES (?, ?, ?)",
        (phone_e164, reason, now_ist_iso()),
    )
    conn.commit()


def log_call(
    conn: sqlite3.Connection,
    pharmacy_name: str,
    phone_e164: str,
    status: str,
    call_uuid: Optional[str] = None,
    notes: str = "",
) -> int:
    if status not in VALID_STATUSES:
        raise ValueError(f"Unknown call status '{status}' — must be one of {VALID_STATUSES}")
    cur = conn.execute(
        "INSERT INTO calls (call_uuid, pharmacy_name, phone_e164, status, "
        "initiated_at_ist, notes) VALUES (?, ?, ?, ?, ?, ?)",
        (call_uuid, pharmacy_name, phone_e164, status, now_ist_iso(), notes),
    )
    conn.commit()
    return cur.lastrowid


def update_call_status(
    conn: sqlite3.Connection, call_uuid: str, status: str, ended: bool = False
) -> None:
    if status not in VALID_STATUSES:
        raise ValueError(f"Unknown call status '{status}' — must be one of {VALID_STATUSES}")
    if ended:
        conn.execute(
            "UPDATE calls SET status = ?, ended_at_ist = ? WHERE call_uuid = ?",
            (status, now_ist_iso(), call_uuid),
        )
    else:
        conn.execute("UPDATE calls SET status = ? WHERE call_uuid = ?", (status, call_uuid))
    conn.commit()


def call_count_today(conn: sqlite3.Connection, phone_e164: str) -> int:
    """Used by later milestones to enforce the max-2-calls/shop/day guard.
    Present now so M3 doesn't have to touch the schema again."""
    today = now_ist_iso()[:10]  # 'YYYY-MM-DD'
    row = conn.execute(
        "SELECT COUNT(*) AS n FROM calls WHERE phone_e164 = ? AND initiated_at_ist LIKE ?",
        (phone_e164, f"{today}%"),
    ).fetchone()
    return row["n"]
