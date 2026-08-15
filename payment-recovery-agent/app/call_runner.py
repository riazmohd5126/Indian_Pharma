"""
app/call_runner.py
M1 orchestration: check suppression (hard rule 6 — not milestone-gated,
applies from day one), place one call via Plivo, log the outcome. No
listening, no branching, no personalization yet — that's M2/M3.

Usage (manual smoke test — needs real PLIVO_*/SARVAM_API_KEY/PUBLIC_BASE_URL):
    python -m app.call_runner --pharmacy "Test Pharmacy" --phone "+919999999999"
    python -m app.call_runner --pharmacy "Test Pharmacy" --phone "9999999999" --dry-run
"""

import argparse
import logging
import sqlite3
from typing import Optional

from app import db, ivr_xml
from app.config import database_path, public_base_url
from app.phone import normalize_to_e164, InvalidPhoneNumberError
from app.telephony import PlivoTelephonyClient, PlivoError

logger = logging.getLogger("call_runner")


def run_one_call(
    pharmacy_name: str,
    phone_raw: str,
    conn: Optional[sqlite3.Connection] = None,
    telephony: Optional[PlivoTelephonyClient] = None,
    dry_run: bool = False,
) -> dict:
    """
    Suppression is checked BEFORE anything else touches the telephony
    client — hard rule 6, no exceptions. If suppressed, `telephony` is
    never called at all.
    """
    own_conn = conn is None
    conn = conn or db.get_connection(database_path())

    try:
        try:
            phone_e164 = normalize_to_e164(phone_raw)
        except InvalidPhoneNumberError as e:
            return {"status": "invalid_number", "pharmacy": pharmacy_name, "error": str(e)}

        if db.is_suppressed(conn, phone_e164):
            logger.warning(f"Refusing to call {pharmacy_name} ({phone_e164}) — on suppression list")
            return {"status": "suppressed", "pharmacy": pharmacy_name, "phone": phone_e164}

        script = [text for _, text in ivr_xml.SCRIPT_LINES]

        if dry_run:
            return {"status": "dry_run", "pharmacy": pharmacy_name, "phone": phone_e164, "script": script}

        client = telephony or PlivoTelephonyClient()
        answer_url = f"{public_base_url()}/ivr/answer"

        try:
            call_uuid = client.place_call(phone_e164, answer_url)
        except (PlivoError, InvalidPhoneNumberError) as e:
            db.log_call(conn, pharmacy_name, phone_e164, status="failed", notes=str(e))
            return {"status": "failed", "pharmacy": pharmacy_name, "phone": phone_e164, "error": str(e)}

        db.log_call(conn, pharmacy_name, phone_e164, status="initiated", call_uuid=call_uuid)
        return {"status": "initiated", "pharmacy": pharmacy_name, "phone": phone_e164, "call_uuid": call_uuid}
    finally:
        if own_conn:
            conn.close()


def _cli():
    parser = argparse.ArgumentParser(description="M1 telephony proof — place one call")
    parser.add_argument("--pharmacy", required=True)
    parser.add_argument("--phone", required=True)
    parser.add_argument("--dry-run", action="store_true", help="Print the script, place no call")
    args = parser.parse_args()

    result = run_one_call(args.pharmacy, args.phone, dry_run=args.dry_run)
    print(result)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    _cli()
