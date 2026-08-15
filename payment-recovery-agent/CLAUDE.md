# Hindi Payment-Recovery Voice Agent

Automated Hindi phone calls to pharmacies about outstanding payments, for Universal
Healthcare Pharma (pharma distribution, India). Read `SPEC.md` for full context and the
milestone plan before starting work.

## Current milestone

**M1 — telephony proof.** See `SPEC.md` § Milestones. Do not build ahead of the current
milestone. Ask before starting the next one.

## Hard rules

1. **Never build past the current milestone.** Each one has an acceptance test. Get it
   passing, stop, report.
2. **Every call must disclose it is automated in the first sentence.** This is a legal
   requirement in India and non-negotiable. Do not remove it, shorten it, or move it later
   in the script for "better engagement."
3. **The agent never negotiates, never offers discounts, never argues about an
   amount.** Disputed amount, angry caller, or anything outside the happy path → mark for
   human callback and end politely.
4. **Never expose the office SQL Server to the internet.** The Marg connector pushes
   outbound over HTTPS only. No inbound connections, no port forwarding, no tunnels into
   the office network.
5. **Never commit credentials.** Everything via env vars, `.env` gitignored. Real pharmacy
   names and phone numbers never go in the repo or test fixtures — use invented ones.
6. **Suppression list is checked before every single call.** One complaint means that shop
   is never auto-called again. No exceptions, no overrides.

## Conventions

- Python 3.11+. `uv` for dependency management if available, else `pip` +
  `requirements.txt`.
- All Hindi strings live in `scripts/hindi_lines.py`. Never inline Hindi in business logic —
  it needs to be reviewable by a non-programmer.
- All money in paise as integers. Never float.
- All phone numbers stored E.164. Normalise on ingest, never on use.
- Log every call outcome to SQLite for the pilot. Postgres later, not now.
- Timestamps in IST (`Asia/Kolkata`) — the business runs in India even though the
  developer is in the US.

## Conversation design

The call is a **state machine**, not an open-ended LLM chat. Fixed states, fixed lines. The
LLM is used only to classify the caller's reply into one of a closed set of intents. Never
let the LLM generate free-form speech to the caller.

Max 3 caller turns. If unresolved by turn 3, hand off and hang up.

## What not to do without asking

- Adding multi-tenancy, billing, dashboards, or auth. Not in scope. This is a single-tenant
  pilot for one business.
- Swapping providers (Plivo, Sarvam). These were chosen for specific reasons documented in
  `SPEC.md`.
- Adding retries that could call the same shop more than twice in a day.
- Any dependency on the developer's US location. It is a temporary development
  convenience, not part of the design.

## Testing

Every milestone needs a test that runs without placing a real call. Mock the Plivo client.
Audio pipeline tests use recorded WAV fixtures in `tests/fixtures/`, not live calls. A real
call is a manual smoke test, not a substitute for a test.
