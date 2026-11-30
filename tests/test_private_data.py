"""Two people use the app: neither can see or change the other's data (US-12)."""
import pytest
from sqlalchemy import select

from finance_tracker.budgets.models import Budget
from finance_tracker.budgets.repository import BudgetRepository
from finance_tracker.expenses.models import Expense
from finance_tracker.expenses.repository import ExpenseRepository
from finance_tracker.income.models import Income
from finance_tracker.income.repository import IncomeRepository

REPOSITORIES = [ExpenseRepository, IncomeRepository, BudgetRepository]
MODELS = [Expense, Income, Budget]


class Person:
    def __init__(self, app, name, user_id, amount):
        self.name, self.id, self.amount = name, user_id, amount
        self.browser = app.test_client()
        with self.browser.session_transaction() as session:
            session["_user_id"] = str(user_id)

    def add_one_of_each(self):
        self.browser.post("/expenses/add", data={
            "description": f"{self.name}-lunch", "amount": self.amount, "date": "2026-11-05", "category": "Food"})
        self.browser.post("/income/", data={"source": f"{self.name}-salary", "amount": self.amount * 10, "date": "2026-11-01"})
        self.browser.post("/budgets/", data={"category": "Food", "monthly_limit": self.amount * 5})
        self.browser.get("/")  # shows the flash messages, so they are not on the next page

    def page(self, url):
        return self.browser.get(url).get_data(as_text=True)


@pytest.fixture
def ann(app, make_user):
    person = Person(app, "ann", make_user("ann@example.com"), 11)
    person.add_one_of_each()
    return person


@pytest.fixture
def bob(app, ann, make_user):
    # after ann, so ann's rows have id 1 and bob's have id 2
    person = Person(app, "bob", make_user("bob@example.com"), 77)
    person.add_one_of_each()
    return person


def rows(session):
    session.expire_all()
    return [row.to_dict() for model in MODELS for row in session.scalars(select(model).order_by(model.id))]


# seeing

@pytest.mark.parametrize("url", ["/expenses/", "/expenses/?category=Food&start=2026-11-01&end=2026-11-30",
                                 "/expenses/export", "/income/", "/?month=2026-11"])
def test_pages_show_only_your_own(ann, bob, url):
    for me, other in ((ann, bob), (bob, ann)):
        page = me.page(url)
        assert f"{me.name}-" in page
        assert f"{other.name}-" not in page


@pytest.mark.parametrize("url, shown", [
    ("/expenses/", ["$77.00"]),                                     # total
    ("/income/", ["$770.00"]),                                      # total
    ("/budgets/", ['value="385.00"']),                              # limit
    ("/?month=2026-11", ["$770.00", "$77.00", "$693.00", "$77.00 of $385.00"]),  # earned, spent, balance, budget
])
def test_totals_count_only_your_own(ann, bob, url, shown):
    page = bob.page(url)
    for text in shown:
        assert text in page
    for anns in ("$11.00", "$110.00", "$88.00", "$99.00", "$880.00", '"55.00"'):
        assert anns not in page


@pytest.mark.parametrize("url", ["/expenses/", "/?month=2026-11"])
def test_charts_count_only_your_own(ann, bob, url):
    data = bob.page(url).split("const chartData = ")[1].split("</script>")[0]
    assert "77.0" in data
    assert "11.0" not in data and "88.0" not in data


def test_a_new_account_starts_empty(app, ann, make_user):
    eve = Person(app, "eve", make_user("eve@example.com"), 1)
    assert "No expenses yet" in eve.page("/expenses/")
    assert "No income yet" in eve.page("/income/")
    assert 'value="55.00"' not in eve.page("/budgets/")
    assert eve.page("/expenses/export").splitlines() == ["Date,Description,Category,Amount"]


def test_rows_without_an_owner_are_shown_to_nobody(ann, session):
    session.add(Expense(description="nobodys", amount=1, date="2026-11-05", category="Food"))
    session.commit()
    assert "nobodys" not in ann.page("/expenses/")


# changing

@pytest.mark.parametrize("method, url", [
    ("GET", "/expenses/1/edit"), ("POST", "/expenses/1/edit"), ("POST", "/expenses/delete/1"),
    ("POST", "/income/1/delete"), ("POST", "/budgets/1/delete"),
])
def test_somebody_elses_row_is_a_404_and_stays_the_same(ann, bob, session, method, url):
    before = rows(session)
    form = {"description": "stolen", "amount": "1", "date": "2026-11-05", "category": "Food"} if method == "POST" else None
    response = bob.browser.open(url, method=method, data=form)
    assert response.status_code == 404
    assert "ann-" not in response.get_data(as_text=True)
    assert rows(session) == before


