"""
agent/bolna_client.py
Thin wrapper around Bolna.ai's REST API (https://docs.bolna.ai).

Bolna is the telephony + Hindi STT/TTS layer: it places the outbound call,
runs the conversation using whichever LLM you configure as the agent's
brain (we configure Anthropic/Claude — see config.CLAUDE_MODEL), and hands
back a transcript + call metadata when it's done.

NOTE ON ENDPOINTS: paths below follow Bolna's documented REST conventions
(POST /agent, POST /call, GET /call/{id}, GET /call/{id}/transcript,
GET /agent/{id}/calls) as of this writing. Bolna's API has moved before —
if a call 404s, check https://docs.bolna.ai for the current path and
update BOLNA_BASE_URL / the endpoint strings below.
"""

import time
import logging

import requests

from config import BOLNA_API_KEY, BOLNA_BASE_URL, VOICE_CONFIG, ANTHROPIC_API_KEY, CLAUDE_MODEL

logger = logging.getLogger("bolna_client")

DEFAULT_TIMEOUT = 30  # seconds, per HTTP request
RATE_LIMIT_BACKOFF_SECONDS = [5, 15, 30]  # retry schedule on HTTP 429


class BolnaError(Exception):
    """Raised for any Bolna API failure that isn't recoverable by retrying here."""


class InvalidPhoneNumberError(BolnaError):
    pass


class CallNotAnsweredError(BolnaError):
    """Raised by callers (call_manager) when a call rings out — not raised here."""


class BolnaClient:
    def __init__(self, api_key: str = None, base_url: str = None):
        self.api_key = api_key or BOLNA_API_KEY
        self.base_url = (base_url or BOLNA_BASE_URL).rstrip("/")
        if not self.api_key or "YOUR_" in self.api_key:
            logger.warning(
                "BOLNA_API_KEY is not set — calls will fail until you add a "
                "real key to config.py or the BOLNA_API_KEY environment variable."
            )

    # ── internal helpers ──────────────────────────────────────────────

    def _headers(self) -> dict:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

    def _request(self, method: str, path: str, retries_left: int = 3, **kwargs) -> dict:
        url = f"{self.base_url}{path}"
        try:
            resp = requests.request(
                method, url, headers=self._headers(), timeout=DEFAULT_TIMEOUT, **kwargs
            )
        except requests.exceptions.Timeout:
            raise BolnaError(f"Bolna API timed out calling {method} {path}")
        except requests.exceptions.ConnectionError as e:
            raise BolnaError(f"Bolna API connection failed: {e}")

        if resp.status_code == 429:
            # Rate limited — back off and retry a few times before giving up.
            attempt = 3 - retries_left
            if retries_left <= 0:
                raise BolnaError("Bolna API rate limit exceeded — out of retries")
            delay = RATE_LIMIT_BACKOFF_SECONDS[min(attempt, len(RATE_LIMIT_BACKOFF_SECONDS) - 1)]
            logger.warning(f"Bolna API rate limited, retrying in {delay}s...")
            time.sleep(delay)
            return self._request(method, path, retries_left=retries_left - 1, **kwargs)

        if resp.status_code == 422 and "phone" in resp.text.lower():
            raise InvalidPhoneNumberError(f"Bolna rejected the phone number: {resp.text[:300]}")

        if not resp.ok:
            raise BolnaError(f"Bolna API error {resp.status_code} on {method} {path}: {resp.text[:300]}")

        if not resp.content:
            return {}
        try:
            return resp.json()
        except ValueError:
            raise BolnaError(f"Bolna API returned non-JSON response: {resp.text[:300]}")

    # ── public methods ────────────────────────────────────────────────

    def create_agent(self, name: str, prompt: str, voice_config: dict = None) -> str:
        """
        Register a new agent (or agent "persona") with Bolna.

        Returns the agent_id. Order and collection prompts should each get
        their own Bolna agent, since Bolna agents are tied to one system
        prompt + voice config.
        """
        voice_config = voice_config or VOICE_CONFIG
        payload = {
            "agent_name": name,
            "agent_prompts": {
                "task_1": {
                    "system_prompt": prompt,
                }
            },
            "agent_welcome_message": "",
            "tasks": [
                {
                    "task_type": "conversation",
                    "tools_config": {
                        "llm_agent": {
                            "provider": "anthropic",
                            "model": CLAUDE_MODEL,
                            "api_key": ANTHROPIC_API_KEY,
                        },
                        "synthesizer": {
                            "provider": voice_config.get("tts_provider", "sarvam"),
                            "language": voice_config.get("language", "hi"),
                            "voice": voice_config.get("gender", "male"),
                        },
                        "transcriber": {
                            "provider": voice_config.get("stt_provider", "sarvam"),
                            "language": voice_config.get("language", "hi"),
                        },
                    },
                }
            ],
        }
        data = self._request("POST", "/agent", json=payload)
        agent_id = data.get("agent_id") or data.get("id")
        if not agent_id:
            raise BolnaError(f"Bolna create_agent response missing agent_id: {data}")
        logger.info(f"Created Bolna agent '{name}' -> {agent_id}")
        return agent_id

    def make_call(self, agent_id: str, phone_number: str, metadata: dict = None) -> str:
        """
        Initiate an outbound call. phone_number is a 10-digit Indian number
        (no country code needed — Bolna's Indian telephony adds +91).

        Returns call_id.
        """
        phone_number = (phone_number or "").strip()
        digits = "".join(c for c in phone_number if c.isdigit())
        if len(digits) != 10:
            raise InvalidPhoneNumberError(
                f"Expected a 10-digit Indian phone number, got: '{phone_number}'"
            )

        payload = {
            "agent_id": agent_id,
            "recipient_phone_number": f"+91{digits}",
            "metadata": metadata or {},
        }
        data = self._request("POST", "/call", json=payload)
        call_id = data.get("call_id") or data.get("id")
        if not call_id:
            raise BolnaError(f"Bolna make_call response missing call_id: {data}")
        logger.info(f"Call started: agent={agent_id} phone=+91{digits} -> call_id={call_id}")
        return call_id

    def get_call_status(self, call_id: str) -> str:
        """Returns one of: queued | ringing | in-progress | completed | no-answer | failed | busy."""
        data = self._request("GET", f"/call/{call_id}")
        return data.get("status", "unknown")

    def get_call_transcript(self, call_id: str) -> str:
        """Returns the full conversation transcript text once the call has completed."""
        data = self._request("GET", f"/call/{call_id}/transcript")
        return data.get("transcript", "")

    def list_calls(self, agent_id: str, date: str = None) -> list:
        """List all calls for an agent. date is 'YYYY-MM-DD', optional."""
        params = {"agent_id": agent_id}
        if date:
            params["date"] = date
        data = self._request("GET", "/calls", params=params)
        return data.get("calls", []) if isinstance(data, dict) else data

    def wait_for_completion(self, call_id: str, poll_seconds: int = 5, max_wait_seconds: int = 600) -> str:
        """
        Poll get_call_status until the call reaches a terminal state, or
        max_wait_seconds elapses. Returns the final status.
        """
        waited = 0
        terminal = {"completed", "no-answer", "failed", "busy"}
        while waited < max_wait_seconds:
            status = self.get_call_status(call_id)
            if status in terminal:
                return status
            time.sleep(poll_seconds)
            waited += poll_seconds
        logger.warning(f"Call {call_id} did not reach a terminal state within {max_wait_seconds}s")
        return "timeout"
