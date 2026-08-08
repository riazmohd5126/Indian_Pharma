"""
config.py — VOICE AGENT PILOT
Virtual MR (Order Agent) + Collection Agent for Universal Healthcare Pharma

Fill in your keys before making any live calls. Every secret can also be
set as an environment variable of the same name — that takes priority over
the placeholder below, so you never have to commit a real key here.
"""

import os

# ── 1. BOLNA.AI (voice + telephony) ─────────────────────────────────
# Sign up + get your key at: https://bolna.ai  (Dashboard → API Keys)
BOLNA_API_KEY = os.environ.get("BOLNA_API_KEY", "YOUR_BOLNA_API_KEY_HERE")
BOLNA_BASE_URL = os.environ.get("BOLNA_BASE_URL", "https://api.bolna.dev")

# ── 2. ANTHROPIC / CLAUDE (conversation brain) ──────────────────────
# Get your key at: https://console.anthropic.com
# Used two ways:
#   (a) plugged in as the LLM inside the Bolna agent config (the "brain"
#       that decides what Arun says next during the call)
#   (b) after the call, to turn the raw transcript into the structured
#       JSON that gets written to Google Sheets
ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "YOUR_ANTHROPIC_API_KEY_HERE")
CLAUDE_MODEL = os.environ.get("CLAUDE_MODEL", "claude-sonnet-5")

# ── 3. GOOGLE SHEETS ─────────────────────────────────────────────────
# Reuse the same service account + credentials file as the existing
# MR Field Report Pipeline (see ../config.py) if you want everything in
# one spreadsheet, or point this at a fresh sheet for the pilot.
GOOGLE_SHEET_ID = os.environ.get("GOOGLE_SHEET_ID", "YOUR_GOOGLE_SHEET_ID_HERE")
SERVICE_ACCOUNT_JSON = os.environ.get(
    "SERVICE_ACCOUNT_JSON",
    r"/Users/riazmohd/Downloads/mr_pipeline 2/google_credentials.json",
)

SHEET_ORDERS = "orders"
SHEET_COLLECTIONS = "collections"
SHEET_CALL_LOG = "call_log"
SHEET_PROMISE_TRACKER = "promise_tracker"

# ── 4. AGENT IDENTITY ────────────────────────────────────────────────
AGENT_NAME = "Arun"
COMPANY_NAME = "Universal Healthcare Pharma"
COMPANY_CITY = "Moradabad"

# Your own phone number, used by run_*_pilot.py --test instead of real
# pharmacy numbers. Indian 10-digit format, no country code needed for
# Bolna's Indian telephony.
TEST_PHONE_NUMBER = os.environ.get("TEST_PHONE_NUMBER", "YOUR_TEST_PHONE_NUMBER_HERE")

# ── 5. CALL SCHEDULE ──────────────────────────────────────────────────
ORDER_CALL_HOURS = (8, 12)        # Order Agent calls 8 AM – 12 PM
COLLECTION_CALL_HOURS = (14, 17)  # Collection Agent calls 2 PM – 5 PM

# ── 6. RETRY POLICY ───────────────────────────────────────────────────
MAX_RETRIES = 2
RETRY_DELAY_MINUTES = 120

# ── 7. COLLECTION ESCALATION LEVELS ───────────────────────────────────
# min_days is inclusive, max_days is exclusive (level_3 is open-ended).
COLLECTION_LEVELS = {
    "level_1": {"min_days": 7,  "max_days": 15,          "tone": "friendly"},
    "level_2": {"min_days": 15, "max_days": 30,          "tone": "firm"},
    "level_3": {"min_days": 30, "max_days": float("inf"), "tone": "warning"},
}

# Pharmacies below this many days overdue are not called at all.
COLLECTION_MIN_DAYS_OVERDUE = 7

# After this many broken promises, flag as a chronic defaulter.
CHRONIC_DEFAULTER_THRESHOLD = 3

# ── 8. DATA FILES ─────────────────────────────────────────────────────
DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
PHARMACIES_CSV = os.path.join(DATA_DIR, "pharmacies.csv")
PRODUCTS_CSV = os.path.join(DATA_DIR, "products.csv")
OUTSTANDING_CSV = os.path.join(DATA_DIR, "outstanding.csv")

# ── 9. VOICE CONFIG (passed to Bolna when creating each agent) ───────
VOICE_CONFIG = {
    "language": "hi",
    "gender": "male",
    "speed": "normal",
    # Per the architecture doc: Sarvam AI handles Hindi STT/TTS,
    # Exotel handles the actual outbound telephony, both wired up
    # inside your Bolna agent configuration in the Bolna dashboard.
    "stt_provider": "sarvam",
    "tts_provider": "sarvam",
    "telephony_provider": "exotel",
}
