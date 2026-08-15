"""
app/time_utils.py
Timestamps in IST (Asia/Kolkata) throughout — the business runs in India
even when the developer/CI runs in another timezone. Never use naive
datetime.now() elsewhere in the app; always go through here.
"""

from datetime import datetime
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")


def now_ist() -> datetime:
    return datetime.now(IST)


def now_ist_iso() -> str:
    """ISO-8601 string with IST offset, e.g. '2026-08-15T14:03:11+05:30'."""
    return now_ist().isoformat(timespec="seconds")
