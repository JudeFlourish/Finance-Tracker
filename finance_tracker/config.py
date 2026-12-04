"""Settings read from environment variables, so no secret is ever committed.

For local development put them in a .env file (see .env.example). Anything
unsafe or unclear stops the app from starting (ConfigError).
"""
import os
import secrets

from flask import request
from flask.sessions import SecureCookieSessionInterface

# the value in .env.example: everyone can read it, so it is the same as no key
PLACEHOLDER_KEY = "change-me"

ON = {"1", "true", "yes"}
OFF = {"", "0", "false", "no"}


class ConfigError(Exception):
    """A setting is missing or wrong; the message says how to fix it."""


def read_switch(name):
    """An on/off setting. Anything else is refused instead of guessed."""
    value = os.environ.get(name, "").lower()
    if value in ON:
        return True
    if value in OFF:
        return False
    raise ConfigError(f"{name} must be 1 (on) or 0 (off).")


def _secret_key():
    key = os.environ.get("SECRET_KEY", "").strip()
    return None if key == PLACEHOLDER_KEY else key or None


def from_environment(instance_path):
    # Flask reads FLASK_DEBUG by itself, but takes every unknown word (even "off")
    # as on, so check the value here
    read_switch("FLASK_DEBUG")
    return {
        "SECRET_KEY": _secret_key(),
        # the SQLite file lives in instance/, which is not committed
        "DATABASE": os.environ.get("DATABASE") or os.path.join(instance_path, "finance.db"),
        **({"LOG_FILE": os.environ["LOG_FILE"]} if os.environ.get("LOG_FILE") else {}),
        # the login session cookie: JavaScript can't read it (HttpOnly, Flask's default),
        # and other websites can't send it along with their forms (SameSite=Lax)
        "SESSION_COOKIE_HTTPONLY": True,
        "SESSION_COOKIE_SAMESITE": "Lax",
        # always Secure; only needed behind a proxy that handles HTTPS (see SessionInterface)
        "SESSION_COOKIE_SECURE": read_switch("SESSION_COOKIE_SECURE"),
    }


class SessionInterface(SecureCookieSessionInterface):
    """Over HTTPS the session cookie is Secure: the browser never sends it over plain HTTP."""

    def get_cookie_secure(self, app):
        return app.config["SESSION_COOKIE_SECURE"] or request.is_secure


def init_app(app):
    app.session_interface = SessionInterface()
    if app.config["SECRET_KEY"]:
        return
    # whoever knows the key can write a session cookie and be logged in as anyone
    if not (app.debug or app.testing):
        raise ConfigError(
            "SECRET_KEY is not set (or still the placeholder). Make one with:\n"
            '  uv run python -c "import secrets; print(secrets.token_hex(32))"\n'
            "and put it in .env as SECRET_KEY=... (see .env.example)."
        )
    # development and tests: a new key every start, which logs everyone out
    app.config["SECRET_KEY"] = secrets.token_hex(32)
