"""Forecast of the current month (US-17)."""
from datetime import date

import pytest

from finance_tracker.budgets.models import Budget
from finance_tracker.dashboard import routes
from finance_tracker.dashboard.forecast import (
    HISTORY_MONTHS, CategoryForecast, History, build_forecast, history_months,
)
from finance_tracker.dashboard.stats import Month
from finance_tracker.expenses.models import Expense
from finance_tracker.expenses.repository import ExpenseRepository
from finance_tracker.income.models import Income
from finance_tracker.income.repository import IncomeRepository

DECEMBER = Month(2026, 12)


def expense(amount, category="Food", date="2026-12-05"):
    return Expense(description="x", amount=amount, date=date, category=category)


def salary(amount, date="2026-12-01"):
    return Income(source="Salary", amount=amount, date=date)


def forecast(expenses=(), income=(), past_expenses=(), past_income=(), budgets=(), months=3, income_months=None):
    budgets = [Budget(category=c, monthly_limit=limit) for c, limit in budgets]
    return build_forecast(DECEMBER, list(expenses), list(income), History(list(past_expenses), months),
                          History(list(past_income), months if income_months is None else income_months), budgets)


# which months are used

@pytest.mark.parametrize("first_date, expected", [
    (None, []),
    ("2026-12-02", []),                                   # started this month
    ("2026-11-30", [Month(2026, 11)]),                    # one day in November still counts November
    ("2026-10-01", [Month(2026, 11), Month(2026, 10)]),
    ("2020-01-01", [Month(2026, 11), Month(2026, 10), Month(2026, 9)]),
])
def test_history_months(first_date, expected):
    assert history_months(DECEMBER, first_date) == expected


def test_history_crosses_the_year():
    assert history_months(Month(2027, 1), "2000-01-01") == [Month(2026, 12), Month(2026, 11), Month(2026, 10)]
    assert HISTORY_MONTHS == 3


# the numbers

def test_no_forecast_without_a_full_month_of_history():
    assert forecast([expense(10)], months=0) is None


def test_usual_month_is_the_average_of_the_history():
    f = forecast(past_expenses=[expense(300, date="2026-11-10"), expense(90, date="2026-10-10")])
    assert f.categories == [CategoryForecast("Food", 0, 130, None)]  # (300 + 90 + 0) / 3


def test_expected_is_never_less_than_what_was_spent():
    f = forecast([expense(500)], past_expenses=[expense(300, date="2026-11-10")], months=1)
    assert f.categories[0].expected == 500


def test_expected_is_the_usual_month_when_less_was_spent_so_far():
    f = forecast([expense(100)], past_expenses=[expense(300, date="2026-11-10")], months=1)
    assert f.categories[0].expected == 300


def test_categories_from_this_month_and_the_past_in_the_usual_order():
    f = forecast([expense(5, "Other"), expense(5, "Pets")], past_expenses=[expense(900, "Rent", "2026-11-01")], months=1)
    assert [c.category for c in f.categories] == ["Rent", "Other", "Pets"]


def test_totals_and_balance():
    f = forecast([expense(100), expense(700, "Rent")], [salary(1000)],
                 [expense(300, date="2026-11-10"), expense(700, "Rent", "2026-11-01")], [salary(2000, "2026-11-01")], months=1)
    assert (f.spending_so_far, f.spending_expected) == (800, 1000)
    assert (f.income_so_far, f.income_expected) == (1000, 2000)
    assert f.balance_expected == 1000


def test_income_has_its_own_number_of_months():
    f = forecast(past_expenses=[expense(30, date="2026-11-10")], past_income=[salary(3000, "2026-09-01")],
                 months=1, income_months=3)
    assert (f.categories[0].usual, f.income_usual) == (30, 1000)


def test_no_income_history_means_no_usual_income():
    assert forecast([], [salary(50)], months=1, income_months=0).income_expected == 50


def test_balance_can_be_negative():
    assert forecast([expense(500)], [salary(200)], months=1).balance_expected == -300


def test_cents_are_rounded():
    f = forecast([expense(0.1), expense(0.2)], past_expenses=[expense(1, date="2026-11-01")])
    assert f.categories[0].usual == 0.33
    assert f.spending_so_far == 0.3


# budgets

@pytest.mark.parametrize("past, limit, over", [(300, 250, 50), (300, 300, 0), (300, 400, 0)])
def test_over_budget(past, limit, over):
    f = forecast(past_expenses=[expense(past, date="2026-11-10")], budgets=[("Food", limit)], months=1)
    assert f.categories[0].over_by == over
    assert f.over_budget == ([f.categories[0]] if over else [])


