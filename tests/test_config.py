"""US-14: the app only starts with safe settings."""
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from finance_tracker import create_app
from finance_tracker.config import ConfigError, read_switch

ROOT = Path(__file__).parent.parent
SETTINGS = ("SECRET_KEY", "FLASK_DEBUG", "DATABASE", "LOG_FILE", "SESSION_COOKIE_SECURE")


@pytest.fixture(autouse=True)
def empty_environment(monkeypatch, tmp_path):
    # the settings of whoever runs the tests must not change the result
    for name in SETTINGS:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("DATABASE", str(tmp_path / "config.db"))


# the secret key

@pytest.mark.parametrize("key", [None, "", "   ", "change-me", " change-me "])
def test_does_not_start_without_a_real_key(monkeypatch, tmp_path, key):
    if key is not None:
        monkeypatch.setenv("SECRET_KEY", key)
    with pytest.raises(ConfigError, match="SECRET_KEY is not set"):
        create_app()
    assert not (tmp_path / "config.db").exists()


def test_debug_off_does_not_count_as_development(monkeypatch):
    monkeypatch.setenv("FLASK_DEBUG", "0")
    with pytest.raises(ConfigError):
        create_app()


@pytest.mark.parametrize("key", [None, "change-me"])
def test_development_gets_a_random_key(monkeypatch, key):
    monkeypatch.setenv("FLASK_DEBUG", "1")
    if key is not None:
        monkeypatch.setenv("SECRET_KEY", key)
    first, second = create_app().secret_key, create_app().secret_key
    assert len(first) == 64 and first != second


def test_tests_get_a_random_key():
    first, second = (create_app({"TESTING": True}).secret_key for _ in range(2))
    assert len(first) == 64 and first != second


@pytest.mark.parametrize("debug", ["0", "1"])
def test_own_key_is_used(monkeypatch, debug):
    monkeypatch.setenv("FLASK_DEBUG", debug)
    monkeypatch.setenv("SECRET_KEY", "my-own-key")
    assert create_app().secret_key == "my-own-key"


# debug mode

@pytest.mark.parametrize("value, on", [
    (None, False), ("", False), ("0", False), ("false", False), ("No", False),
    ("1", True), ("true", True), ("Yes", True),
])
def test_debug_only_when_turned_on(monkeypatch, value, on):
    monkeypatch.setenv("SECRET_KEY", "my-own-key")
    if value is not None:
        monkeypatch.setenv("FLASK_DEBUG", value)
    assert create_app().debug is on


@pytest.mark.parametrize("name", ["FLASK_DEBUG", "SESSION_COOKIE_SECURE"])
@pytest.mark.parametrize("value", ["off", "n", "2", " 0", "disabled"])
def test_unclear_switch_is_refused(monkeypatch, name, value):
    # Flask by itself takes every one of these as "on"
    monkeypatch.setenv("SECRET_KEY", "my-own-key")
    monkeypatch.setenv(name, value)
    with pytest.raises(ConfigError, match=f"{name} must be 1"):
        create_app()


def test_an_error_shows_no_code_to_the_visitor(monkeypatch):
    monkeypatch.setenv("SECRET_KEY", "my-own-key")
    app = create_app()
    # there are no tables: the query for the page fails
    response = app.test_client().post("/login", data={"email": "a@example.com", "password": "x"})
    assert response.status_code == 400  # no token, so it doesn't get that far
    app.config["WTF_CSRF_ENABLED"] = False
    response = app.test_client().post("/login", data={"email": "a@example.com", "password": "x"})
    page = response.get_data(as_text=True)
    assert response.status_code == 500
    assert "SELECT" not in page and "Traceback" not in page and "no such table" not in page


# the session cookie

def session_cookie(app, base_url):
    response = app.test_client().get("/login", base_url=base_url)
    (cookie,) = [c for c in response.headers.getlist("Set-Cookie") if c.startswith("session=")]
    return {part.strip() for part in cookie.split(";")}


