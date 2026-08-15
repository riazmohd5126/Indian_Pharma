"""
app/config.py
All secrets come from environment variables — never hardcoded, never
committed. Copy .env.example to .env (gitignored) and fill it in, or export
the same names in your shell / deployment environment.

Values are read lazily via functions, not module-level constants, so
importing this module never requires .env to exist (tests run fine with no
credentials at all — see CLAUDE.md § Testing).
"""

import os
from pathlib import Path

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass  # python-dotenv is a dev convenience, not a hard requirement


class MissingConfigError(RuntimeError):
    """Raised when code that needs a real credential is run without one set."""


def _require(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise MissingConfigError(
            f"{name} is not set. Copy .env.example to .env and fill it in, "
            f"or export {name} in your environment."
        )
    return value


def plivo_auth_id() -> str:
    return _require("PLIVO_AUTH_ID")


def plivo_auth_token() -> str:
    return _require("PLIVO_AUTH_TOKEN")


def plivo_from_number() -> str:
    return _require("PLIVO_FROM_NUMBER")


def sarvam_api_key() -> str:
    return _require("SARVAM_API_KEY")


def anthropic_api_key() -> str:
    return _require("ANTHROPIC_API_KEY")


def public_base_url() -> str:
    """Base URL Plivo can reach for the answer/status webhooks (e.g. an
    ngrok tunnel in dev, a real host in production). Must be HTTPS in
    production; ngrok's https:// tunnel URL is fine for the pilot."""
    return _require("PUBLIC_BASE_URL").rstrip("/")


def database_path() -> Path:
    # This one has a sane default — it's not a secret, just local pilot
    # storage (SQLite for now, per CLAUDE.md; Postgres later, not now).
    return Path(os.environ.get("DATABASE_PATH", "./payment_recovery.db"))


def audio_cache_dir() -> Path:
    path = Path(os.environ.get("AUDIO_CACHE_DIR", "./.cache/audio"))
    path.mkdir(parents=True, exist_ok=True)
    return path
