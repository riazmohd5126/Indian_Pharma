"""
app/phone.py
Phone numbers are stored E.164, normalised on ingest, never on use — see
CLAUDE.md § Conventions. This module is the single place that normalisation
happens.
"""

import re

INDIA_COUNTRY_CODE = "91"


class InvalidPhoneNumberError(ValueError):
    pass


def normalize_to_e164(raw: str, default_country_code: str = INDIA_COUNTRY_CODE) -> str:
    """
    Accepts common Indian phone formats and returns strict E.164:
      '7817925100'        -> '+917817925100'
      '07817925100'        -> '+917817925100'   (leading trunk 0 stripped)
      '+91 78179 25100'    -> '+917817925100'
      '91-7817925100'      -> '+917817925100'
      '+917817925100'      -> '+917817925100'   (already normalised)
    Raises InvalidPhoneNumberError for anything that doesn't resolve to a
    plausible 10-digit Indian mobile/landline number.
    """
    if not raw:
        raise InvalidPhoneNumberError("Empty phone number")

    digits = re.sub(r"\D", "", raw)

    # Strip a leading domestic trunk '0'
    if digits.startswith("0") and len(digits) == 11:
        digits = digits[1:]

    # Strip a leading country code if present
    if digits.startswith(default_country_code) and len(digits) == 12:
        digits = digits[len(default_country_code):]

    if len(digits) != 10 or digits[0] not in "6789":
        raise InvalidPhoneNumberError(
            f"'{raw}' does not normalise to a 10-digit Indian number (got '{digits}')"
        )

    return f"+{default_country_code}{digits}"
