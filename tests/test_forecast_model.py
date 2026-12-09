"""The forecasting model (US-18): the methods, choosing one by backtest, and the demo data."""
from datetime import date

import pytest

from finance_tracker.auth.repository import UserRepository
from finance_tracker.budgets.repository import BudgetRepository
from finance_tracker.dashboard import methods, routes
from finance_tracker.dashboard.forecast import History, build_forecast, check_on_past_months, monthly_series
from finance_tracker.dashboard.stats import Month
from finance_tracker.demo import demo_data
from finance_tracker.expenses.models import Expense
from finance_tracker.expenses.repository import ExpenseRepository

DECEMBER = Month(2026, 12)
TODAY = date(2026, 12, 9)

# January to November of three years, December 4 times as much; the next month is December
SEASONAL = ([100] * 11 + [400]) * 2 + [100] * 11
RISING = [100 + 10 * i for i in range(24)]


# the methods

def test_average_of_the_last_three():
    assert methods.average([1, 100, 200, 300]) == 200
    assert methods.average([30]) == 30


def test_smoothing_follows_newer_months_more():
    assert methods.smoothing(0.5)([0, 0, 100]) == 50
    assert methods.smoothing(0.9)([0, 0, 100]) > methods.smoothing(0.1)([0, 0, 100])


def test_trend_carries_a_rise_on_but_damped():
    assert 330 < methods.trend(0.8, 0.4)(RISING) < 340  # the next is 340, damping keeps it a little lower
    assert methods.trend(0.5, 0.2)([1, 2]) is None


def test_seasonal_methods_need_enough_months():
    assert methods.same_month_last_year(SEASONAL) == 400
    assert methods.same_month_last_year([1] * 11) is None
    assert methods.last_year_and_recent_change([1] * 14) is None
    # a year later everything costs 50 more
    assert methods.last_year_and_recent_change([100] * 3 + [400] + [100] * 8 + [150] * 3) == 450


def test_backtest_is_the_mean_absolute_error():
    # each month forecast from the 3 before it: 30 vs 60 is off by 30, 40 vs 40 by 0
    assert methods.backtest(methods.BASELINE, [30, 30, 30, 60, 40], months=2) == 15
    assert methods.backtest(methods.METHODS[-1], [1] * 10, months=2) is None  # can't forecast those


# choosing

def test_few_months_use_the_average_without_a_test():
    p = methods.predict([100, 200, 300, 400, 500])
    assert (p.value, p.method, p.error) == (400, "3-month average", None)


def test_a_steady_series_keeps_the_average():
    p = methods.predict([500] * 12)
    assert (p.value, p.method, p.error, p.baseline_error) == (500, "3-month average", 0, 0)


def test_a_season_is_found():
    p = methods.predict(SEASONAL)
    assert p.method in ("Same month last year", "Last year + recent change")
    assert p.value == 400
    assert p.error < p.baseline_error


def test_a_trend_is_found():
    p = methods.predict(RISING)
    assert p.method == "Trend"
    assert p.error < p.baseline_error


def test_never_negative():
    assert methods.predict([500, 400, 300, 200, 100, 0, 0, 0]).value >= 0


# the forecast with the model

def test_monthly_series_fills_empty_months_with_zero():
    entries = [Expense(amount=5, date="2026-11-03"), Expense(amount=7, date="2026-11-20"),
               Expense(amount=1, date="2026-09-01"), Expense(amount=99, date="2026-12-01")]
    assert monthly_series(entries, DECEMBER, 3) == [1, 0, 12]


def _seasonal_expenses():
    """36 months of food, every December 4 times as much."""
    rows, month = [], DECEMBER
    for _ in range(36):
        month = month.previous()
        rows.append(Expense(description="x", category="Food", date=month.start,
                            amount=400 if month.month == 12 else 100))
    return rows


def test_build_forecast_uses_the_best_method_per_category():
    f = build_forecast(DECEMBER, [], [], History(_seasonal_expenses(), 36), History([], 0), [])
    food = f.categories[0]
    assert (food.usual, food.expected) == (400, 400)
    assert food.method in ("Same month last year", "Last year + recent change")
    assert f.accuracy.model_error < f.accuracy.baseline_error
    assert f.accuracy.better_by == 100


def test_accuracy_needs_enough_months():
    assert check_on_past_months({"Food": [1] * 17}) is None
    assert check_on_past_months({"Food": [1] * 18}).months == 12


def test_accuracy_never_sees_the_month_it_tests(monkeypatch):
    seen = []
    real = methods.predict
    monkeypatch.setattr(methods, "predict", lambda s: seen.append(len(s)) or real(s))
    check_on_past_months({"Food": [1] * 20}, months=3)
    assert seen == [17, 18, 19]


# demo data

def test_demo_data_is_the_same_every_time_and_ends_today():
    expenses, income = demo_data(TODAY)
    again, _ = demo_data(TODAY)
    assert [(e.date, e.amount) for e in expenses] == [(e.date, e.amount) for e in again]
    assert max(e.date for e in expenses + income) <= "2026-12-09"
    assert min(e.date for e in expenses) == "2023-12-01"
    assert all(e.amount > 0 for e in expenses + income)


def test_seed_demo_creates_an_account_with_data(app, monkeypatch):
    runner = app.test_cli_runner()
    result = runner.invoke(args=["seed-demo", "--email", "Demo@Example.com"])
    assert result.exit_code == 0, result.output
    assert "demo@example.com" in result.output
    with app.app_context():
        from finance_tracker.database import db
        user = UserRepository(db.session).authenticate("demo@example.com", "demo-password")
        assert user is not None
        assert len(ExpenseRepository(db.session, user.id).list()) > 300
        assert len(BudgetRepository(db.session, user.id).list()) == 4
    # a second time changes nothing
    again = runner.invoke(args=["seed-demo"])
    assert again.exit_code != 0
    assert "already an account" in again.output


def test_seed_demo_refuses_a_short_password(app):
    result = app.test_cli_runner().invoke(args=["seed-demo", "--password", "short"])
    assert result.exit_code != 0
    assert "at least 8 characters" in result.output


def test_dashboard_shows_methods_and_accuracy(app, monkeypatch):
    monkeypatch.setattr(routes, "_today", lambda: TODAY)
    monkeypatch.setattr("finance_tracker.demo.date", type("D", (), {"today": staticmethod(lambda: TODAY)}))
    assert app.test_cli_runner().invoke(args=["seed-demo"]).exit_code == 0
    client = app.test_client()
    with app.app_context():
        from finance_tracker.database import db
        user = UserRepository(db.session).get_by_email("demo@example.com")
    with client.session_transaction() as s:
        s["_user_id"] = str(user.id)
    page = " ".join(client.get("/").text.split())
    assert "Tested on your last 12 months, without seeing them" in page
    assert "Same month last year" in page
    assert "<th>Method</th>" in page


@pytest.mark.parametrize("months", [1, 5])
def test_short_history_has_no_accuracy_line(months):
    rows = [Expense(description="x", category="Food", date=m.start, amount=100)
            for m in [Month(2026, 12 - i) for i in range(1, months + 1)]]
    assert build_forecast(DECEMBER, [], [], History(rows, months), History([], 0), []).accuracy is None
