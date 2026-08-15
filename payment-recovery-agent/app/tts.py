"""
app/tts.py
Thin wrapper around Sarvam AI's text-to-speech API (https://docs.sarvam.ai).
Hindi only, per CLAUDE.md — Sarvam was chosen specifically for Indian-
language quality, do not swap it for another provider without asking.

NOTE ON ENDPOINT: this follows Sarvam's documented REST convention
(POST https://api.sarvam.ai/text-to-speech, header api-subscription-key,
response contains base64-encoded WAV audio in `audios[0]`) as of this
writing. If you get a 404/shape-mismatch once a real SARVAM_API_KEY is
available, check https://docs.sarvam.ai and adjust `_synthesize_bytes`
below — everything else in the app only depends on synthesize_to_file's
signature, not on Sarvam's wire format.
"""

import base64
import logging
from pathlib import Path

import requests

from app.config import sarvam_api_key

logger = logging.getLogger("tts")

SARVAM_TTS_URL = "https://api.sarvam.ai/text-to-speech"
DEFAULT_TIMEOUT = 30


class TTSError(Exception):
    pass


def _synthesize_bytes(text: str, language_code: str = "hi-IN") -> bytes:
    payload = {
        "inputs": [text],
        "target_language_code": language_code,
        "speaker": "meera",   # a Sarvam Hindi voice; swap in config later if needed
        "pitch": 0,
        "pace": 1.0,
        "loudness": 1.0,
        "speech_sample_rate": 8000,  # matches Plivo's telephony audio rate
        "enable_preprocessing": True,
        "model": "bulbul:v1",
    }
    headers = {"api-subscription-key": sarvam_api_key(), "Content-Type": "application/json"}
    try:
        resp = requests.post(SARVAM_TTS_URL, json=payload, headers=headers, timeout=DEFAULT_TIMEOUT)
    except requests.exceptions.Timeout:
        raise TTSError("Sarvam TTS request timed out")
    except requests.exceptions.ConnectionError as e:
        raise TTSError(f"Sarvam TTS connection failed: {e}")

    if not resp.ok:
        raise TTSError(f"Sarvam TTS error {resp.status_code}: {resp.text[:300]}")

    data = resp.json()
    audios = data.get("audios") or []
    if not audios:
        raise TTSError(f"Sarvam TTS response had no audio: {data}")
    return base64.b64decode(audios[0])


def synthesize_to_file(text: str, out_path: Path, language_code: str = "hi-IN") -> Path:
    """Generate Hindi speech for `text` and write it to `out_path` (WAV)."""
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    audio_bytes = _synthesize_bytes(text, language_code=language_code)
    out_path.write_bytes(audio_bytes)
    logger.info(f"Synthesized {len(text)} chars of Hindi -> {out_path}")
    return out_path
