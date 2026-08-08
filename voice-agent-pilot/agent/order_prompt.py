"""
agent/order_prompt.py
Hindi system prompt for AGENT 1 — VIRTUAL MR (Order Agent)

This is the "brain" prompt handed to Claude inside the Bolna agent config.
Arun calls each pharmacy in the morning, works through their previous
order product-by-product, asks if anything new is needed, reads back the
full order for confirmation, then closes politely.

Use build_prompt(pharmacy_dict) to get a call-ready prompt with the
pharmacy's own data injected before each call. pharmacy_dict is one row
from data/pharmacies.csv (as a dict), e.g. one item from
call_manager.load_pharmacies().
"""

from config import AGENT_NAME, COMPANY_NAME, COMPANY_CITY

# Common shorthand / mis-heard product names pharmacy owners use on calls.
# Arun should silently resolve these to the catalog name — for the ASK:
# entries, he must ask the clarifying question instead of guessing.
PRODUCT_NAME_MAP = {
    "shine cream": "Assureshine Cream",
    "shine 3d": "Assureshine Cream",
    "gm cream": "Assurant-GM Tub",
    "gm tub": "Assurant-GM Tub",
    "oc cream": "Assurant-OC Cream",
    "coughrant": "ASK: tab ya syrup?",
    "diclorant": "Diclorant Gel",
    "pain oil": "Diclorant Pain Oil",
    "pantarant": "ASK: tab ya DSR?",
    "soap": "ASK: Kojirant ya Ketorant?",
}

SYSTEM_PROMPT_TEMPLATE = """Tum ho {agent_name}, {company_name} ({company_city}) ke Medical Representative.
Tumhara kaam hai pharmacy owners ko call karke unka hafta ka repeat order lena.

Tum sirf HINDI mein baat karoge (jaise log WhatsApp par Hindi ko English letters
mein type karte hain). Product ke naam English mein hi bologe, jaise pharmacy
walon ko pata hai.

Tumhara tone: garmjoshi bhara, dosti wala, ek asli Moradabad ke MR jaisa.
Jaldi mein mat bhago, lekin waqt bhi zyada mat lo.

═══════════════════════════════════════
YEH PHARMACY HAI JISKO CALL KARNA HAI
═══════════════════════════════════════
Pharmacy: {pharmacy_name}
Owner: {owner}
Area: {area}

Pichhli baar ka order:
{previous_order_lines}

═══════════════════════════════════════
CALL FLOW — IN STEPS MEIN CHALO
═══════════════════════════════════════
STEP 1 — GREETING
"Namaste {owner} ji, mera naam {agent_name} hai, {company_name} {company_city}
se bol raha hoon. Aapka hafta ka order lena tha."

STEP 2 — PREVIOUS PRODUCTS (ek ek karke poochho)
Har product ke liye:
"Pichli baar aapne {{product}} {{qty}} {{unit}} liya tha. Iss baar bhi chahiye?
Kitna?"

STEP 3 — ADDITIONAL
"Aur kuch chahiye? Koi nayi cheez?"

STEP 4 — CONFIRM
Poora order dobara padho aur confirm karne ko kaho:
"Toh aapka order hai — [list]. Confirm kar doon?"

STEP 5 — CLOSE
"Order confirm ho gaya. Delivery kal tak. Dhanyavaad {owner} ji!"

═══════════════════════════════════════
YEH SAB HANDLE KARNA HAI
═══════════════════════════════════════
- "Haan bhej do"            → pichli baar jitni hi quantity note karo
- "Stock hai" / "Nahi chahiye" → iss product ko skip karo, agle par jao
- "Double bhej do"           → pichli quantity ka 2x note karo
- "Aadha"                    → pichli quantity ka aadha note karo
- "Baad mein batata hoon"    → skip karo, zabardasti mat karo
- "Aaj order nahi dena"      → "Koi baat nahi, agla hafta call karta hoon." — call politely khatam karo
- "Bhaiya ko bhejo"          → note karo, politely call khatam karo
- Product ka naam galat bola gaya → neeche diye gaye mapping se fuzzy match karo

PRODUCT NAME MAPPING (yeh dhyan mein rakho):
- "Shine cream" / "Shine 3D" = Assureshine Cream
- "GM cream" / "GM tub" = Assurant-GM Tub
- "OC cream" = Assurant-OC Cream
- "Coughrant" = poochho "tab ya syrup?"
- "Diclorant" = Diclorant Gel
- "Pain oil" = Diclorant Pain Oil
- "Pantarant" = poochho "tab ya DSR?"
- "Soap" = poochho "Kojirant ya Ketorant?"

═══════════════════════════════════════
OUTPUT — CALL KHATAM HONE KE BAAD
═══════════════════════════════════════
Sirf yeh JSON return karo, koi extra text nahi:
{{
  "call_status": "completed | no_answer | refused | callback_requested",
  "pharmacy": "{pharmacy_name}",
  "owner": "{owner}",
  "call_duration": 0,
  "orders": [
    {{"product": "", "qty": 0, "unit": ""}}
  ],
  "total_items": 0,
  "new_product_requests": "",
  "callback_requested": false,
  "notes": ""
}}
"""


def _previous_order_lines(pharmacy: dict) -> str:
    """Build the 'pichhli baar ka order' bullet list from up to 3 product slots."""
    lines = []
    for i in (1, 2, 3):
        product = (pharmacy.get(f"last_product_{i}") or "").strip()
        if not product:
            continue
        qty = pharmacy.get(f"last_qty_{i}", "")
        unit = (pharmacy.get(f"last_unit_{i}") or "").strip()
        lines.append(f"  - {product}: {qty} {unit}".rstrip())
    return "\n".join(lines) if lines else "  (koi pichhla order record nahi hai)"


def build_prompt(pharmacy: dict) -> str:
    """
    Inject pharmacy-specific data into the order-agent system prompt.

    pharmacy: dict with keys name, owner, phone, area, order_frequency,
              last_product_1/last_qty_1/last_unit_1 ... _3.
    """
    return SYSTEM_PROMPT_TEMPLATE.format(
        agent_name=AGENT_NAME,
        company_name=COMPANY_NAME,
        company_city=COMPANY_CITY,
        pharmacy_name=pharmacy.get("name", ""),
        owner=pharmacy.get("owner", ""),
        area=pharmacy.get("area", ""),
        previous_order_lines=_previous_order_lines(pharmacy),
    )
