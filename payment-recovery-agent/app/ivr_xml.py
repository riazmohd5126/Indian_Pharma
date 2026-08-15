"""
app/ivr_xml.py
Builds the Plivo XML returned from the answer-URL webhook. Pure functions,
no network calls — fully unit-testable without mocking anything.

SCRIPT_LINES is the ordered list of (audio_key, hindi_text) pairs for the
current milestone's fixed script. Position 0 MUST be the disclosure line —
tests/test_ivr_xml.py asserts this mechanically so hard rule 2 (disclosure
first, every call, no exceptions) can't silently regress.
"""

from xml.sax.saxutils import escape

from scripts import hindi_lines

SCRIPT_LINES = [
    ("disclosure", hindi_lines.DISCLOSURE),
    ("reminder", hindi_lines.PAYMENT_REMINDER_GENERIC),
]

assert SCRIPT_LINES[0] == ("disclosure", hindi_lines.DISCLOSURE), (
    "Hard rule 2: the disclosure line must be first in SCRIPT_LINES. "
    "Do not reorder this list."
)


def audio_file_name(audio_key: str) -> str:
    return f"{audio_key}.wav"


def build_answer_xml(audio_base_url: str) -> str:
    """
    audio_base_url: where the pre-rendered Sarvam TTS WAV files for this
    script are served from (e.g. f"{PUBLIC_BASE_URL}/audio"). Plivo fetches
    each <Play> URL in order, then we hang up — M1 is playback-only, no
    listening (that starts at M2).
    """
    audio_base_url = audio_base_url.rstrip("/")
    plays = "".join(
        f"<Play>{escape(audio_base_url)}/{audio_file_name(key)}</Play>"
        for key, _ in SCRIPT_LINES
    )
    return f"<Response>{plays}<Hangup/></Response>"
