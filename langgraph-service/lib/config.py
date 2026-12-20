"""Centralised environment config helper.

Rules:
  - Passwords and password-containing URLs MUST NOT have code-level defaults.
  - Host/port may keep dev defaults (127.0.0.1 / 3306 etc.).
  - In production (ENV=production or NODE_ENV=production): missing required vars → raise.
  - In development: missing required vars → friendly error message pointing to .env.
"""

import os


def is_production() -> bool:
    return os.environ.get("ENV", "").lower() == "production" or os.environ.get("NODE_ENV", "").lower() == "production"


def require_env(key: str) -> str:
    """Get a required env var. Raises if missing."""
    val = os.environ.get(key)
    if not val:
        if is_production():
            raise RuntimeError(f"{key} is required in production. Set it via environment or .env file.")
        raise RuntimeError(
            f"{key} is not set. "
            f"Copy .env.example to .env and fill in the required values."
        )
    return val


def optional_env(key: str, default: str = "") -> str:
    """Get an optional env var. Default is '' unless specified (safe for host/port only)."""
    return os.environ.get(key, default)
