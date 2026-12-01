"""A form is only accepted from our own pages (US-13)."""
from html.parser import HTMLParser

import pytest
from sqlalchemy import select

from conftest import PASSWORD
from finance_tracker.auth.models import User
from finance_tracker.auth.repository import UserRepository
from finance_tracker.budgets.models import Budget
from finance_tracker.csrf import csrf
from finance_tracker.expenses.models import Expense
from finance_tracker.income.models import Income

PAGES = ["/", "/expenses/", "/expenses/1/edit", "/income/", "/budgets/", "/account/password"]


@pytest.fixture(autouse=True)
def csrf_on(app):
    app.config["WTF_CSRF_ENABLED"] = True


class Forms(HTMLParser):
    """Every POST form on a page as (action, its fields)."""

    def __init__(self, html):
        super().__init__()
        self.forms, self.fields = [], None
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "form":
            self.fields = {}
            if attrs.get("method") == "post":
                self.forms.append((attrs["action"], self.fields))
        elif tag == "input" and self.fields is not None and attrs.get("name"):
            self.fields[attrs["name"]] = attrs.get("value") or ""

    def handle_endtag(self, tag):
        if tag == "form":
            self.fields = None


def forms(browser, url):
    return Forms(browser.get(url).get_data(as_text=True)).forms


def token(browser, url="/budgets/"):
    return forms(browser, url)[0][1]["csrf_token"]


@pytest.fixture
def data(session, user_id):
    """One row of each with id 1, so every delete form is on its page."""
    session.add_all([
        Expense(description="Lunch", amount=12.5, date="2026-11-05", category="Food", user_id=user_id),
        Income(source="Salary", amount=1500, date="2026-11-01", user_id=user_id),
        Budget(category="Food", monthly_limit=300, user_id=user_id),
    ])
    session.commit()


def rows(session):
    session.expire_all()
    return [row.to_dict() for model in (Expense, Income, Budget) for row in session.scalars(select(model))]


# every form has a token

@pytest.mark.parametrize("url", PAGES)
def test_every_form_on_every_page_has_a_token(client, data, url):
    found = forms(client, url)
    assert len(found) >= 2  # its own, and Log out in the nav
    for action, fields in found:
        assert fields.get("csrf_token"), action


@pytest.mark.parametrize("url", ["/login", "/register"])
def test_account_forms_have_a_token(anonymous, url):
    [(action, fields)] = forms(anonymous, url)
    assert action == url and fields["csrf_token"]


def test_edit_form_shown_again_after_an_error_has_a_token(client, data):
    response = client.post("/expenses/1/edit", data={"amount": "abc", "csrf_token": token(client)})
    assert response.status_code == 400
    assert all(fields["csrf_token"] for _, fields in Forms(response.text).forms)


@pytest.mark.parametrize("url", ["/login", "/register"])
def test_account_form_shown_again_after_an_error_can_be_sent_again(anonymous, url):
    first = forms(anonymous, url)[0][1]
    response = anonymous.post(url, data=first | {"email": "nobody@example.com", "password": "x"})
    assert "out of date" not in response.text
    again = Forms(response.text).forms[0][1]
    assert "out of date" not in anonymous.post(url, data=again | {"password": "x"}).text


def test_search_form_has_no_token(client):
    # it is a GET: the token would end up in the address, the history and bookmarks
    page = client.get("/expenses/").text
    filters = page.split('class="filters"')[1].split("</form>")[0]
    assert "csrf_token" not in filters


# without a valid token nothing happens

def post_routes(app):
    for rule in app.url_map.iter_rules():
        if "POST" in rule.methods:
            yield app.url_map.bind("").build(rule.endpoint, {name: 1 for name in rule.arguments}, method="POST")


@pytest.mark.parametrize("value", [None, "", "wrong"])
def test_every_post_without_a_valid_token_is_refused(app, client, data, session, value):
    # reads the routes from the app, so a form added later is checked too
    before, checked = rows(session), []
    form = {"description": "X", "source": "X", "amount": "1", "category": "Food", "monthly_limit": "1"}
    if value is not None:
        form["csrf_token"] = value
    for url in post_routes(app):
        response = client.post(url, data=form)
        assert response.status_code == 400, url
        assert "This form is out of date" in response.text, url
        checked.append(url)
    assert {"/expenses/add", "/budgets/1/delete", "/login", "/register", "/logout"} <= set(checked)
    assert rows(session) == before


def test_no_route_is_excused():
    assert not csrf._exempt_views and not csrf._exempt_blueprints


def test_refused_logout_keeps_the_login(client):
    client.post("/logout")
    assert client.get("/expenses/").status_code == 200


def test_refused_register_makes_no_account(anonymous, session):
    anonymous.post("/register", data={"email": "a@example.com", "password": PASSWORD, "confirm": PASSWORD})
    assert session.scalars(select(User)).all() == []


def test_refused_login_does_not_log_in(anonymous, make_user):
    make_user()
    anonymous.post("/login", data={"email": "ann@example.com", "password": PASSWORD})
    assert anonymous.get("/").location.startswith("/login")


