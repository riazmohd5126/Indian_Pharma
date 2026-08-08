"""
server.py — VOICE AGENT PILOT
FastAPI webhook server that Bolna calls back into when a call finishes.

Configure these URLs as the "webhook" / "callback" URL in your Bolna agent
config (dashboard or API):
  POST {your_host}/webhook/call-complete
  POST {your_host}/webhook/call-failed

Run locally:
  uvicorn server:app --host 0.0.0.0 --port 8000

For Bolna (hosted) to reach a local server during the pilot, tunnel it
(e.g. ngrok http 8000) and use the tunnel URL as the webhook.
"""

import logging
from datetime import datetime

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from agent.call_manager import (
    load_pharmacies, extract_order_result, extract_collection_result, load_outstanding,
)
from sheets_writer import write_order_result, write_collection_result, write_call_log

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("server")

app = FastAPI(title="Voice Agent Pilot — Webhook Server")

# In-memory today's-summary counters (reset on restart — fine for a pilot).
_status = {
    "date": datetime.now().strftime("%Y-%m-%d"),
    "total_calls": 0, "successful": 0, "failed": 0, "pending": 0,
    "orders_taken": 0, "promises_received": 0,
}


def _pharmacy_lookup(name: str) -> dict:
    for p in load_pharmacies():
        if p.get("name", "").strip().lower() == (name or "").strip().lower():
            return p
    return {"name": name, "owner": "", "phone": "", "area": ""}


def _outstanding_lookup(name: str) -> dict:
    for o in load_outstanding():
        if o.get("pharmacy_name", "").strip().lower() == (name or "").strip().lower():
            return o
    return {"pharmacy_name": name, "amount_due": 0, "days_overdue": 0}


@app.post("/webhook/call-complete")
async def call_complete(request: Request):
    """Bolna calls this when a call finishes. Expected payload includes at
    least call_id, agent_type ('order' or 'collection'), pharmacy name,
    transcript, and call_duration — adjust field names below to match
    whatever your Bolna webhook payload actually sends."""
    payload = await request.json()
    logger.info(f"call-complete webhook received: {payload}")

    agent_type = payload.get("metadata", {}).get("type") or payload.get("agent_type", "order")
    pharmacy_name = payload.get("metadata", {}).get("pharmacy") or payload.get("pharmacy", "")
    transcript = payload.get("transcript", "")
    duration = payload.get("call_duration", 0)

    pharmacy = _pharmacy_lookup(pharmacy_name)
    _status["total_calls"] += 1

    try:
        if agent_type == "collection":
            outstanding = _outstanding_lookup(pharmacy_name)
            level = payload.get("metadata", {}).get("level", "level_1")
            result = extract_collection_result(transcript, pharmacy, outstanding, level)
            result["call_duration"] = duration
            write_collection_result(result, pharmacy, outstanding)
            if result.get("promise_date"):
                _status["promises_received"] += 1
        else:
            result = extract_order_result(transcript, pharmacy)
            result["call_duration"] = duration
            write_order_result(result, pharmacy)
            if result.get("orders"):
                _status["orders_taken"] += 1

        write_call_log(pharmacy_name, pharmacy.get("phone", ""), agent_type,
                        result.get("call_status", "completed"), duration=duration,
                        pickup=True, completed=True, notes=result.get("notes", ""))
        _status["successful"] += 1
        return JSONResponse({"status": "ok"}, status_code=200)

    except Exception as e:
        logger.error(f"Error processing call-complete webhook: {e}")
        _status["failed"] += 1
        return JSONResponse({"status": "error", "detail": str(e)}, status_code=200)


@app.post("/webhook/call-failed")
async def call_failed(request: Request):
    """Bolna calls this when a call fails to connect (no answer, busy, etc.)."""
    payload = await request.json()
    logger.info(f"call-failed webhook received: {payload}")

    agent_type = payload.get("metadata", {}).get("type") or payload.get("agent_type", "order")
    pharmacy_name = payload.get("metadata", {}).get("pharmacy") or payload.get("pharmacy", "")
    reason = payload.get("reason", payload.get("status", "unknown"))
    pharmacy = _pharmacy_lookup(pharmacy_name)

    _status["total_calls"] += 1
    _status["pending"] += 1  # will be picked up by the retry queue on the next pilot run

    write_call_log(pharmacy_name, pharmacy.get("phone", ""), agent_type,
                    "no_answer", pickup=False, completed=False,
                    notes=f"Call failed: {reason}")

    logger.warning(f"Call failed for {pharmacy_name} ({agent_type}): {reason} — queued for retry")
    return JSONResponse({"status": "logged"}, status_code=200)


@app.get("/status")
async def status():
    """Today's running call summary."""
    return JSONResponse(_status)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("server:app", host="0.0.0.0", port=8000, reload=True)
