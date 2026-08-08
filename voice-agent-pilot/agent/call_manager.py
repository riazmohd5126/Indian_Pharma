"""
agent/call_manager.py
Orchestrates the daily call runs for both agents.

CallManager:
  1. Reads data/pharmacies.csv and data/outstanding.csv
  2. Builds the daily call list — morning order calls (by frequency) and
     afternoon collection calls (> 7 days overdue)
  3. For each pharmacy: builds the personalized prompt, places the call via
     Bolna, waits for completion, parses the result, writes to Sheets
  4. Manages a retry queue for no-answer calls (config.MAX_RETRIES,
     config.RETRY_DELAY_MINUTES apart)
  5. Produces an end-of-day summary dict
"""

import json
import logging
import re
import time
from datetime import datetime, timedelta

import pandas as pd

from config import (
    AGENT_NAME,
    COMPANY_NAME,
    MAX_RETRIES,
    RETRY_DELAY_MINUTES,
    COLLECTION_MIN_DAYS_OVERDUE,
    PHARMACIES_CSV,
    OUTSTANDING_CSV,
    ANTHROPIC_API_KEY,
    CLAUDE_MODEL,
)
from agent.order_prompt import build_prompt as build_order_prompt
from agent.collection_prompt import build_collection_prompt, get_escalation_level
from agent.bolna_client import BolnaClient, BolnaError, InvalidPhoneNumberError

logger = logging.getLogger("call_manager")

# Order frequency -> how many days between calls
FREQUENCY_DAYS = {
    "weekly": 7,
    "biweekly": 14,
    "fortnightly": 14,
    "monthly": 30,
}


# ── DATA LOADING ─────────────────────────────────────────────────────

def load_pharmacies() -> list:
    df = pd.read_csv(PHARMACIES_CSV, dtype=str).fillna("")
    return df.to_dict(orient="records")


def load_outstanding() -> list:
    df = pd.read_csv(OUTSTANDING_CSV, dtype=str).fillna("")
    records = df.to_dict(orient="records")
    for r in records:
        r["amount_due"] = float(r.get("amount_due") or 0)
        r["days_overdue"] = int(float(r.get("days_overdue") or 0))
        r["promises_made"] = int(float(r.get("promises_made") or 0))
        r["promises_kept"] = int(float(r.get("promises_kept") or 0))
    return records


# ── CALL LIST BUILDERS ───────────────────────────────────────────────

def build_morning_call_list() -> list:
    """All pharmacies due for a repeat order today, based on order_frequency.
    For a pilot with no last-call-date history, this simply returns every
    pharmacy in pharmacies.csv — call_manager assumes daily runs and lets
    order_frequency drive future scheduling once call history exists."""
    return load_pharmacies()


def build_afternoon_call_list() -> list:
    """All pharmacies with outstanding payments overdue more than
    config.COLLECTION_MIN_DAYS_OVERDUE days, paired with their pharmacy record."""
    pharmacies_by_name = {p["name"]: p for p in load_pharmacies()}
    outstanding = load_outstanding()

    call_list = []
    for o in outstanding:
        if o["days_overdue"] < COLLECTION_MIN_DAYS_OVERDUE or o["amount_due"] <= 0:
            continue
        pharmacy = pharmacies_by_name.get(o["pharmacy_name"])
        if not pharmacy:
            logger.warning(f"No pharmacy record for outstanding entry: {o['pharmacy_name']}")
            continue
        call_list.append({"pharmacy": pharmacy, "outstanding": o,
                           "level": get_escalation_level(o["days_overdue"])})
    return call_list


# ── TRANSCRIPT -> STRUCTURED JSON ────────────────────────────────────

def _extract_json(text: str) -> dict:
    """Pull the first {...} JSON object out of a text blob."""
    if not text:
        return {}
    cleaned = re.sub(r"```json|```", "", text).strip()
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        pass
    match = re.search(r"\{.*\}", cleaned, re.DOTALL)
    if match:
        try:
            return json.loads(match.group(0))
        except json.JSONDecodeError:
            pass
    return {}


