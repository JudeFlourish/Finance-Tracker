"""Change password (US-15)."""
import pytest

from conftest import PASSWORD, log_in
from finance_tracker.auth.models import User
from finance_tracker.auth.passwords import check_password
from finance_tracker.auth.repository import UserRepository

URL = "/account/password"
NEW = "a brand new one"


def change(client, **fields):
    return client.post(URL, data={"current": PASSWORD, "password": NEW, "confirm": NEW} | fields)


def messages(client):
    with client.session_transaction() as session:
        return [message for _, message in session.get("_flashes", [])]


@pytest.fixture
def ann(make_user):
    return make_user("ann@example.com")


@pytest.fixture
def client(anonymous, ann):
    """Ann's browser, logged in with her password."""
    log_in(anonymous)
    anonymous.get("/")  # shows the login message, so only new ones are left
    return anonymous


@pytest.fixture
def stored_hash(session, ann):
    def _read(user_id=ann):
        session.expire_all()
        return session.get(User, user_id).password_hash
    return _read


# the page

def test_page_asks_for_the_current_password_and_the_new_one_twice(client):
    response = client.get(URL)
    assert response.status_code == 200
    assert "<h1>Change password</h1>" in response.text
    assert 'type="password" id="current" name="current" autocomplete="current-password"' in response.text
    assert 'type="password" id="password" name="password"' in response.text
    assert 'type="password" id="confirm" name="confirm"' in response.text


def test_page_tells_password_managers_the_account(client):
    assert 'value="ann@example.com" autocomplete="username" readonly hidden' in client.get(URL).text


def test_nav_links_to_the_page_only_when_logged_in(client):
    assert f'href="{URL}"' in client.get("/").text
    client.post("/logout")
    assert f'href="{URL}"' not in client.get("/login").text


def test_nav_highlights_the_page(client):
    def page(url):
        return " ".join(client.get(url).text.split())  # line breaks don't matter
    assert f'href="{URL}" class="nav-link active"' in page(URL)
    assert f'href="{URL}" class="nav-link"' in page("/")


# changing it

def test_success_goes_to_the_dashboard_and_says_so(client):
    response = change(client)
    assert response.status_code == 302
    assert response.location == "/"
    assert messages(client) == ["Your password has been changed."]


def test_afterwards_only_the_new_password_logs_in(client, app):
    change(client)
    browser = app.test_client()
    assert log_in(browser, password=PASSWORD).status_code == 400
    assert log_in(browser, password=NEW).status_code == 302


def test_stays_logged_in_here(client):
    change(client)
    assert client.get("/expenses/").status_code == 200


def test_only_a_hash_is_saved(client, stored_hash):
    change(client)
    assert NEW not in stored_hash()
    assert check_password(stored_hash(), NEW)


def test_can_be_changed_again_with_the_new_password(client, stored_hash):
    change(client)
    assert change(client, password="third one!", confirm="third one!").status_code == 400
    assert change(client, current=NEW, password="third one!", confirm="third one!").status_code == 302
    assert check_password(stored_hash(), "third one!")


def test_spaces_in_the_new_password_count(client, stored_hash):
    spaced = "  spaced out  "
    change(client, password=spaced, confirm=spaced)
    assert check_password(stored_hash(), spaced)
    assert not check_password(stored_hash(), spaced.strip())


# refused

@pytest.mark.parametrize("current", ["wrong password", "", "Correct horse", PASSWORD + " ", " " + PASSWORD, NEW])
def test_wrong_current_password_changes_nothing(client, stored_hash, current):
    before = stored_hash()
    response = change(client, current=current)
    assert response.status_code == 400
    assert "Your current password is not correct." in response.text
    assert stored_hash() == before


def test_missing_current_password_changes_nothing(client, stored_hash):
    before = stored_hash()
    response = client.post(URL, data={"password": NEW, "confirm": NEW})
    assert response.status_code == 400
    assert stored_hash() == before


@pytest.mark.parametrize("fields, message", [
    ({"password": "short12", "confirm": "short12"}, "Your password needs at least 8 characters"),
    ({"password": "", "confirm": ""}, "Your password needs at least 8 characters"),
    ({"password": "x" * 129, "confirm": "x" * 129}, "Your password can have at most 128 characters"),
    ({"confirm": "something else"}, "The two passwords don&#39;t match"),
    ({"confirm": NEW + " "}, "The two passwords don&#39;t match"),
])
def test_new_password_follows_the_registration_rules(client, stored_hash, fields, message):
    before = stored_hash()
    response = change(client, **fields)
    assert response.status_code == 400
    assert message in response.text
    assert stored_hash() == before


@pytest.mark.parametrize("field", ["password", "confirm"])
def test_missing_new_password_changes_nothing(client, stored_hash, field):
    before = stored_hash()
    form = {"current": PASSWORD, "password": NEW, "confirm": NEW}
    del form[field]
    assert client.post(URL, data=form).status_code == 400
    assert stored_hash() == before


@pytest.mark.parametrize("length", [8, 128])
def test_shortest_and_longest_password_are_accepted(client, length):
    assert change(client, password="x" * length, confirm="x" * length).status_code == 302


@pytest.mark.parametrize("fields", [{"current": "typed-secret"}, {"confirm": "typed-secret"}])
def test_no_password_is_shown_again_after_an_error(client, fields):
    page = change(client, **fields).text
    for typed in (PASSWORD, NEW, "typed-secret"):
        assert typed not in page


# only your own

def test_needs_a_login(client, stored_hash):
    before = stored_hash()
    client.post("/logout")
    assert client.get(URL).location == f"/login?next={URL}"
    assert change(client).location == "/login"
    assert stored_hash() == before


def test_another_account_is_never_changed(client, make_user, stored_hash):
    bob = make_user("bob@example.com")
    before = stored_hash(bob)
    # extra fields that try to point at another account are ignored
    assert change(client, id=bob, user_id=bob, email="bob@example.com").status_code == 302
    assert stored_hash(bob) == before
    assert check_password(stored_hash(), NEW)


# the repository

def test_repository_changes_the_password(session, ann, stored_hash):
    assert UserRepository(session).change_password(ann, PASSWORD, NEW) is True
    assert check_password(stored_hash(), NEW)


def test_repository_refuses_a_wrong_current_password(session, ann, stored_hash):
    before = stored_hash()
    assert UserRepository(session).change_password(ann, "wrong", NEW) is False
    assert stored_hash() == before


def test_repository_unknown_account_returns_false(session):
    assert UserRepository(session).change_password(99, PASSWORD, NEW) is False
