"""The forecast charts on the dashboard (US-19)."""
from datetime import date

from finance_tracker.budgets.models import Budget
from finance_tracker.charts import forecast_chart_data
from finance_tracker.dashboard import routes
from finance_tracker.dashboard.forecast import History, build_forecast
from finance_tracker.dashboard.stats import Month
from finance_tracker.expenses.models import Expense
from finance_tracker.expenses.repository import ExpenseRepository
from finance_tracker.income.models import Income

DECEMBER = Month(2026, 12)


def months_back(count):
    month, months = DECEMBER, []
    for _ in range(count):
        month = month.previous()
        months.append(month)
    return months


def forecast(count, income_count=None, budgets=()):
    expenses = [Expense(description="x", category="Food", amount=100 + i, date=m.start)
                for i, m in enumerate(months_back(count))]
    income = [Income(source="Salary", amount=2000, date=m.start) for m in months_back(income_count or 0)]
    return build_forecast(DECEMBER, [Expense(description="x", category="Food", amount=50, date="2026-12-02")],
                          [], History(expenses, count), History(income, income_count or 0),
                          [Budget(category=c, monthly_limit=limit) for c, limit in budgets])


def test_past_totals_oldest_first():
    f = forecast(3, income_count=2)
    assert f.past_spending == (102, 101, 100)  # September, October, November
    assert f.past_income == (2000, 2000)


def test_months_end_with_this_months_forecast():
    data = forecast_chart_data(forecast(3, income_count=2))
    assert data["months"] == ["Sep 2026", "Oct 2026", "Nov 2026", "Dec 2026 (forecast)"]
    assert data["spending"] == [102, 101, 100, None]
    # the dashed line starts at November, so it joins the solid one
    assert data["spending_forecast"] == [None, None, 100, 101]
    # income history is shorter: empty at the start
    assert data["income"] == [None, 2000, 2000, None]
    assert data["income_forecast"] == [None, None, 2000, 2000]


def test_at_most_twelve_months():
    data = forecast_chart_data(forecast(30))
    assert len(data["months"]) == 13
    assert data["months"][0] == "Dec 2025"


def test_model_line_only_with_enough_history():
    assert forecast_chart_data(forecast(5))["model_on_past_months"] == []
    data = forecast_chart_data(forecast(30))
    assert len(data["model_on_past_months"]) == 13
    assert data["model_on_past_months"][-1] is None
    assert None not in data["model_on_past_months"][:-1]


def test_categories_with_budgets():
    data = forecast_chart_data(forecast(3, budgets=[("Food", 80)]))
    assert (data["categories"], data["so_far"], data["expected"], data["budgets"]) == (["Food"], [50], [101], [80])


def test_on_the_dashboard(client, session, user_id, monkeypatch):
    monkeypatch.setattr(routes, "_today", lambda: date(2026, 12, 4))
    ExpenseRepository(session, user_id).add(Expense(description="Rent", amount=700, date="2026-11-01", category="Rent"))
    page = client.get("/").text
    assert 'id="forecastLineChart"' in page
    assert 'id="forecastCategoryChart"' in page
    assert '"months": ["Nov 2026", "Dec 2026 (forecast)"]' in page
    # the table is still there
    assert "<th>Method</th>" in page


def test_no_chart_without_a_forecast(client, monkeypatch):
    monkeypatch.setattr(routes, "_today", lambda: date(2026, 12, 4))
    page = client.get("/").text
    assert "forecastLineChart" not in page
    assert "const forecastChart = null;" in page