def extract_order_result(transcript: str, pharmacy: dict) -> dict:
    """Ask Claude to turn a raw order-call transcript into the structured
    JSON schema defined in agent/order_prompt.py's OUTPUT section."""
    if not transcript:
        return {"call_status": "no_answer", "pharmacy": pharmacy.get("name", ""),
                "owner": pharmacy.get("owner", ""), "orders": [], "total_items": 0,
                "callback_requested": False, "notes": "No transcript — call not answered"}
    try:
        import anthropic
        client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
        resp = client.messages.create(
            model=CLAUDE_MODEL,
            max_tokens=1024,
            messages=[{
                "role": "user",
                "content": (
                    "Yeh ek pharmacy order call ka transcript hai. Isse structured "
                    "JSON mein extract karo: call_status, pharmacy, owner, "
                    "call_duration, orders (list of {product, qty, unit}), "
                    "total_items, new_product_requests, callback_requested, notes.\n\n"
                    f"Transcript:\n{transcript}\n\nSirf JSON return karo."
                ),
            }],
        )
        text = resp.content[0].text if resp.content else ""
        result = _extract_json(text)
        return result or {"call_status": "completed", "pharmacy": pharmacy.get("name", ""),
                           "owner": pharmacy.get("owner", ""), "orders": [], "notes": "Parse failed",
                           "raw_transcript": transcript}
    except Exception as e:
        logger.error(f"Failed to extract order result via Claude: {e}")
        return {"call_status": "completed", "pharmacy": pharmacy.get("name", ""),
                "owner": pharmacy.get("owner", ""), "orders": [], "notes": f"Extraction error: {e}",
                "raw_transcript": transcript}


def extract_collection_result(transcript: str, pharmacy: dict, outstanding: dict, level: str) -> dict:
    """Ask Claude to turn a raw collection-call transcript into the structured
    JSON schema defined in agent/collection_prompt.py's OUTPUT section."""
    if not transcript:
        return {"call_status": "no_answer", "pharmacy": pharmacy.get("name", ""),
                "owner": pharmacy.get("owner", ""), "amount_discussed": outstanding.get("amount_due", 0),
                "promise_date": "", "promise_amount": 0, "escalation_level": level,
                "notes": "No transcript — call not answered"}
    try:
        import anthropic
        client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
        resp = client.messages.create(
            model=CLAUDE_MODEL,
            max_tokens=1024,
            messages=[{
                "role": "user",
                "content": (
                    "Yeh ek payment collection call ka transcript hai. Isse structured "
                    "JSON mein extract karo: call_status, pharmacy, owner, "
                    "amount_discussed, promise_date, promise_amount, escalation_level, notes.\n\n"
                    f"Transcript:\n{transcript}\n\nSirf JSON return karo."
                ),
            }],
        )
        text = resp.content[0].text if resp.content else ""
        result = _extract_json(text)
        if result:
            result.setdefault("escalation_level", level)
            return result
        return {"call_status": "completed", "pharmacy": pharmacy.get("name", ""),
                "owner": pharmacy.get("owner", ""), "escalation_level": level,
                "notes": "Parse failed", "raw_transcript": transcript}
    except Exception as e:
        logger.error(f"Failed to extract collection result via Claude: {e}")
        return {"call_status": "completed", "pharmacy": pharmacy.get("name", ""),
                "owner": pharmacy.get("owner", ""), "escalation_level": level,
                "notes": f"Extraction error: {e}", "raw_transcript": transcript}


# ── CALL MANAGER ─────────────────────────────────────────────────────