def test_category_without_budget_is_never_over():
    assert forecast([expense(10 ** 6)], months=1).over_budget == []


# on the dashboard

TODAY = date(2026, 12, 4)


@pytest.fixture
def today(monkeypatch):
    monkeypatch.setattr(routes, "_today", lambda: TODAY)


@pytest.fixture
def history(session, user_id):
    expenses = ExpenseRepository(session, user_id)
    for month in ("09", "10", "11"):
        expenses.add(Expense(description="Rent", amount=700, date=f"2026-{month}-01", category="Rent"))
        expenses.add(Expense(description="Food", amount=300, date=f"2026-{month}-15", category="Food"))
        IncomeRepository(session, user_id).add(Income(source="Salary", amount=2000, date=f"2026-{month}-01"))
    expenses.add(Expense(description="Too old", amount=9999, date="2026-08-15", category="Food"))
    expenses.add(Expense(description="Lunch", amount=50, date="2026-12-02", category="Food"))
    session.add(Budget(category="Food", monthly_limit=200, user_id=user_id))
    session.commit()


def section(page):
    return " ".join(page.split("<h2>Forecast for")[1].split("</section>")[0].split())


def test_dashboard_shows_the_forecast(client, today, history):
    shown = section(client.get("/").text)
    assert shown.startswith("December 2026</h2>")
    assert "your last 4 full months;" in shown  # August too, but the average is of the last 3
    assert "Spending <strong>$1000.00</strong> <span class=\"hint\">($50.00 so far)</span>" in shown
    assert "Income <strong class=\"income\">$2000.00</strong>" in shown
    assert "Balance <strong class=\"income\">$1000.00</strong>" in shown
    assert "Food: expected $300.00, $100.00 over its budget" in shown
    assert '>Rent</td> <td class="right">$0.00</td> <td class="right">$700.00</td> <td class="right">$700.00</td>' in shown


def test_older_months_are_not_used(client, today, history):
    assert "9999" not in section(client.get("/").text)


def test_only_for_the_current_month(client, today, history):
    assert "Forecast for" not in client.get("/?month=2026-11").text
    assert "Forecast for" not in client.get("/?month=2027-01").text
    assert "Forecast for December 2026" in client.get("/?month=2026-12").text


def test_new_user_is_told_to_wait(client, today):
    assert "needs at least one full month of your data" in section(client.get("/").text)


def test_one_month_of_history_says_so(client, today, session, user_id):
    ExpenseRepository(session, user_id).add(Expense(description="Rent", amount=700, date="2026-11-30", category="Rent"))
    shown = section(client.get("/").text)
    assert "your last 1 full month;" in shown
    assert "Spending <strong>$700.00</strong>" in shown


def test_old_income_does_not_lower_the_usual_spending(client, today, session, user_id):
    # income since 2021, expenses only since November: September and October are
    # "not using the app for expenses yet", not "spent nothing"
    IncomeRepository(session, user_id).add(Income(source="Gift", amount=300, date="2021-03-20"))
    ExpenseRepository(session, user_id).add(Expense(description="Rent", amount=700, date="2026-11-01", category="Rent"))
    shown = section(client.get("/").text)
    assert "your last 1 full month;" in shown
    assert "Spending <strong>$700.00</strong>" in shown
    assert "Income <strong class=\"income\">$0.00</strong>" in shown


def test_old_expenses_do_not_lower_the_usual_income(client, today, session, user_id):
    ExpenseRepository(session, user_id).add(Expense(description="Rent", amount=700, date="2020-01-01", category="Rent"))
    IncomeRepository(session, user_id).add(Income(source="Salary", amount=2000, date="2026-11-01"))
    assert "Income <strong class=\"income\">$2000.00</strong>" in section(client.get("/").text)


def test_not_worked_out_for_other_months(client, today, history, monkeypatch):
    def fail(*args):
        raise AssertionError("forecast for another month")
    monkeypatch.setattr(routes, "_forecast", fail)
    assert client.get("/?month=2026-11").status_code == 200


def test_only_your_own_data(app, today, history, make_user):
    other = app.test_client()
    with other.session_transaction() as s:
        s["_user_id"] = str(make_user("bob@example.com"))
    assert "needs at least one full month" in section(other.get("/").text)


def test_first_date_is_per_user(session, user_id, make_user):
    ExpenseRepository(session, user_id).add(Expense(description="a", amount=1, date="2026-05-05", category="Food"))
    assert ExpenseRepository(session, user_id).first_date() == "2026-05-05"
    assert ExpenseRepository(session, make_user("bob@example.com")).first_date() is None
