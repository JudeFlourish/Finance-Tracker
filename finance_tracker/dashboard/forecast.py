"""Forecast of the current month (US-17). Plain lists in, plain values out.

The method is simple on purpose, because most people have only a few months of
data: for each category, the month will end with at least what was already
spent, and usually with what is spent in an average month (the last 3 full
months). This "average of recent months" is also the benchmark that any better
model would have to beat, so it can later be swapped for one without changing
the page (see build_forecast).
"""
from dataclasses import dataclass

from ..categories import CATEGORIES
from ..models import total
from .stats import Month

# how many full months before this one are averaged
HISTORY_MONTHS = 3


@dataclass(frozen=True)
class CategoryForecast:
    category: str
    so_far: float
    usual: float         # spent in an average month
    limit: float | None  # its budget, None without one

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
class MonthForecast:
    month: Month
    months_used: int  # how many past months the spending averages come from
    categories: list[CategoryForecast]
    income_so_far: float
    income_usual: float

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
    usual = {category: round(amount / months_used, 2) for category, amount in _by_category(past_expenses.entries).items()}
    limits = {b.category: b.monthly_limit for b in budgets}

    # every category with spending now or before; unknown ones last, like everywhere
    order = {c: i for i, c in enumerate(CATEGORIES)}
    names = sorted(set(so_far) | set(usual), key=lambda c: (order.get(c, len(order)), c))
    return MonthForecast(
        month=month,
        months_used=months_used,
        categories=[CategoryForecast(c, so_far.get(c, 0), usual.get(c, 0), limits.get(c)) for c in names],
        income_so_far=total(income),
        income_usual=round(total(past_income.entries) / past_income.months, 2) if past_income.months else 0,
    )