@pytest.mark.parametrize("switch, base_url, secure", [
    (None, "http://localhost", False),
    ("0", "http://localhost", False),
    (None, "https://localhost", True),
    ("0", "https://localhost", True),
    ("1", "http://localhost", True),
    ("1", "https://localhost", True),
])
def test_cookie_settings(monkeypatch, switch, base_url, secure):
    monkeypatch.setenv("SECRET_KEY", "my-own-key")
    if switch is not None:
        monkeypatch.setenv("SESSION_COOKIE_SECURE", switch)
    cookie = session_cookie(create_app(), base_url)
    assert {"HttpOnly", "SameSite=Lax"} <= cookie
    assert ("Secure" in cookie) is secure


# the real entry point, in its own process

def start(*command, typed="", **env):
    # set to "" instead of removed, so a real .env file can't fill them in
    clean = os.environ | {name: "" for name in SETTINGS if name not in ("DATABASE", "LOG_FILE")} | env
    return subprocess.run([sys.executable, *command], cwd=ROOT, env=clean,
                          capture_output=True, text=True, timeout=20, input=typed)


COMMANDS = [
    ["financeapp.py"],
    ["-m", "flask", "--app", "financeapp", "run", "--port", "5055"],
    ["-m", "flask", "--app", "financeapp", "db", "upgrade"],
]


@pytest.mark.parametrize("command", COMMANDS)
@pytest.mark.parametrize("env, message", [
    ({}, "SECRET_KEY is not set"),
    ({"SECRET_KEY": "change-me"}, "SECRET_KEY is not set"),
    ({"SECRET_KEY": "my-own-key", "SESSION_COOKIE_SECURE": "off"}, "SESSION_COOKIE_SECURE must be 1"),
])
def test_entry_point_refuses_with_a_clear_message(command, env, message):
    result = start(*command, **env)
    assert result.returncode != 0
    assert message in result.stderr
    assert "Traceback" not in result.stderr


def test_debug_off_as_a_word_never_turns_it_on():
    # python financeapp.py: Flask alone would turn debug mode on
    result = start("financeapp.py", SECRET_KEY="my-own-key", FLASK_DEBUG="off")
    assert result.returncode != 0
    assert "FLASK_DEBUG must be 1" in result.stderr
    # the flask command reads the word itself and passes 0 on to the app
    result = start("-m", "flask", "--app", "financeapp", "shell", SECRET_KEY="my-own-key", FLASK_DEBUG="off",
                   typed="print('debug is', app.debug)")
    assert "debug is False" in result.stdout


@pytest.mark.parametrize("value, on", [("", False), ("0", False), ("1", True)])
def test_entry_point_runs_with_the_debug_mode_of_the_environment(value, on):
    # app.run() is replaced, so no server is started
    code = (
        "import runpy, flask\n"
        "def run(self, host=None, port=None, debug=None, **options):\n"
        "    print('debug is', self.debug if debug is None else debug)\n"
        "flask.Flask.run = run\n"
        "runpy.run_path('financeapp.py', run_name='__main__')"
    )
    result = start("-c", code, SECRET_KEY="my-own-key", FLASK_DEBUG=value)
    assert result.stdout.strip() == f"debug is {on}", result.stderr


# the committed files

def test_env_example_lists_every_setting_without_secrets():
    text = (ROOT / ".env.example").read_text()
    assert set(re.findall(r"^#? ?([A-Z_]+)=", text, re.M)) == set(SETTINGS)
    assert "SECRET_KEY=change-me\n" in text
    assert "FLASK_DEBUG=0\n" in text


def test_env_file_is_git_ignored():
    assert ".env" in (ROOT / ".gitignore").read_text().splitlines()


def test_read_switch_names_the_setting(monkeypatch):
    monkeypatch.setenv("SOME_SWITCH", "maybe")
    with pytest.raises(ConfigError, match="SOME_SWITCH"):
        read_switch("SOME_SWITCH")
