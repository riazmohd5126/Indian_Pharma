"""
scripts/generate_static_audio.py
One-time (per script-text-change) pre-render of the fixed M1 Hindi lines
into cached WAV files via Sarvam TTS, so the webhook can serve them
statically instead of calling Sarvam live on every call.

Needs a real SARVAM_API_KEY — this is part of the manual smoke test setup,
not something pytest runs.

Usage:
    python scripts/generate_static_audio.py
"""

import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import audio_cache_dir  # noqa: E402
from app.ivr_xml import SCRIPT_LINES, audio_file_name  # noqa: E402
from app.tts import synthesize_to_file  # noqa: E402

logging.basicConfig(level=logging.INFO)


def main():
    out_dir = audio_cache_dir()
    for key, text in SCRIPT_LINES:
        out_path = out_dir / audio_file_name(key)
        print(f"Synthesizing '{key}' -> {out_path}")
        synthesize_to_file(text, out_path)
    print(f"\nDone. {len(SCRIPT_LINES)} audio file(s) in {out_dir}")


if __name__ == "__main__":
    main()
