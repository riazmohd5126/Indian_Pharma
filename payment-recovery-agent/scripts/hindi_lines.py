"""
scripts/hindi_lines.py
Every Hindi word the agent ever speaks lives here — nowhere else. This file
must stay reviewable by a non-programmer (the business owner, not just a
developer): plain constants, plain strings, no business logic.

DISCLOSURE is legally load-bearing (see CLAUDE.md hard rule 2): it must be
the first line spoken on every single call, unedited, unshortened, not
moved later in the script. app/ivr_xml.py enforces this mechanically —
don't rely on convention alone.
"""

# ── M1 — telephony proof ──────────────────────────────────────────────
# Fixed script for every M1 call: no personalization, no branching yet.

DISCLOSURE = (
    "Namaste. Yeh ek automated call hai, Universal Healthcare Pharma ki "
    "taraf se, payment ke silsile mein."
)
# ("Hello. This is an automated call, from Universal Healthcare Pharma,
#   regarding a payment.")

PAYMENT_REMINDER_GENERIC = (
    "Aapka kuch payment humari taraf pending hai. Kripya jald se jald clear "
    "karne ki koshish karein. Dhanyavaad, Namaste."
)
# ("Some payment to us is pending from your side. Please try to clear it as
#   soon as possible. Thank you, goodbye.")

# ── Reserved for later milestones — do not wire up ahead of the plan ──
# (M3 will replace PAYMENT_REMINDER_GENERIC with an amount/days-aware line
# built from data, and add the intent-driven branch lines here.)
