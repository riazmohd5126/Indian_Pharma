import pytest

from app import db


def test_suppression_round_trip(tmp_path):
    conn = db.get_connection(tmp_path / "test.db")
    assert db.is_suppressed(conn, "+919000000001") is False
    db.add_suppression(conn, "+919000000001", reason="complaint")
    assert db.is_suppressed(conn, "+919000000001") is True


def test_log_call_round_trip(tmp_path):
    conn = db.get_connection(tmp_path / "test.db")
    row_id = db.log_call(conn, "Test Chemist", "+919000000002", status="initiated", call_uuid="abc123")
    row = conn.execute("SELECT * FROM calls WHERE id = ?", (row_id,)).fetchone()
    assert row["pharmacy_name"] == "Test Chemist"
    assert row["phone_e164"] == "+919000000002"
    assert row["status"] == "initiated"
    assert row["ended_at_ist"] is None


def test_update_call_status_sets_ended_at(tmp_path):
    conn = db.get_connection(tmp_path / "test.db")
    db.log_call(conn, "Test Chemist", "+919000000002", status="initiated", call_uuid="abc123")
    db.update_call_status(conn, "abc123", "completed", ended=True)
    row = conn.execute("SELECT * FROM calls WHERE call_uuid = 'abc123'").fetchone()
    assert row["status"] == "completed"
    assert row["ended_at_ist"] is not None


def test_log_call_rejects_unknown_status(tmp_path):
    conn = db.get_connection(tmp_path / "test.db")
    with pytest.raises(ValueError):
        db.log_call(conn, "Test Chemist", "+919000000002", status="not-a-real-status")


def test_call_count_today(tmp_path):
    conn = db.get_connection(tmp_path / "test.db")
    assert db.call_count_today(conn, "+919000000003") == 0
    db.log_call(conn, "Test Chemist", "+919000000003", status="initiated")
    db.log_call(conn, "Test Chemist", "+919000000003", status="initiated")
    assert db.call_count_today(conn, "+919000000003") == 2
