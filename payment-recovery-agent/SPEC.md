# SPEC — Hindi Payment-Recovery Voice Agent

## Context

Universal Healthcare Pharma (Moradabad) distributes Assurant Lifesciences products to
pharmacies across the region. A human collections caller currently phones pharmacies with
overdue invoices to remind them and note payment promises. This project automates that one
call type — **only** payment recovery, not order-taking — with a Hindi-speaking phone
agent.

This is a separate, stricter build from `../voice-agent-pilot/` (which pairs an order-taking
agent with a collections agent on Bolna + free-form LLM prompts). That approach is not
being extended here: this project uses different providers (Plivo + Sarvam directly, not
Bolna), a different conversation architecture (fixed state machine, not open-ended LLM
chat), and different storage (SQLite, not Google Sheets), per `CLAUDE.md`. The two projects
are independent; `voice-agent-pilot/` is untouched.

## Non-goals (do not build without asking first — see `CLAUDE.md`)

- Order-taking / Virtual MR agent — out of scope for this project entirely.
- Multi-tenancy, billing, dashboards, auth.
- Negotiating amounts, offering discounts, or any free-form persuasion.
- Retrying a shop more than twice in one day.
- Anything that requires inbound access to the office's Marg SQL Server.

## Architecture

```
┌─────────────────┐   outbound HTTPS only    ┌──────────────────────┐
│ Office SQL Server │ ───────────────────────▶ │  Marg connector      │  (M4)
│ (Marg ERP)         │   (push, scheduled)      │  reads outstanding,  │
└─────────────────┘                            │  posts to app         │
                                                └──────────┬───────────┘
                                                            │
                                                            ▼
                                        ┌───────────────────────────────┐
                                        │ SQLite (pilot storage)          │
                                        │  calls, suppression_list,       │
                                        │  promises, outstanding           │
                                        └───────────────┬─────────────────┘
                                                          │
                                                          ▼
                                   ┌─────────────────────────────────────┐
                                   │ call_runner (state machine)           │
                                   │  - suppression + daily-cap check      │
                                   │  - fixed Hindi script (hindi_lines.py)│
                                   │  - Claude: reply → closed intent only │
                                   │  - max 3 caller turns → resolve       │
                                   └───────────┬───────────────┬──────────┘
                                                │               │
                                       Plivo (telephony)   Sarvam (Hindi STT/TTS)
```

- **Telephony: Plivo.** Outbound calls only. An answer-URL webhook (FastAPI) returns Plivo
  XML telling Plivo what to play/record next.
- **STT/TTS: Sarvam AI.** Hindi in and out. TTS output for the fixed script lines is
  generated once and cached (the script text doesn't change per-call in M1–M3, only the
  amount/date values interpolated into it do).
- **LLM: Claude.** Used exclusively as a closed-set classifier (`app/intents.py`, from M2) —
  given the caller's transcribed reply, return one of a fixed enum. It never writes what
  gets spoken.
- **Storage: SQLite** at a path from `DATABASE_PATH`. Tables: `calls`, `suppression_list`,
  `promises`, `outstanding` (outstanding arrives via the Marg connector in M4; a CSV loader
  substitutes for it before then).
- **Marg connector:** a small process that runs *inside* the office network, reads
  outstanding-payment rows from the Marg SQL Server, and pushes them outbound over HTTPS to
  the app's ingest endpoint on a schedule. It never accepts inbound connections and the app
  never dials into the office network.

## Conventions (see `CLAUDE.md` for the authoritative list)

Money in paise (int), phone numbers in E.164, timestamps in IST, all Hindi copy centralized
in `scripts/hindi_lines.py`, no real pharmacy data in the repo.

## Milestones

Each milestone has one acceptance test that runs with a **mocked Plivo client** (or WAV
fixtures) — no real call required to consider the milestone done. A real call is a manual
smoke test on top, not a substitute.

### M1 — Telephony proof *(current)*

Prove the dial-out + Hindi audio playback pipeline works, with call outcomes logged. No
listening, no branching, no personalization yet — one fixed script for every call.

- `app/telephony.py`: thin Plivo REST wrapper — `place_call(to_e164, answer_url) -> call_uuid`,
  with timeout/invalid-number/rate-limit handling.
