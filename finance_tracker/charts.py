"""Data for the charts. The drawing itself is done in script.js.

Plain function, no Flask or database, so it can be tested on its own.
"""
import calendar

from .categories import CATEGORIES, COLORS

# how many months before this one the forecast chart shows
FORECAST_CHART_MONTHS = 12


def chart_data(expenses):
    # pie chart: total per category, same order as the categories list,
    # categories with nothing spent are left out
    by_category = {}
    for e in expenses:
        by_category[e.category] = by_category.get(e.category, 0) + e.amount
    pie_labels = [c for c in CATEGORIES if by_category.get(c, 0) > 0]

    # bar chart: total per day, oldest day first
    by_date = {}
    for e in expenses:
        by_date[e.date] = by_date.get(e.date, 0) + e.amount
    bar_labels = sorted(by_date)

    return {
        "pie_labels": pie_labels,
        "pie_values": [by_category[c] for c in pie_labels],
        "pie_colors": [COLORS[c] for c in pie_labels],
        "bar_labels": bar_labels,
        "bar_values": [by_date[d] for d in bar_labels],
    }


def _last(values, count):
    """The last count values, with None in front when there are fewer."""
    values = list(values)[-count:] if count else []
    return [None] * (count - len(values)) + values


def forecast_chart_data(forecast):
    """The forecast as two charts: income and spending month by month, ending
    with this month's forecast, and this month per category."""
    count = min(FORECAST_CHART_MONTHS, len(forecast.past_spending))
    months, month = [], forecast.month
    for _ in range(count):
        month = month.previous()
        months.append(month)
    months.reverse()

    def line(past, expected):
        # the dashed forecast line starts at the last real month, so the two join up
        actual = _last(past, count) + [None]
        ahead = [None] * (count + 1)
        ahead[-1] = expected
        if count and actual[count - 1] is not None:
            ahead[count - 1] = actual[count - 1]
        return actual, ahead

    spending, spending_ahead = line(forecast.past_spending, forecast.spending_expected)
    income, income_ahead = line(forecast.past_income, forecast.income_expected)
    # what the model would have said for past months, without seeing them
    tested = forecast.accuracy.predicted if forecast.accuracy else ()
    model = _last(tested, count) + [None] if tested else []

    categories = forecast.categories
    return {
        "months": [f"{calendar.month_abbr[m.month]} {m.year}" for m in months]
        + [f"{calendar.month_abbr[forecast.month.month]} {forecast.month.year} (forecast)"],
        "spending": spending,
        "spending_forecast": spending_ahead,
        "income": income,
        "income_forecast": income_ahead,
        "model_on_past_months": model,
        "categories": [c.category for c in categories],
        "so_far": [c.so_far for c in categories],
        "expected": [c.expected for c in categories],
        "budgets": [c.limit for c in categories],
    }
