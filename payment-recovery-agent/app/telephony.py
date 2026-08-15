"""
app/telephony.py
Thin wrapper around Plivo's REST API for outbound calls only — this app
never accepts inbound calls or connections. Plivo was chosen specifically
(see SPEC.md); do not swap providers without asking.

Every test that would otherwise place a real call must mock the Plivo
client (CLAUDE.md § Testing) — that's why the underlying client is
injectable via the constructor rather than constructed by module-level
code.
"""

import logging

from app.config import plivo_auth_id, plivo_auth_token, plivo_from_number
from app.phone import normalize_to_e164, InvalidPhoneNumberError

logger = logging.getLogger("telephony")

__all__ = ["PlivoTelephonyClient", "PlivoError", "InvalidPhoneNumberError"]


class PlivoError(Exception):
    pass


class PlivoTelephonyClient:
    def __init__(self, client=None, from_number: str = None):
        """
        client: an object exposing `.calls.create(from_=, to_=, answer_url=,
                answer_method=)` — either a real `plivo.RestClient` or a
                test double. Constructed lazily from config if not given,
                so importing this module never requires PLIVO_* env vars.
        """
        self._client = client
        self._from_number = from_number

    def _get_client(self):
        if self._client is None:
            import plivo  # imported lazily so tests never need the real package installed with real creds
            self._client = plivo.RestClient(plivo_auth_id(), plivo_auth_token())
        return self._client

    def _get_from_number(self) -> str:
        return self._from_number or plivo_from_number()

    def place_call(self, to_raw: str, answer_url: str) -> str:
        """Places an outbound call. Returns Plivo's call/request UUID.
        Raises InvalidPhoneNumberError for a malformed number (checked
        before any network call) or PlivoError for anything Plivo itself
        rejects or fails on."""
        to_e164 = normalize_to_e164(to_raw)  # raises InvalidPhoneNumberError itself
        client = self._get_client()

        try:
            response = client.calls.create(
                from_=self._get_from_number(),
                to_=to_e164,
                answer_url=answer_url,
                answer_method="GET",
            )
        except InvalidPhoneNumberError:
            raise
        except Exception as e:
            # Plivo's SDK raises its own ValidationError/PlivoRestError types;
            # we don't import plivo at module scope (see _get_client), so we
            # catch broadly here and re-raise as our own typed error instead
            # of leaking a provider-specific exception up through call_runner.
            message = str(e)
            if "phone" in message.lower() or "invalid" in message.lower():
                raise InvalidPhoneNumberError(f"Plivo rejected '{to_raw}': {message}")
            raise PlivoError(f"Plivo call to {to_e164} failed: {message}")

        call_uuid = getattr(response, "request_uuid", None) or getattr(response, "call_uuid", None)
        if not call_uuid:
            raise PlivoError(f"Plivo response missing a call UUID: {response!r}")

        logger.info(f"Call placed: {to_e164} -> call_uuid={call_uuid}")
        return call_uuid
