"""Every page needs a login, except the few that can't (US-11)."""
from urllib.parse import parse_qs, urlsplit

import pytest

from conftest import log_in
from finance_tracker.auth.login import PUBLIC_ENDPOINTS
from finance_tracker.budgets.models import Budget
from finance_tracker.expenses.models import Expense
from finance_tracker.income.models import Income


def messages(client):
    with client.session_transaction() as session:
        return [message for _, message in session.get("_flashes", [])]


def next_of(response):
    """Where the login page would go afterwards; None when there is no next."""
    url = urlsplit(response.location)
    assert (url.netloc, url.path) == ("", "/login")
    return parse_qs(url.query).get("next", [None])[0]


def test_only_login_register_and_static_files_are_public():
    assert PUBLIC_ENDPOINTS == {"auth.login", "auth.register", "static"}


def test_every_route_asks_for_a_login(app, anonymous):
    # reads the routes from the app, so a page added later is checked too
    checked = []
    for rule in app.url_map.iter_rules():
        if rule.endpoint in PUBLIC_ENDPOINTS:
            continue
        with app.test_request_context():
            url = app.url_map.bind("").build(rule.endpoint, {name: 1 for name in rule.arguments},
                                             method=next(iter(rule.methods & {"GET", "POST"})))
        for method in rule.methods & {"GET", "POST"}:
            response = anonymous.open(url, method=method)
            assert response.status_code == 302, (method, url)
            next_of(response)
            checked.append((method, url))
    assert {("GET", "/"), ("GET", "/expenses/export"), ("POST", "/expenses/add"), ("POST", "/logout")} <= set(checked)


def test_a_new_page_is_private_without_doing_anything(app, anonymous):
    app.add_url_rule("/reports", "reports", lambda: "secret numbers")
    response = anonymous.get("/reports")
    assert next_of(response) == "/reports"
    assert b"secret numbers" not in response.data


@pytest.mark.parametrize("url", ["/login", "/register", "/static/style.css"])
def test_public_pages_open_without_a_login(anonymous, url):
    assert anonymous.get(url).status_code == 200


def test_unknown_page_is_still_404(anonymous):
    assert anonymous.get("/does-not-exist").status_code == 404


def test_login_page_says_why(anonymous):
    anonymous.get("/budgets/")
    assert messages(anonymous) == ["Please log in first."]


# nothing can be read or changed without a login

def test_forms_change_nothing_without_a_login(anonymous, session):
    expense = Expense(description="Lunch", amount=12.5, date="2026-11-05", category="Food")
    income = Income(source="Salary", amount=1500, date="2026-11-01")
    budget = Budget(category="Food", monthly_limit=300)
    session.add_all([expense, income, budget])
    session.commit()
    before = [m.to_dict() for m in (expense, income, budget)]

    new = {"description": "X", "source": "X", "amount": "1", "date": "2026-11-05",
           "category": "Food", "monthly_limit": "1"}
    for url in ["/expenses/add", "/expenses/1/edit", "/expenses/delete/1",
                "/income/", "/income/1/delete", "/budgets/", "/budgets/1/delete"]:
        anonymous.post(url, data=new)

    session.expire_all()
    after = [m.to_dict() for model in (Expense, Income, Budget) for m in session.query(model)]
    assert after == before


@pytest.mark.parametrize("url", ["/expenses/1/edit", "/expenses/99/edit"])
def test_login_page_does_not_tell_whether_an_expense_exists(anonymous, session, url):
    session.add(Expense(description="Lunch", amount=12.5, date="2026-11-05", category="Food"))
    session.commit()
    assert next_of(anonymous.get(url)) == url


# and back again after logging in

@pytest.mark.parametrize("url", [
    "/", "/budgets/", "/?month=2026-10", "/expenses/?start=2026-11-01&end=2026-11-30&category=Food",
])
def test_back_to_the_same_page_after_logging_in(anonymous, make_user, url):
    make_user()
    page_to_open = next_of(anonymous.get(url))
    assert page_to_open == url
    assert log_in(anonymous, next_url=page_to_open).location == url


def test_the_login_form_carries_the_whole_next(anonymous):
    page = anonymous.get("/expenses/?start=2026-11-01&category=Food", follow_redirects=True).get_data(as_text=True)
    assert 'name="next" value="/expenses/?start=2026-11-01&amp;category=Food"' in page


def test_a_form_goes_back_to_the_page_it_was_on(anonymous):
    # a POST address can't be opened again (405), so its "next" field is used
    assert next_of(anonymous.post("/expenses/add", data={"next": "/?month=2026-11"})) == "/?month=2026-11"


@pytest.mark.parametrize("form", [{}, {"next": "//evil.example/"}, {"next": "/\t/evil.example"}])
def test_a_form_without_a_safe_next_goes_to_the_dashboard(anonymous, form):
    assert next_of(anonymous.post("/expenses/add", data=form)) is None


def test_page_whose_address_looks_like_another_site(anonymous):
    response = anonymous.get("//evil.example/")
    assert response.status_code in (302, 308, 404)
    assert "evil.example" not in urlsplit(response.location or "").netloc


# logged in, then out

def test_logged_in_user_sees_the_pages(client):
    for url in ["/", "/expenses/", "/income/", "/budgets/", "/expenses/export"]:
        assert client.get(url).status_code == 200


def test_pages_are_closed_again_after_logging_out(client):
    client.post("/logout")
    assert next_of(client.get("/expenses/")) == "/expenses/"
