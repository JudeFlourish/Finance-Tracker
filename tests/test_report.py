"""The monthly report's numbers (US-16)."""
import pytest

from finance_tracker.budgets.models import Budget
from finance_tracker.dashboard.report import CategorySpending, build_report, spending_by_category
from finance_tracker.dashboard.stats import BudgetProgress, Month, Transaction
from finance_tracker.expenses.models import Expense
from finance_tracker.expenses.repository import ExpenseRepository
from finance_tracker.income.models import Income
from finance_tracker.income.repository import IncomeRepository
from finance_tracker.models import total

NOVEMBER = Month(2026, 11)


def expense(amount, category="Food", date="2026-11-05", description="Lunch"):
    return Expense(description=description, amount=amount, date=date, category=category)


def income(amount, date="2026-11-03", source="Salary"):
    return Income(source=source, amount=amount, date=date)


def budget(limit, category="Food"):
    return Budget(category=category, monthly_limit=limit)


def report(expenses=(), incomes=(), budgets=()):
    return build_report(NOVEMBER, list(expenses), list(incomes), list(budgets))


# totals

def test_totals_and_balance():
    r = report([expense(700, "Rent"), expense(12.5)], [income(1500), income(20)])
    assert (r.earned, r.spent, r.balance) == (1520, 712.5, 807.5)


def test_balance_is_negative_when_more_was_spent():
    assert report([expense(700)], [income(200)]).balance == -500


def test_cents_add_up_exactly():
    # in floating point 0.1 + 0.2 is a bit more than 0.3
    r = report([expense(0.1), expense(0.2)], [income(0.3)], [budget(0.3)])
    assert r.spent == 0.3
    assert r.balance == 0
    assert not r.budgets[0].over
    assert r.budgets[0].remaining == 0


def test_balance_itself_is_rounded():
    assert report([expense(0.1)], [income(0.3)]).balance == 0.2


def test_total_is_rounded_to_cents():
    assert total([expense(0.1)] * 3) == 0.3
    assert total([expense(1.1)] * 1000) == 1100
    assert total([]) == 0


# budgets

def test_budgets_show_spent_limit_and_what_is_left():
    r = report([expense(30), expense(20), expense(5, "Transport")], budgets=[budget(40), budget(100, "Rent")])
    assert r.budgets == [BudgetProgress("Food", 40, 50), BudgetProgress("Rent", 100, 0)]
    assert [(b.over, b.remaining) for b in r.budgets] == [(True, -10), (False, 100)]


@pytest.mark.parametrize("spent, over", [(39.99, False), (40, False), (40.01, True)])
def test_budget_is_over_from_one_cent(spent, over):
    assert report([expense(spent)], budgets=[budget(40)]).budgets[0].over is over


# spending by category

def test_categories_in_the_same_order_as_everywhere():
    r = report([expense(1, "Other"), expense(1, "Rent"), expense(2, "Food")])
    assert r.by_category == [
        CategorySpending("Food", 2, 50), CategorySpending("Rent", 1, 25), CategorySpending("Other", 1, 25),
    ]


def test_expenses_of_a_category_are_added_together():
    r = report([expense(0.1), expense(0.2), expense(0.7, "Rent")])
    assert r.by_category == [CategorySpending("Food", 0.3, 30), CategorySpending("Rent", 0.7, 70)]


def test_income_is_not_spending():
    assert report(incomes=[income(1500)]).by_category == []
    assert report([expense(5)], [income(1500)]).by_category == [CategorySpending("Food", 5, 100)]


def test_unknown_category_goes_last_and_still_counts():
    r = report([expense(1, "Pets"), expense(3, "Other")])
    assert [c.category for c in r.by_category] == ["Other", "Pets"]
    assert sum(c.amount for c in r.by_category) == r.spent


def test_amounts_too_small_to_show_do_not_crash():
    assert spending_by_category([expense(0.001)]) == [CategorySpending("Food", 0, 100)]


@pytest.mark.parametrize("amounts, limit", [([1e308, 1e308], 100), ([1e308], 0.01), ([1e308], 1e-300)])
def test_huge_amounts_do_not_crash(amounts, limit):
    r = report([expense(a) for a in amounts], budgets=[budget(limit)])
    assert r.by_category[0].percent == 100
    assert r.budgets[0].percent == 100


# transactions

def test_every_expense_and_income_newest_first():
    r = report([expense(d, date=f"2026-11-{d:02d}") for d in range(30, 0, -1)],
               [income(1, date="2026-11-30"), income(1, date="2026-11-10")])
    assert len(r.transactions) == 32
    dates = [t.date for t in r.transactions]
    assert dates == sorted(dates, reverse=True)


def test_transactions_have_what_the_report_shows():
    r = report([expense(12.5)], [income(1500)])
    assert r.transactions == [
        Transaction("expense", "2026-11-05", "Lunch", "Food", 12.5),
        Transaction("income", "2026-11-03", "Salary", "Income", 1500),
    ]


# empty month

def test_empty_month():
    r = report()
    assert r.is_empty
    assert (r.earned, r.spent, r.balance) == (0, 0, 0)
    assert (r.budgets, r.by_category, r.transactions) == ([], [], [])


def test_budgets_alone_are_still_an_empty_month():
    r = report(budgets=[budget(40)])
    assert r.is_empty
    assert r.budgets == [BudgetProgress("Food", 40, 0)]


@pytest.mark.parametrize("expenses, incomes", [([expense(1)], []), ([], [income(1)])])
def test_one_entry_is_not_empty(expenses, incomes):
    assert not report(expenses, incomes).is_empty


# file name

@pytest.mark.parametrize("month, name", [
    (NOVEMBER, "finance-report-2026-11.pdf"),
    (Month(2026, 3), "finance-report-2026-03.pdf"),
])
def test_filename(month, name):
    assert build_report(month, [], [], []).filename == name


# the dashboard shows the same numbers

@pytest.fixture
def cents(session, user_id):
    expenses = ExpenseRepository(session, user_id)
    expenses.add(expense(0.1))
    expenses.add(expense(0.2))
    IncomeRepository(session, user_id).add(income(0.3))
    session.add(Budget(category="Food", monthly_limit=0.3, user_id=user_id))
    session.commit()


def test_dashboard_never_shows_minus_zero(client, cents):
    page = client.get("/?month=2026-11").text
    balance = page.split("<h2>Balance</h2>")[1].split("</section>")[0]
    assert "-$0.00" not in " ".join(balance.split())
    assert 'class="stat-value negative"' not in balance


def test_dashboard_budget_spent_exactly_is_not_over(client, cents):
    page = client.get("/?month=2026-11").text
    assert "$0.00 left" in page
    assert "$0.00 over" not in page


def test_dashboard_shows_only_five_recent_lines(client, session, user_id):
    repo = ExpenseRepository(session, user_id)
    for day in range(1, 9):
        repo.add(expense(1, date=f"2026-11-{day:02d}", description=f"Day {day}."))
    page = client.get("/?month=2026-11").text
    assert [d for d in range(1, 9) if f"<td>Day {d}.</td>" in page] == [4, 5, 6, 7, 8]
