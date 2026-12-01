"""The forms are in the same place on every page."""
import pytest


@pytest.mark.parametrize("url", ["/login", "/register"])
def test_account_forms_are_in_the_middle(anonymous, url):
    assert '<main class="container form-page">' in anonymous.get(url).get_data(as_text=True)


def test_change_password_form_is_in_the_middle(client):
    assert '<main class="container form-page">' in client.get("/account/password").get_data(as_text=True)


def test_edit_form_is_in_the_middle(client, add_expense):
    add_expense()
    assert '<main class="container form-page">' in client.get("/expenses/1/edit").get_data(as_text=True)


@pytest.mark.parametrize("url", ["/", "/expenses/", "/income/", "/budgets/"])
def test_other_pages_use_the_full_width(client, url):
    assert '<main class="container">' in client.get(url).get_data(as_text=True)


@pytest.mark.parametrize("url, left, form", [
    ("/expenses/", "<h2>Filters</h2>", "<h2>Add Expense</h2>"),
    ("/income/", "<h2>Total</h2>", "<h2>Add Income</h2>"),
])
def test_add_form_is_on_the_right(client, url, left, form):
    page = client.get(url).get_data(as_text=True)
    assert 0 < page.index(left) < page.index(form)
