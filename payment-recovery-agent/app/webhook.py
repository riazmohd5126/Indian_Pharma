"""
app/webhook.py
FastAPI app serving Plivo's answer-URL and status-callback for M1.
Outbound-initiated calls only — this server never places a call itself,
it only responds to Plivo fetching the answer URL after `telephony.place_call`
already dialed out.

Run locally:
    uvicorn app.webhook:app --host 0.0.0.0 --port 8000

Plivo needs to reach this publicly (tunnel it with ngrok in dev) — set
PUBLIC_BASE_URL to that tunnel URL and point Plivo's answer_url at
{PUBLIC_BASE_URL}/ivr/answer. Static audio is served from /audio/{file}.
"""

import logging
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import Response, FileResponse

from app import db, ivr_xml
from app.config import database_path, audio_cache_dir, public_base_url

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("webhook")

app = FastAPI(title="Payment Recovery Agent — Telephony Webhook (M1)")


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.api_route("/ivr/answer", methods=["GET", "POST"])
async def ivr_answer():
    """Plivo fetches this right after the call connects. M1's script is
    fixed (no personalization yet), so the XML is the same for every call."""
    xml = ivr_xml.build_answer_xml(f"{public_base_url()}/audio")
    return Response(content=xml, media_type="text/xml")


@app.get("/audio/{filename}")
async def audio(filename: str):
    path = audio_cache_dir() / filename
    if not path.exists():
        return Response(
            content="Audio not generated yet — run scripts/generate_static_audio.py first.",
            status_code=404,
        )
    return FileResponse(path, media_type="audio/wav")


@app.post("/ivr/status")
async def ivr_status(request: Request):
    """Plivo's call-status callback — logs the final outcome against the
    `calls` row created when the call was placed."""
    form = await request.form()
    call_uuid = form.get("CallUUID") or form.get("RequestUUID")
    call_status = (form.get("CallStatus") or "").lower()

    status_map = {
        "completed": "completed",
        "no-answer": "no-answer",
        "busy": "busy",
        "failed": "failed",
        "in-progress": "answered",
    }
    mapped_status = status_map.get(call_status)

    if call_uuid and mapped_status:
        conn = db.get_connection(database_path())
        try:
            db.update_call_status(conn, call_uuid, mapped_status, ended=mapped_status != "answered")
            logger.info(f"Call {call_uuid} -> {mapped_status}")
        finally:
            conn.close()
    else:
        logger.warning(f"Unrecognized status callback: {dict(form)}")

    return Response(status_code=200)