class CallManager:
    def __init__(self, order_agent_id: str = None, collection_agent_id: str = None,
                 bolna_client: BolnaClient = None):
        self.bolna = bolna_client or BolnaClient()
        self.order_agent_id = order_agent_id
        self.collection_agent_id = collection_agent_id
        self.retry_queue = []  # list of {"pharmacy"/"item", "type", "attempts"}
        self.summary = {
            "calls_made": 0, "answered": 0, "no_answer": 0, "failed": 0,
            "orders_taken": 0, "items_ordered": 0,
            "promises_received": 0, "promised_amount_total": 0.0,
        }

    # -- order calls --------------------------------------------------

    def run_order_call(self, pharmacy: dict, test_phone: str = None, dry_run: bool = False) -> dict:
        prompt = build_order_prompt(pharmacy)
        phone = test_phone or pharmacy.get("phone", "")

        if dry_run:
            return {"dry_run": True, "pharmacy": pharmacy.get("name", ""), "prompt": prompt}

        self.summary["calls_made"] += 1
        try:
            call_id = self.bolna.make_call(self.order_agent_id, phone,
                                            metadata={"type": "order", "pharmacy": pharmacy.get("name", "")})
        except InvalidPhoneNumberError as e:
            self.summary["failed"] += 1
            return {"call_status": "failed", "error": str(e), "pharmacy": pharmacy.get("name", "")}
        except BolnaError as e:
            self.summary["failed"] += 1
            self._queue_retry(pharmacy, "order")
            return {"call_status": "failed", "error": str(e), "pharmacy": pharmacy.get("name", "")}

        status = self.bolna.wait_for_completion(call_id)
        if status != "completed":
            self.summary["no_answer"] += 1
            self._queue_retry(pharmacy, "order")
            return {"call_status": status, "pharmacy": pharmacy.get("name", ""), "call_id": call_id}

        self.summary["answered"] += 1
        transcript = self.bolna.get_call_transcript(call_id)
        result = extract_order_result(transcript, pharmacy)
        result["call_id"] = call_id

        if result.get("orders"):
            self.summary["orders_taken"] += 1
            self.summary["items_ordered"] += sum(int(o.get("qty", 0) or 0) for o in result["orders"])

        return result

    # -- collection calls ----------------------------------------------

    def run_collection_call(self, pharmacy: dict, outstanding: dict, level: str,
                             test_phone: str = None, dry_run: bool = False) -> dict:
        prompt = build_collection_prompt(pharmacy, outstanding)
        phone = test_phone or pharmacy.get("phone", "")

        if dry_run:
            return {"dry_run": True, "pharmacy": pharmacy.get("name", ""), "level": level, "prompt": prompt}

        self.summary["calls_made"] += 1
        try:
            call_id = self.bolna.make_call(self.collection_agent_id, phone,
                                            metadata={"type": "collection", "pharmacy": pharmacy.get("name", ""),
                                                      "level": level})
        except InvalidPhoneNumberError as e:
            self.summary["failed"] += 1
            return {"call_status": "failed", "error": str(e), "pharmacy": pharmacy.get("name", "")}
        except BolnaError as e:
            self.summary["failed"] += 1
            self._queue_retry({"pharmacy": pharmacy, "outstanding": outstanding, "level": level}, "collection")
            return {"call_status": "failed", "error": str(e), "pharmacy": pharmacy.get("name", "")}

        status = self.bolna.wait_for_completion(call_id)
        if status != "completed":
            self.summary["no_answer"] += 1
            self._queue_retry({"pharmacy": pharmacy, "outstanding": outstanding, "level": level}, "collection")
            return {"call_status": status, "pharmacy": pharmacy.get("name", ""), "call_id": call_id}

        self.summary["answered"] += 1
        transcript = self.bolna.get_call_transcript(call_id)
        result = extract_collection_result(transcript, pharmacy, outstanding, level)
        result["call_id"] = call_id

        if result.get("promise_date"):
            self.summary["promises_received"] += 1
            self.summary["promised_amount_total"] += float(result.get("promise_amount", 0) or 0)

        return result

    # -- retry queue ------------------------------------------------------

    def _queue_retry(self, item, call_type: str):
        self.retry_queue.append({
            "item": item, "type": call_type, "attempts": 0,
            "next_try_at": datetime.now() + timedelta(minutes=RETRY_DELAY_MINUTES),
        })

    def process_retry_queue(self, test_phone: str = None, dry_run: bool = False) -> list:
        """Re-attempt everything in the retry queue whose next_try_at has passed,
        up to config.MAX_RETRIES attempts each. Returns results for calls that
        were retried this pass."""
        results = []
        still_pending = []
        now = datetime.now()

        for entry in self.retry_queue:
            if entry["attempts"] >= MAX_RETRIES:
                continue  # give up silently after MAX_RETRIES
            if entry["next_try_at"] > now:
                still_pending.append(entry)
                continue

            entry["attempts"] += 1
            if entry["type"] == "order":
                result = self.run_order_call(entry["item"], test_phone=test_phone, dry_run=dry_run)
            else:
                sub = entry["item"]
                result = self.run_collection_call(sub["pharmacy"], sub["outstanding"], sub["level"],
                                                    test_phone=test_phone, dry_run=dry_run)
            result["retry_attempt"] = entry["attempts"]
            results.append(result)

            if result.get("call_status") not in ("completed",) and entry["attempts"] < MAX_RETRIES:
                entry["next_try_at"] = now + timedelta(minutes=RETRY_DELAY_MINUTES)
                still_pending.append(entry)

        self.retry_queue = still_pending
        return results

    # -- summary ------------------------------------------------------

    def end_of_day_summary(self) -> dict:
        return dict(self.summary, timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    pending_retries=len(self.retry_queue))
