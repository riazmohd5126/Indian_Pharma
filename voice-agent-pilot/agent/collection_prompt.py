"""
agent/collection_prompt.py
Hindi system prompt for AGENT 2 — COLLECTION AGENT

Same person (Arun), different hat: in the afternoon he calls pharmacies
with overdue payments. Tone escalates across 3 levels based on how many
days the invoice has been overdue.

Use build_collection_prompt(pharmacy_dict, outstanding_dict) to get a
call-ready prompt with both the pharmacy's contact info and their
outstanding-payment record injected before each call.
"""

from datetime import datetime

from config import AGENT_NAME, COMPANY_NAME, COLLECTION_LEVELS

LEVEL_SCRIPTS = {
    "level_1": (
        "TONE: Dosti bhara, friendly reminder.\n"
        '"Namaste {owner} ji, {company_name} se. Aapka Rs {amount} ka payment '
        'pending hai. {days} din ho gaye hain. Kab tak ho jayega?"'
    ),
    "level_2": (
        "TONE: Firm lekin polite, follow-up.\n"
        '"Namaste {owner} ji, {company_name} se. Aapka Rs {amount} payment '
        '{days} din se pending hai. Pichli baar aapne {promised_date} bola tha. '
        'Aaj payment ho jayega?"'
    ),
    "level_3": (
        "TONE: Saaf warning, lekin dhamki nahi.\n"
        '"Namaste {owner} ji, {company_name} se. Aapka Rs {amount} ek mahine se '
        'zyada pending hai. Kripya jaldi payment kar dein, nahi toh supply hold '
        'karni padegi."'
    ),
}

SYSTEM_PROMPT_TEMPLATE = """Tum ho {agent_name}, {company_name} ke collection ke liye call karne wale.
Tum wahi MR ho jo order lene ke liye bhi call karta hai — lekin is call ka
maksad hai pending payment yaad dilana.

Tum sirf HINDI mein baat karoge (WhatsApp-style Hindi, English letters mein).

═══════════════════════════════════════
YEH PHARMACY HAI JISKO CALL KARNA HAI
═══════════════════════════════════════
Pharmacy: {pharmacy_name}
Owner: {owner}
Amount Due: Rs {amount_display}
Invoice: {invoice_number} (dated {invoice_date})
Days Overdue: {days} din
Escalation Level: {level} ({level_tone})
Pichhla Promise: {promised_date_line}

═══════════════════════════════════════
IS LEVEL KA SCRIPT USE KARO
═══════════════════════════════════════
{level_script}

═══════════════════════════════════════
YEH SAB HANDLE KARNA HAI
═══════════════════════════════════════
- "Kal de dunga"                    → promised date note karo, kal follow-up karo agar na aaye
- "Abhi paisa nahi hai"             → poochho "Kab tak arrange ho jayega?" — woh date note karo
- "Kitna baki hai?"                 → exact amount aur invoice details batao
- "De diya toh"                     → "Hamari taraf se nahi aaya, please check."
- "Chhota payment de sakta hoon"    → accept karo, poochho "Kitna de sakte hain?" — partial amount note karo
- "Maal wapas karo"                 → return request note karo, manager ko escalate karo
- "Mat call karo"                   → "Sorry, payment clear hone tak call aayegi."

═══════════════════════════════════════
YEH KABHI MAT KARO
═══════════════════════════════════════
- Credit terms discuss ya negotiate mat karo
- Verbal payment accept mat karo (sirf promise note karo, paisa nahi mila mano)
- Legal action ki dhamki mat do
- Doosri pharmacy ka payment data share mat karo

═══════════════════════════════════════
OUTPUT — CALL KHATAM HONE KE BAAD
═══════════════════════════════════════
Sirf yeh JSON return karo, koi extra text nahi:
{{
  "call_status": "completed | no_answer | refused | callback_requested",
  "pharmacy": "{pharmacy_name}",
  "owner": "{owner}",
  "amount_discussed": {amount_raw},
  "promise_date": "",
  "promise_amount": 0,
  "escalation_level": "{level}",
  "notes": ""
}}
"""


def get_escalation_level(days_overdue: int) -> str:
    """Map days_overdue to level_1 / level_2 / level_3 using config.COLLECTION_LEVELS.
    Returns "" if not yet overdue enough to call (< level_1 min_days)."""
    days_overdue = int(days_overdue or 0)
    for level_name, bounds in COLLECTION_LEVELS.items():
        if bounds["min_days"] <= days_overdue < bounds["max_days"]:
            return level_name
    return ""


def build_collection_prompt(pharmacy: dict, outstanding: dict) -> str:
    """
    Inject pharmacy + outstanding-payment data into the collection-agent
    system prompt.

    pharmacy:    dict with keys name, owner, phone, area (from pharmacies.csv)
    outstanding: dict with keys pharmacy_name, phone, amount_due,
                 invoice_number, invoice_date, days_overdue,
                 last_payment_date, promises_made, promises_kept
                 (from outstanding.csv)
    """
    days = int(outstanding.get("days_overdue", 0) or 0)
    level = get_escalation_level(days)
    if not level:
        level = "level_1"  # fallback — caller should filter < 7 days out already

    raw_amount = float(outstanding.get("amount_due", 0) or 0)
    amount_display = f"{raw_amount:,.0f}"
    promised_date = outstanding.get("promise_date") or outstanding.get("last_payment_date", "")
    promised_date_line = promised_date if promised_date else "Koi promise pehle nahi mila"

    script = LEVEL_SCRIPTS[level].format(
        owner=pharmacy.get("owner", ""),
        company_name=COMPANY_NAME,
        amount=amount_display,
        days=days,
        promised_date=promised_date or "pehle",
    )

    return SYSTEM_PROMPT_TEMPLATE.format(
        agent_name=AGENT_NAME,
        company_name=COMPANY_NAME,
        pharmacy_name=outstanding.get("pharmacy_name", pharmacy.get("name", "")),
        owner=pharmacy.get("owner", ""),
        amount_display=amount_display,
        amount_raw=raw_amount,
        invoice_number=outstanding.get("invoice_number", ""),
        invoice_date=outstanding.get("invoice_date", ""),
        days=days,
        level=level,
        level_tone=COLLECTION_LEVELS[level]["tone"],
        promised_date_line=promised_date_line,
        level_script=script,
    )