def test_somebody_elses_token_does_not_work(app, client, data, session):
    # an attacker can get a token by opening the site, but only for their own session
    attacker = app.test_client()
    before = rows(session)
    response = client.post("/expenses/delete/1", data={"csrf_token": token(attacker, "/login")})
    assert response.status_code == 400
    assert rows(session) == before


@pytest.mark.parametrize("csrf_token", [None, "wrong"])
def test_without_a_login_you_are_sent_to_login_not_told_about_the_token(anonymous, csrf_token):
    form = {"next": "/expenses/"} | ({"csrf_token": csrf_token} if csrf_token else {})
    response = anonymous.post("/expenses/add", data=form)
    assert (response.status_code, response.location) == (302, "/login?next=/expenses/")


def test_the_error_page_shows_for_visitors_too(anonymous):
    response = anonymous.post("/login", data={})
    assert response.status_code == 400
    assert "Nothing was changed" in response.text


# with the token everything still works, sent the way a browser does

@pytest.mark.parametrize("page, action, typed, gone", [
    ("/", "/expenses/add", {"description": "new", "amount": "1", "category": "Food"}, None),
    ("/", "/income/", {"source": "new", "amount": "1"}, None),
    ("/expenses/", "/expenses/add", {"description": "new", "amount": "1", "category": "Food"}, None),
    ("/expenses/1/edit", "/expenses/1/edit", {"description": "new", "category": "Food"}, None),
    ("/income/", "/income/", {"source": "new", "amount": "1"}, None),
    ("/budgets/", "/budgets/", {"category": "Rent", "monthly_limit": "987"}, None),
    ("/expenses/", "/expenses/delete/1", {}, Expense),
    ("/income/", "/income/1/delete", {}, Income),
    ("/budgets/", "/budgets/1/delete", {}, Budget),
])
def test_every_form_works_with_its_token(client, data, session, page, action, typed, gone):
    fields = next(f for a, f in forms(client, page) if a == action)
    assert client.post(action, data=fields | typed).status_code == 302
    if gone:
        assert session.scalars(select(gone)).all() == []
    else:
        values = [value for row in rows(session) for value in row.values()]
        assert "new" in values or 987 in values


def test_register_log_out_and_log_in_like_a_browser(anonymous):
    account = {"email": "ann@example.com", "password": PASSWORD}
    anonymous.post("/register", data=forms(anonymous, "/register")[0][1] | account | {"confirm": PASSWORD})
    assert anonymous.get("/").status_code == 200
    logout = next(f for a, f in forms(anonymous, "/") if a == "/logout")
    anonymous.post("/logout", data=logout)
    assert anonymous.get("/").status_code == 302
    assert anonymous.post("/login", data=forms(anonymous, "/login")[0][1] | account).location == "/"


# how long a token lives

def test_a_login_makes_the_old_token_useless(anonymous, make_user):
    make_user()
    fields = forms(anonymous, "/login")[0][1]
    anonymous.post("/login", data=fields | {"email": "ann@example.com", "password": PASSWORD})
    assert anonymous.post("/logout", data={"csrf_token": fields["csrf_token"]}).status_code == 400


def test_a_page_left_open_all_day_can_still_be_saved(client, data, monkeypatch):
    import itsdangerous.timed
    old = token(client)
    now = itsdangerous.timed.time.time()
    monkeypatch.setattr(itsdangerous.timed.TimestampSigner, "get_timestamp", lambda self: int(now) + 24 * 3600)
    assert client.post("/expenses/delete/1", data={"csrf_token": old}).status_code == 302


def test_the_token_can_be_used_more_than_once(client):
    # two tabs, or the back button
    same = token(client)
    for category in ("Food", "Rent"):
        form = {"category": category, "monthly_limit": "1", "csrf_token": same}
        assert client.post("/budgets/", data=form).status_code == 302


# escaping (the other half of "form security")

EVIL = '<script>alert(1)</script>"><img src=x onerror=alert(1)>'


def test_what_users_type_is_escaped_everywhere(client, session, user_id):
    session.add_all([
        Expense(description=EVIL, amount=1, date="2026-11-05", category="Food", user_id=user_id),
        Income(source=EVIL, amount=1, date="2026-11-05", user_id=user_id),
    ])
    session.commit()
    for url in ["/?month=2026-11", "/expenses/", "/expenses/1/edit", "/income/"]:
        page = client.get(url).text
        assert "<script>alert" not in page and "<img" not in page, url
        assert "&lt;script&gt;alert(1)" in page, url


def test_an_email_is_escaped_in_the_nav(app, session):
    session.add(User(email="<b>x</b>@example.com", password_hash="h"))
    session.commit()
    browser = app.test_client()
    with browser.session_transaction() as s:
        s["_user_id"] = str(UserRepository(session).first_id())
    assert "<b>x</b>" not in browser.get("/").text


def test_csrf_is_on_unless_turned_off(tmp_path):
    from finance_tracker import create_app
    app = create_app({"TESTING": True, "DATABASE": str(tmp_path / "x.db")})
    assert app.test_client().post("/login").status_code == 400
