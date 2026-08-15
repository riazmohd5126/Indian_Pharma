"""
CLAUDE.md hard rule 6: suppression list is checked before every single
call, no exceptions. test_suppressed_number_never_calls_telephony asserts
this mechanically — RaisingTelephony blows up the test if place_call is
ever reached for a suppressed number.
"""

from app import db
from app.call_runner import run_one_call


class RaisingTelephony:
    def place_call(self, *args, **kwargs):
        raise AssertionError("telephony.place_call must not be called here")


class RecordingTelephony:
    def __init__(self):
        self.calls = []

    def place_call(self, to_raw, answer_url):
        self.calls.append((to_raw, answer_url))
        return "uuid-xyz"


def test_suppressed_number_never_calls_telephony(tmp_path):
    conn = db.get_connection(tmp_path / "t.db")
    db.add_suppression(conn, "+919000000009", reason="complaint")

    result = run_one_call("Test Pharmacy", "9000000009", conn=conn, telephony=RaisingTelephony())

    assert result["status"] == "suppressed"


def test_dry_run_returns_script_and_calls_nothing(tmp_path):
    conn = db.get_connection(tmp_path / "t.db")

    result = run_one_call(
        "Test Pharmacy", "9000000001", conn=conn, telephony=RaisingTelephony(), dry_run=True
    )

    assert result["status"] == "dry_run"
    assert len(result["script"]) == 2


def test_invalid_number_short_circuits_before_suppression_or_telephony(tmp_path):
    conn = db.get_connection(tmp_path / "t.db")

    result = run_one_call("Test Pharmacy", "12345", conn=conn, telephony=RaisingTelephony())

    assert result["status"] == "invalid_number"


def test_successful_call_is_placed_and_logged(tmp_path, monkeypatch):
    conn = db.get_connection(tmp_path / "t.db")
    monkeypatch.setenv("PUBLIC_BASE_URL", "https://example.com")
    telephony = RecordingTelephony()

    result = run_one_call("Test Pharmacy", "9000000001", conn=conn, telephony=telephony)

    assert result["status"] == "initiated"
    assert telephony.calls == [("+919000000001", "https://example.com/ivr/answer")]

    row = conn.execute("SELECT * FROM calls WHERE call_uuid = 'uuid-xyz'").fetchone()
    assert row is not None
    assert row["status"] == "initiated"
    assert row["pharmacy_name"] == "Test Pharmacy"