def test_a_404_looks_the_same_whether_the_row_exists_or_not(ann, bob):
    for url in ("/expenses/{}/edit", "/expenses/{}/edit?next=/"):
        assert bob.page(url.format(1)) == bob.page(url.format(999))


def test_bad_form_on_somebody_elses_expense_is_also_404(ann, bob):
    assert bob.browser.post("/expenses/1/edit", data={"amount": "abc"}).status_code == 404


def test_own_rows_can_be_edited_and_deleted(ann, bob, session):
    form = {"description": "bob-dinner", "amount": "5", "date": "2026-11-05", "category": "Food"}
    assert bob.browser.post("/expenses/2/edit", data=form).status_code == 302
    assert "bob-dinner" in bob.page("/expenses/")
    for url in ("/expenses/delete/2", "/income/2/delete", "/budgets/2/delete"):
        assert bob.browser.post(url).status_code == 302
    assert {row["user_id"] for row in rows(session)} == {ann.id}


def test_same_budget_category_for_two_people(ann, bob, session):
    bob.browser.post("/budgets/", data={"category": "Food", "monthly_limit": "1"})
    assert {b.user_id: b.monthly_limit for b in session.scalars(select(Budget))} == {ann.id: 55, bob.id: 1}


def test_budget_message_does_not_tell_that_somebody_else_has_one(app, ann, make_user):
    eve = Person(app, "eve", make_user("eve@example.com"), 1)
    eve.browser.post("/budgets/", data={"category": "Food", "monthly_limit": "9"})
    assert "Food budget set to $9.00" in eve.page("/budgets/")


def test_logging_in_as_somebody_else_shows_their_data(app, ann, bob):
    with ann.browser.session_transaction() as session:
        session["_user_id"] = str(bob.id)
    assert "bob-lunch" in ann.page("/expenses/")
    assert "ann-lunch" not in ann.page("/expenses/")


# the repositories, also without the pages

@pytest.mark.parametrize("repository", REPOSITORIES)
def test_a_repository_needs_a_user(session, repository):
    with pytest.raises(TypeError):
        repository(session)
    with pytest.raises(ValueError):
        repository(session, None)  # would otherwise mean "rows without an owner"


@pytest.mark.parametrize("repository", REPOSITORIES)
def test_repository_finds_only_the_users_rows(ann, bob, session, repository):
    session.scalars(select(repository.model)).all()  # ann's row is in memory too, that must not help
    repo = repository(session, bob.id)
    assert [row.user_id for row in repo.list()] == [bob.id]
    assert repo.get(1) is None
    assert repo.delete(1) is False
    assert repo.get(2).user_id == bob.id


def test_update_of_somebody_elses_expense(ann, bob, session):
    before = rows(session)
    stolen = Expense(id=1, description="stolen", amount=1, date="2026-11-05", category="Food")
    assert ExpenseRepository(session, bob.id).update(stolen) is False
    assert rows(session) == before


def test_add_always_uses_the_repositorys_user(ann, bob, session):
    repo = ExpenseRepository(session, bob.id)
    new = lambda: Expense(description="x", amount=1, date="2026-11-05", category="Food", user_id=ann.id)
    repo.add(new())
    repo.add_many([new()])
    assert [e.user_id for e in repo.list() if e.description == "x"] == [bob.id, bob.id]


# import-json

@pytest.fixture
def run_import(app, tmp_path):
    path = tmp_path / "expenses.json"
    path.write_text('[{"description": "imported", "amount": 1, "date": "2026-11-01", "category": "Food"}]')
    return lambda *options: app.test_cli_runner().invoke(args=["import-json", str(path), *options])


def test_import_goes_to_the_chosen_account(ann, bob, run_import):
    assert run_import("--user", " BOB@example.com ").exit_code == 0
    assert "imported" in bob.page("/expenses/")
    assert "imported" not in ann.page("/expenses/")


@pytest.mark.parametrize("options", [[], ["--user", "nobody@example.com"], ["--user", "not an email"], ["--user", ""]])
def test_import_without_a_real_account_imports_nothing(ann, run_import, session, options):
    before = rows(session)
    assert run_import(*options).exit_code != 0
    assert rows(session) == before
