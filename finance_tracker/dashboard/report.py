"""Everything the monthly report shows (US-16). Plain lists in, plain values out.

Nothing here touches Flask, the database or PDF, so it is easy to test. The
dashboard takes its numbers from here too, so the two always match.
"""
from dataclasses import dataclass

from ..categories import CATEGORIES
from ..models import total
from .stats import BudgetProgress, Month, Transaction, budget_progress, percent, recent_transactions


@dataclass(frozen=True)
class CategorySpending:
    category: str
    amount: float
    percent: int  # of the month's spending, rounded


@dataclass(frozen=True)
class MonthReport:
    month: Month
    earned: float
    spent: float
    budgets: list[BudgetProgress]
    by_category: list[CategorySpending]  # same order as the categories list
    transactions: list[Transaction]      # every expense and income, newest first

    @property
    def balance(self):
        """Income minus spending; negative when more was spent than earned."""
        return round(self.earned - self.spent, 2)

    @property
    def is_empty(self):
        """True when nothing was recorded (budgets don't belong to one month)."""
        return not self.transactions

    @property
    def filename(self):
        return f"finance-report-{self.month.param}.pdf"


def spending_by_category(expenses):
    """Categories with nothing spent are left out."""
    groups = {}
    for e in expenses:
        groups.setdefault(e.category, []).append(e)
    # a category not in the list (shouldn't happen) goes last instead of
    # disappearing, so the amounts always add up to the month's spending
    order = {c: i for i, c in enumerate(CATEGORIES)}
    names = sorted(groups, key=lambda c: order.get(c, len(order)))
    # not the rounded total: it can be 0 when the only amount is less than half a cent
    everything = sum(e.amount for e in expenses)
    return [
        CategorySpending(c, total(groups[c]), percent(sum(e.amount for e in groups[c]), everything))
        for c in names
    ]


def build_report(month, expenses, income, budgets):
    """expenses and income are one month's, newest first (as the repositories list them)."""
    return MonthReport(
        month=month,
        earned=total(income),
        spent=total(expenses),
        budgets=budget_progress(budgets, expenses),
        by_category=spending_by_category(expenses),
        transactions=recent_transactions(expenses, income, limit=None),
    )
