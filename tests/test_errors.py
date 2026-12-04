"""Unhandled errors are written to a log file (Q-4)."""
import re
from datetime import datetime

import pytest
from sqlalchemy import text

from conftest import PASSWORD
from finance_tracker import create_app
from finance_tracker.database import db
from finance_tracker.errors import BACKUPS, MAX_BYTES

STAMP = re.compile(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d),\d{3} ERROR ", re.M)


class Broken(Exception):
    pass


@pytest.fixture
def broken(app):
    """The app as it really runs (errors are not passed on to the test), with a page that fails."""
    app.config["PROPAGATE_EXCEPTIONS"] = False

    def fail():
        raise Broken("the reason it broke")
    app.add_url_rule("/broken", "broken", fail, methods=["GET", "POST"])
    return app


@pytest.fixture
def log(app):
    def _read():
        path = app.config["LOG_FILE"]
        with open(path, encoding="utf-8") as f:
            return f.read()
    return _read


# the log

def test_an_error_is_logged_with_time_and_message(broken, client, user_id, log):
    before = datetime.now().replace(microsecond=0)
    client.get("/broken?month=2026-11")
    written = log()
    [stamp] = STAMP.findall(written)
    assert before <= datetime.fromisoformat(stamp) <= datetime.now()
    first = written.splitlines()[0]
    assert first.endswith(f"ERROR GET /broken user={user_id}: the reason it broke")
    assert "Traceback (most recent call last)" in written
    assert 'raise Broken("the reason it broke")' in written


def test_every_error_is_added(broken, client, log):
    for _ in range(3):
        client.get("/broken")
    assert len(STAMP.findall(log())) == 3


def test_logged_out_visitor(broken, anonymous, log, app):
    app.view_functions["auth.login"] = broken.view_functions["broken"]  # a public page that fails
    anonymous.get("/login")
    assert "ERROR GET /login user=-: the reason it broke" in log()


def test_the_form_is_never_logged(broken, client, log):
    # a form can hold a password
    client.post("/broken?x=1", data={"password": "my secret password", "email": "ann@example.com"})
    written = log()
    assert "POST /broken user=" in written
    assert "my secret password" not in written and "ann@example.com" not in written


def test_query_values_are_not_in_the_log(broken, client, log, app):
    secret = "-".join(["hash", "of", "a", "password"])  # so it isn't in the code the traceback shows

    def leak():
        db.session.execute(text("INSERT INTO nowhere VALUES (:secret)"), {"secret": secret})
    app.view_functions["broken"] = leak
    client.get("/broken")
    written = log()
    assert "no such table: nowhere" in written
    assert "hash-of-a-password" not in written


def test_no_file_until_something_goes_wrong(app, client):
    import os
    client.get("/")
    client.get("/does-not-exist")  # a 404 is not an error of the app
    assert not os.path.exists(app.config["LOG_FILE"])


def test_log_is_next_to_the_database_by_default(app, tmp_path):
    assert app.config["LOG_FILE"] == str(tmp_path / "finance.log")


def test_log_file_can_be_chosen(tmp_path):
    app = create_app({"TESTING": True, "DATABASE": str(tmp_path / "a.db"), "LOG_FILE": str(tmp_path / "logs" / "x.log")})
    assert app.extensions["error_log"].handlers[0].baseFilename == str(tmp_path / "logs" / "x.log")
    assert (tmp_path / "logs").is_dir()


def test_log_file_from_the_environment(monkeypatch, tmp_path):
    monkeypatch.setenv("LOG_FILE", str(tmp_path / "env.log"))
    app = create_app({"TESTING": True, "DATABASE": str(tmp_path / "a.db")})
    assert app.config["LOG_FILE"] == str(tmp_path / "env.log")


def test_old_logs_are_kept_but_not_forever(app):
    handler = app.extensions["error_log"].handlers[0]
    assert (handler.maxBytes, handler.backupCount) == (MAX_BYTES, BACKUPS) == (1_000_000, 5)


def test_two_apps_write_to_their_own_file(tmp_path):
    apps = [create_app({"TESTING": True, "PROPAGATE_EXCEPTIONS": False, "DATABASE": str(tmp_path / f"{n}.db"),
                        "LOG_FILE": str(tmp_path / f"{n}.log")}) for n in "ab"]
    apps[0].view_functions["auth.login"] = lambda: 1 / 0  # a page that needs no login
    apps[0].test_client().get("/login")
    assert "division by zero" in (tmp_path / "a.log").read_text()
    assert not (tmp_path / "b.log").exists()


def test_logged_in_debug_mode_too(monkeypatch, tmp_path):
    monkeypatch.setenv("FLASK_DEBUG", "1")
    app = create_app({"DATABASE": str(tmp_path / "a.db")})
    assert app.debug
    app.view_functions["auth.login"] = lambda: 1 / 0
    with pytest.raises(ZeroDivisionError):  # in debug mode the error goes on to the debugger
        app.test_client().get("/login")
    assert "division by zero" in (tmp_path / "finance.log").read_text()


# what the visitor sees

def test_visitor_sees_a_short_page_without_details(broken, client):
    response = client.get("/broken")
    assert response.status_code == 500
    assert "<h1>Something went wrong</h1>" in response.text
    for detail in ("the reason it broke", "Traceback", "Broken", "raise"):
        assert detail not in response.text


def test_error_page_works_when_the_database_is_broken(tmp_path, monkeypatch):
    monkeypatch.setenv("SECRET_KEY", "key")
    app = create_app({"DATABASE": str(tmp_path / "empty.db")})  # never upgraded: no tables at all
    client = app.test_client()
    with client.session_transaction() as s:
        s["_user_id"] = "1"  # finding this user fails
    response = client.get("/")
    assert response.status_code == 500
    assert "<h1>Something went wrong</h1>" in response.text
    written = (tmp_path / "finance.log").read_text()
    assert "no such table: users" in written and "user=?" in written


def test_error_page_has_the_style_and_a_way_home(broken, client):
    page = client.get("/broken").text
    assert 'href="/static/style.css"' in page and 'href="/"' in page


def test_logging_in_still_works_after_an_error(broken, anonymous, make_user):
    make_user()
    anonymous.get("/register")
    assert anonymous.post("/login", data={"email": "ann@example.com", "password": PASSWORD}).status_code == 302