- `app/ivr_xml.py`: pure function building the Plivo XML response — play the disclosure +
  a short reminder line, then hang up. No network calls, fully unit-testable.
- `scripts/hindi_lines.py`: `DISCLOSURE` constant (automated-call disclosure, must be the
  first line of any script) + a generic `PAYMENT_REMINDER_GENERIC` line for M1.
- `app/webhook.py`: FastAPI app serving the Plivo answer-URL and a status-callback route
  that logs the final call outcome.
- `app/db.py`: SQLite schema + `log_call(...)`, `is_suppressed(phone_e164) -> bool`.
- `app/call_runner.py`: orchestrates one call — checks suppression first (hard rule 6, not
  milestone-gated), places the call, logs the initial `calls` row.
- `app/tts.py`: Sarvam TTS wrapper, plus `scripts/generate_static_audio.py` to pre-render
  the fixed M1 script once into a cached audio file the webhook serves.

**Acceptance test:** `pytest tests/` green —
1. `test_ivr_xml.py` — the generated Plivo XML's first spoken element is exactly
   `hindi_lines.DISCLOSURE` (enforces hard rule 2 mechanically, not just by convention).
2. `test_telephony.py` — mocked Plivo client: `place_call` sends the right `to`/`from`/
   `answer_url`, handles a rejected/invalid number without raising past the caller, and a
   timeout is caught and surfaced as a typed error.
3. `test_db.py` — a logged call round-trips correctly; a suppressed number is refused by
   `call_runner` before `telephony.place_call` is ever invoked (asserted via a mock that
   raises if called).
4. Manual smoke test (not part of `pytest`, needs real `PLIVO_*`/`SARVAM_API_KEY`): one real
   call to the developer's own phone, confirms the disclosure line is audibly first and in
   Hindi, then the call ends cleanly.

**Stop here.** Do not start M2 without explicit go-ahead.

### M2 — Listen & classify *(not started)*

Capture the caller's spoken reply (Plivo recording/streaming), transcribe via Sarvam STT,
classify into a closed intent enum via Claude — still single-turn, no state-machine
branching yet. Fixture-based tests over recorded WAV files in `tests/fixtures/`.

### M3 — Full state machine *(not started)*

Wire the fixed conversation states end-to-end: disclosure → amount reminder (paise →
rupees for speech) → ask intent → up to 3 caller turns → resolve to exactly one of
`promise_captured(date)`, `human_callback`, or `hangup`. Suppression check and max-2-calls/
day guard enforced on every attempt, not just the first.

### M4 — Marg connector *(not started)*

Outbound-only HTTPS push from inside the office network into `outstanding`. No inbound
listener. Test against a mocked SQL Server result set, asserting only outbound requests are
made.

### M5 — Pilot run *(not started)*

Real calls to a small, consented pharmacy list. Every `human_callback` and disputed-amount
outcome gets human review before any follow-up action. Refine copy/thresholds from results.
Dashboards/reporting stay out of scope unless asked for explicitly at this point.

## Data model (SQLite, M1)

```sql
CREATE TABLE calls (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    call_uuid       TEXT,
    pharmacy_name   TEXT NOT NULL,
    phone_e164      TEXT NOT NULL,
    status          TEXT NOT NULL,   -- initiated | answered | no-answer | busy | failed | completed
    initiated_at_ist TEXT NOT NULL,
    ended_at_ist    TEXT,
    notes           TEXT
);

CREATE TABLE suppression_list (
    phone_e164  TEXT PRIMARY KEY,
    reason      TEXT,
    added_at_ist TEXT NOT NULL
);
```

`promises` and `outstanding` are added in M3/M4 when the data they hold first exists.

## Testing strategy

- Mock the Plivo client in every test that would otherwise place a call.
- Audio/STT tests (M2+) use recorded WAV fixtures checked into `tests/fixtures/`, never live
  microphone/call audio.
- No test may read real credentials — tests run with dummy env values.
- No real pharmacy names or phone numbers anywhere in the repo, including fixtures — `data/`
  and `tests/fixtures/` use invented ones only.
