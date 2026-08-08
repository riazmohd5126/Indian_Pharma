# Voice Agent Pilot — Virtual MR + Collection Agent

AI voice agents that **call pharmacies directly** in Hindi: Agent 1 takes
repeat orders in the morning, Agent 2 chases overdue payments in the
afternoon. Built for Universal Healthcare Pharma (Moradabad) per the
architecture in `Virtual_MR_Architecture.pdf`.

This is a separate pilot from the existing MR Field Report Pipeline in the
repo root (`../main.py`) — that pipeline digitizes photos/text MRs already
collected; this project has the AI place the phone calls itself.

---

## What's here

```
voice-agent-pilot/
├── config.py                  # API keys, schedule, escalation levels
├── data/
│   ├── pharmacies.csv         # 5 sample pharmacies + their last order
│   ├── products.csv           # 49 Assurant Lifesciences products
│   └── outstanding.csv        # Sample overdue payments
├── agent/
│   ├── order_prompt.py        # Hindi prompt + build_prompt() for Agent 1
│   ├── collection_prompt.py   # Hindi prompt + build_collection_prompt() for Agent 2
│   ├── bolna_client.py        # Bolna.ai REST API wrapper
│   └── call_manager.py        # Call list building, retries, transcript parsing
├── server.py                  # FastAPI webhooks for Bolna call-complete/call-failed
├── sheets_writer.py           # Writes orders/collections/call_log/promise_tracker tabs
├── run_order_pilot.py         # CLI: run Agent 1 against pharmacies.csv
├── run_collection_pilot.py    # CLI: run Agent 2 against outstanding.csv
└── requirements.txt
```

The sample data in `data/` is the exact test set from the build prompt —
enough to `--dry-run` immediately. Swap in a real MARG export when you're
ready to call real pharmacies.

---

## Setup

```bash
cd voice-agent-pilot
pip install -r requirements.txt
```

Fill in `config.py` (or set the equivalent environment variables so you
never commit real secrets):

| Setting | Where to get it |
|---|---|
| `BOLNA_API_KEY` | bolna.ai → Dashboard → API Keys (free tier for testing) |
| `ANTHROPIC_API_KEY` | console.anthropic.com |
| `GOOGLE_SHEET_ID` | URL of your Google Sheet |
| `SERVICE_ACCOUNT_JSON` | Same service account JSON as the MR Pipeline works — reuse it, or create a fresh one and share the Sheet with its `client_email` as Editor |
| `TEST_PHONE_NUMBER` | Your own 10-digit number, used by `--test` |

---

## Try it before any keys exist

```bash
python run_order_pilot.py --dry-run
python run_collection_pilot.py --dry-run
```

This prints the exact Hindi prompt that would be sent to Bolna for every
pharmacy, with no API calls and nothing written to Sheets — good for
sanity-checking the call flow and product-name mapping.

## Once keys are in

```bash
# Test calls to your own phone first
python run_order_pilot.py --test
python run_collection_pilot.py --test

# Real calls
python run_order_pilot.py
python run_collection_pilot.py

# One pharmacy only
python run_order_pilot.py --pharmacy "Ashish Medical"
```

Start the webhook server (needed if you configure Bolna to call back
asynchronously rather than being polled by `wait_for_completion`):

```bash
uvicorn server:app --host 0.0.0.0 --port 8000
# tunnel it for Bolna to reach, e.g.: ngrok http 8000
```

`GET /status` returns today's running call summary.

---

## Escalation levels (Collection Agent)

| Level | Days overdue | Tone |
|---|---|---|
| 1 | 7–15 | Friendly reminder |
| 2 | 15–30 | Firm follow-up |
| 3 | 30+ | Escalation warning |

Pharmacies under 7 days overdue are never called. Promises are logged to
the `promise_tracker` tab; when a promise is broken, re-running the
collection pilot naturally escalates the pharmacy to the next level based
on `days_overdue` growing past the next threshold.

---

## Known gaps / assumptions to verify before going live

- **Bolna endpoint paths** in `agent/bolna_client.py` follow Bolna's
  documented REST conventions but Bolna's API has changed before — check
  https://docs.bolna.ai and adjust the endpoint strings if you get 404s.
- **`build_morning_call_list()`** currently returns every pharmacy in
  `pharmacies.csv` on every run — it doesn't yet track "last called on"
  dates to actually honor weekly vs biweekly `order_frequency`. Fine for a
  5-pharmacy pilot; needs a call-history store before scaling.
- Real MARG integration (auto-sync outstanding + order history) is out of
  scope for this pilot, per the architecture doc — CSV export only for now.
