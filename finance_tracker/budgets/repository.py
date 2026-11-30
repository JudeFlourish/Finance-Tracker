from ..categories import CATEGORIES
from ..repository import OwnedRepository
from .models import Budget


class BudgetRepository(OwnedRepository):
    """All database access for one user's budgets."""
    model = Budget

    def save(self, budget):
        """Create the category's budget, or change its limit if it already has one.

        There is only ever one budget per user and category (unique in budgets/models.py),
        so setting a budget again is the same as changing it.
        """
        saved = self.get_by_category(budget.category)
        if saved is None:
            self.add(budget)
        else:
            saved.monthly_limit = budget.monthly_limit
            self._commit()

    def get_by_category(self, category):
        return self.session.scalars(self._mine().where(Budget.category == category)).first()

    def list(self):
        """All budgets, in the same order as the categories list."""
        order = {c: i for i, c in enumerate(CATEGORIES)}
        budgets = self.session.scalars(self._mine())
        # a category not in the list (shouldn't happen) goes last instead of crashing
        return sorted(budgets, key=lambda b: order.get(b.category, len(order)))
