# Hindi Payment-Recovery Voice Agent

Automated Hindi phone calls to pharmacies about outstanding payments, for
Universal Healthcare Pharma. **Read `CLAUDE.md` and `SPEC.md` first** — this
project is built milestone-by-milestone under a strict set of hard rules
(legal disclosure, no negotiation, suppression list, no real data in the
repo). Do not skip them.

Currently at **M1 — telephony proof**: prove the dial-out + Hindi audio
playback pipeline works end to end, with every call outcome logged. See
`SPEC.md` § Milestones for what's in scope and what isn't yet.

This is a separate project from `../voice-agent-pilot/` — different
providers (Plivo + Sarvam directly, not Bolna), different architecture
(fixed state machine, not free-form LLM chat), different storage (SQLite,
not Sheets). See `SPEC.md` § Context for why.

## Setup

```bash
cd payment-recovery-agent

# with uv (preferred, if installed)
uv sync
uv run pytest

# or with pip
pip install -r requirements.txt
pytest
```

Copy `.env.example` to `.env` and fill in real values — never commit `.env`
(it's gitignored) and never put real pharmacy names/numbers anywhere in
this repo, including test fixtures (`CLAUDE.md` hard rule 5).

## Running the tests (no real call, no real credentials needed)

```bash
pytest tests/ -v
```

All M1 tests mock the Plivo client or exercise pure functions — this is
what "M1 acceptance test" means in `SPEC.md`. A green `pytest` run is the
milestone being done; it does not require any API key.

## Manual smoke test (needs real keys — this is not a test substitute)

1. Fill in `.env`: `PLIVO_*`, `SARVAM_API_KEY`, `PUBLIC_BASE_URL` (tunnel
   your local machine with `ngrok http 8000` and use its `https://` URL).
2. Pre-render the fixed M1 Hindi audio once:
   ```bash
   python scripts/generate_static_audio.py
   ```
3. Start the webhook server:
   ```bash
   uvicorn app.webhook:app --host 0.0.0.0 --port 8000
   ```
4. In another terminal, place one real call to your own phone:
   ```bash
   python -m app.call_runner --pharmacy "Your Own Test" --phone "+91YOUROWNNUMBER"
   ```
5. Confirm: the automated-call disclosure is the very first thing you
   hear, in Hindi, then the reminder line, then the call ends cleanly.
   Check `payment_recovery.db` (`calls` table) for the logged outcome.

## Project layout

```
payment-recovery-agent/
├── CLAUDE.md              # governing rules — read this first
├── SPEC.md                # context + full milestone plan
├── scripts/
│   ├── hindi_lines.py      # every Hindi word the agent speaks — nothing inlined elsewhere
│   └── generate_static_audio.py
├── app/
│   ├── config.py            # env-var-only config, nothing hardcoded
│   ├── time_utils.py         # IST timestamps
│   ├── phone.py               # E.164 normalisation
│   ├── db.py                   # SQLite: calls, suppression_list
│   ├── tts.py                   # Sarvam TTS wrapper
│   ├── telephony.py              # Plivo wrapper (injectable client for tests)
│   ├── ivr_xml.py                  # Plivo XML builder — enforces disclosure-first
│   ├── webhook.py                   # FastAPI: Plivo answer/status callbacks
│   └── call_runner.py                # orchestrates one call end to end
├── tests/                             # all mocked/fixture-based, no real calls
└── data/sample_pharmacies.csv          # invented test data only
```

## What's next

M2 (listen + classify caller intent) is **not started** — per `CLAUDE.md`
hard rule 1, do not build it without explicit go-ahead once M1 is reviewed.
