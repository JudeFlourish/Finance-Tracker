import pytest

from conftest import PASSWORD, log_in
from finance_tracker.auth import passwords
from finance_tracker.auth.repository import UserRepository


def messages(client):
    with client.session_transaction() as session:
        return [message for _, message in session.get("_flashes", [])]


def logged_in_id(client):
    # Flask-Login keeps the logged-in user's id in the session as "_user_id"
    with client.session_transaction() as session:
        return session.get("_user_id")


@pytest.fixture
def client(anonymous):
    # these tests start logged out
    return anonymous


@pytest.fixture
def ann(make_user):
    return make_user("ann@example.com")


# the page

def test_login_page_has_the_form(client):
    response = client.get("/login")
    assert response.status_code == 200
    page = response.get_data(as_text=True)
    assert "<h1>Log in</h1>" in page
    assert 'type="email" id="email" name="email"' in page
    assert 'autocomplete="current-password"' in page
    assert 'href="/register"' in page


def test_register_page_links_to_login(client):
    assert 'href="/login"' in client.get("/register").get_data(as_text=True)


# logging in

def test_right_email_and_password_log_in(client, ann):
    response = log_in(client)
    assert response.status_code == 302
    assert response.location == "/"
    assert logged_in_id(client) == str(ann)
    assert messages(client) == ["You are logged in."]


def test_email_case_and_spaces_dont_matter(client, ann):
    log_in(client, email="  ANN@Example.com ")
    assert logged_in_id(client) == str(ann)


@pytest.mark.parametrize("registered, typed", [
    ("jos\u00e9@example.com", "jose\u0301@example.com"),  # the same é, as one character or as e + accent
    ("ann@b\u00fccher.example", "ann@xn--bcher-kva.example"),  # the same domain, in its two spellings
])
def test_two_spellings_of_the_same_email_log_in(client, registered, typed):
    client.post("/register", data={"email": registered, "password": PASSWORD, "confirm": PASSWORD})
    client.post("/logout")
    assert log_in(client, email=typed).location == "/"


@pytest.mark.parametrize("email", ["not an email", ""])
def test_badly_typed_email_does_the_same_slow_check(client, monkeypatch, email):
    checks = []
    monkeypatch.setattr(passwords, "check_password_hash", lambda h, p: checks.append(p) or False)
    assert log_in(client, email=email, password="guess").status_code == 400
    assert checks == ["guess"]


@pytest.mark.parametrize("email, password", [
    ("ann@example.com", "wrong password"),
    ("ann@example.com", "Correct horse"),
    ("ann@example.com", ""),
    ("bob@example.com", PASSWORD),
    ("not an email", PASSWORD),
    ("", ""),
])
def test_wrong_details_never_say_which_one_was_wrong(client, ann, email, password):
    response = log_in(client, email=email, password=password)
    assert response.status_code == 400
    page = response.get_data(as_text=True)
    assert "Invalid email or password." in page
    assert logged_in_id(client) is None


def test_after_a_wrong_password_the_email_is_kept_but_not_the_password(client, ann):
    page = log_in(client, password="wrong password").get_data(as_text=True)
    assert 'value="ann@example.com"' in page
    assert "wrong password" not in page


def test_unknown_email_does_the_same_slow_check(session, ann, monkeypatch):
    # so timing the answer doesn't show which emails have an account
    checks = []
    monkeypatch.setattr(passwords, "check_password_hash", lambda h, p: checks.append(p) or False)
    assert UserRepository(session).authenticate("bob@example.com", "guess") is None
    assert checks == ["guess"]


def test_login_renews_the_session(client, ann):
    with client.session_transaction() as session:
        session["left_from_before"] = "anything"
    log_in(client)
    with client.session_transaction() as session:
        assert "left_from_before" not in session
        assert session["_user_id"] == str(ann)


def test_logged_in_user_is_sent_away_from_login(client, ann):
    log_in(client)
    response = client.get("/login")
    assert response.status_code == 302
    assert response.location == "/"


# going back to the page that asked for the login

@pytest.mark.parametrize("next_url", ["/expenses/", "/expenses/?category=Food", "/?month=2026-10"])
def test_goes_back_to_next_after_login(client, ann, next_url):
    assert log_in(client, next_url=next_url).location == next_url


@pytest.mark.parametrize("next_url", ["https://evil.example/", "//evil.example/", "\\\\evil.example", "javascript:alert(1)",
                                      # browsers drop tabs and newlines, so these would become //evil.example
                                      "/\t/evil.example", "/\n/evil.example", "/\r/evil.example"])
def test_next_to_another_site_is_ignored(client, ann, next_url):
    assert log_in(client, next_url=next_url).location == "/"


def test_login_page_keeps_a_safe_next_in_the_form(client):
    page = client.get("/login?next=/budgets/").get_data(as_text=True)
    assert '<input type="hidden" name="next" value="/budgets/">' in page


def test_login_page_drops_an_unsafe_next(client):
    page = client.get("/login?next=//evil.example/").get_data(as_text=True)
    assert '<input type="hidden" name="next" value="">' in page


# logging out

def test_logout_ends_the_session(client, ann):
    log_in(client)
    response = client.post("/logout")
    assert response.status_code == 302
    assert response.location == "/login"
    assert logged_in_id(client) is None
    assert messages(client) == ["You have been logged out."]


def test_logout_is_post_only(client, ann):
    log_in(client)
    assert client.get("/logout").status_code == 405
    assert logged_in_id(client) == str(ann)


def test_log_in_again_after_logging_out(client, ann):
    log_in(client)
    client.post("/logout")
    log_in(client)
    assert logged_in_id(client) == str(ann)


# nav bar

def test_nav_when_logged_out(client):
    page = client.get("/login").get_data(as_text=True)
    assert 'href="/login"' in page
    assert 'href="/register"' in page
    assert 'action="/logout"' not in page
    assert 'href="/expenses/"' not in page


def test_nav_when_logged_in(client, ann):
    log_in(client)
    page = client.get("/").get_data(as_text=True)
    assert '<span class="nav-user">ann@example.com</span>' in page
    assert '<form action="/logout" method="post"' in page
    assert 'href="/login"' not in page


# the session cookie

def test_session_cookie_is_httponly_and_samesite_lax(client, ann):
    cookie = log_in(client).headers["Set-Cookie"]
    assert "HttpOnly" in cookie
    assert "SameSite=Lax" in cookie
