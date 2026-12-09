"""Forecast of the current month (US-17, US-18). Plain lists in, plain values out.

For each category, the month will end with at least what was already spent,
and usually with what the model predicts for a full month. The model (see
methods.py) picks, per category, the method that was most accurate on that
category's past months; with less than 6 months it is the 3-month average.
"""
from dataclasses import dataclass

from ..categories import CATEGORIES
from ..models import total
from . import methods
from .stats import Month

# the window of the simple average, and the default of history_months
HISTORY_MONTHS = 3
# how far back the model reads: three years, so the seasonal methods have a year to learn from and a year to be tested on
MODEL_MONTHS = 36


@dataclass(frozen=True)
class CategoryForecast:
    category: str
    so_far: float
    usual: float         # predicted for a full month
    limit: float | None  # its budget, None without one
    method: str = methods.BASELINE.name
    error: float | None = None  # how far off the method was on past months, in $

    @property
    def expected(self):
        """Never less than what was already spent."""
        return max(self.so_far, self.usual)

    @property
    def over_by(self):
        """How much the budget is expected to be exceeded; 0 when it isn't (or there is none)."""
        if self.limit is None:
            return 0
        return max(0, round(self.expected - self.limit, 2))


@dataclass(frozen=True)
class Accuracy:
    """The whole forecast tested on past months: the model against the 3-month average."""
    months: int
    model_error: float     # off by this much a month on average, in $
    baseline_error: float
    predicted: tuple = ()  # the model's total for each tested month, oldest first

    @property
    def better_by(self):
        """How much smaller the model's error is, in percent (negative: worse)."""
        if not self.baseline_error:
            return 0
        return round((1 - self.model_error / self.baseline_error) * 100)


@dataclass(frozen=True)
class MonthForecast:
    month: Month
    months_used: int  # how many past months of spending the forecast comes from
    categories: list[CategoryForecast]
    income_so_far: float
    income_usual: float
    income_method: str = methods.BASELINE.name
    accuracy: Accuracy | None = None  # None with too little history to test
    # what was really spent and earned in each month before this one, oldest first (for the chart)
    past_spending: tuple = ()
    past_income: tuple = ()

    @property
    def spending_so_far(self):
        return round(sum(c.so_far for c in self.categories), 2)

    @property
    def spending_expected(self):
        return round(sum(c.expected for c in self.categories), 2)

    @property
    def income_expected(self):
        return max(self.income_so_far, self.income_usual)

    @property
    def balance_expected(self):
        return round(self.income_expected - self.spending_expected, 2)

    @property
    def over_budget(self):
        return [c for c in self.categories if c.over_by > 0]


def history_months(month, first_date, count=HISTORY_MONTHS):
    """The full months before month to learn from, newest first.

    None from before the user's first record (first_date, "YYYY-MM-DD"): an
    empty month there means "not using the app yet", not "spent nothing".
    """
    months = []
    previous = month.previous()
    while first_date and len(months) < count and previous.end >= first_date:
        months.append(previous)
        previous = previous.previous()
    return months


def _by_category(expenses):
    groups = {}
    for e in expenses:
        groups.setdefault(e.category, []).append(e)
    return {category: total(entries) for category, entries in groups.items()}


def monthly_series(entries, month, count):
    """The totals of the count full months before month, oldest first, 0 for a month without any."""
    months = []
    previous = month.previous()
    for _ in range(count):
        months.append(previous.param)
        previous = previous.previous()
    months.reverse()
    sums = dict.fromkeys(months, 0.0)
    for e in entries:
        key = e.date[:7]
        if key in sums:
            sums[key] += e.amount
    return [round(sums[m], 2) for m in months]


def check_on_past_months(series_by_category, months=methods.TEST_MONTHS):
    """Forecast each of the last months from only the months before it, with the
    model and with the 3-month average, and compare both with what was really spent.

    The model chooses its methods again every month, without seeing the month it
    forecasts, so the result is fair. None with too little history.
    """
    length = len(next(iter(series_by_category.values()), []))
    if length < methods.MIN_MONTHS_TO_TEST + months:
        return None
    model, baseline, predicted = [], [], []
    for t in range(length - months, length):
        actual = sum(s[t] for s in series_by_category.values())
        forecast = sum(methods.predict(s[:t]).value for s in series_by_category.values())
        predicted.append(round(forecast, 2))
        model.append(abs(forecast - actual))
        baseline.append(abs(sum(methods.average(s[:t]) for s in series_by_category.values()) - actual))
    return Accuracy(months, round(sum(model) / months, 2), round(sum(baseline) / months, 2), tuple(predicted))


@dataclass(frozen=True)
class History:
    """What happened in the full months before this one."""
    entries: list  # expenses, or income
    months: int    # how many months they are from


def build_forecast(month, expenses, income, past_expenses, past_income, budgets):
    """expenses and income are this month's so far; past_expenses and past_income are History.

    Expenses and income have a history each, because someone may have recorded
    income for longer than expenses, or the other way around.
    Returns None without at least one full month of spending history: a guess
    from a few days would be wrong more often than right (rent is paid once, food every day).
    """
    if past_expenses.months < 1:
        return None
    months_used = past_expenses.months
    so_far = _by_category(expenses)
    series = {}
    for e in past_expenses.entries:
        series.setdefault(e.category, []).append(e)
    series = {c: monthly_series(entries, month, months_used) for c, entries in series.items()}
    predicted = {c: methods.predict(s) for c, s in series.items()}
    limits = {b.category: b.monthly_limit for b in budgets}
    income_series = monthly_series(past_income.entries, month, past_income.months)
    income_predicted = methods.predict(income_series) if past_income.months else None

    # every category with spending now or before; unknown ones last, like everywhere
    order = {c: i for i, c in enumerate(CATEGORIES)}
    names = sorted(set(so_far) | set(predicted), key=lambda c: (order.get(c, len(order)), c))
    none = methods.Prediction(0, methods.BASELINE.name, None, None)
    return MonthForecast(
        month=month,
        months_used=months_used,
        categories=[CategoryForecast(c, so_far.get(c, 0), predicted.get(c, none).value, limits.get(c),
                                     predicted.get(c, none).method, predicted.get(c, none).error)
                    for c in names],
        income_so_far=total(income),
        income_usual=income_predicted.value if income_predicted else 0,
        income_method=income_predicted.method if income_predicted else methods.BASELINE.name,
        accuracy=check_on_past_months(series),
        past_spending=tuple(round(sum(month_totals), 2) for month_totals in zip(*series.values())),
        past_income=tuple(income_series),
    )
