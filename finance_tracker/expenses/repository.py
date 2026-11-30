from sqlalchemy import asc, desc

from ..repository import OwnedRepository
from .filters import ExpenseFilter
from .models import Expense


class ExpenseRepository(OwnedRepository):
    """All database access for one user's expenses."""
    model = Expense

    def add_many(self, expenses):
        """Insert all of them in one transaction: either every row is saved or none."""
        for expense in expenses:
            expense.user_id = self.user_id
        self.session.add_all(expenses)
        self._commit()
        return len(expenses)

    def update(self, expense):
        """Save expense's values onto the stored expense with the same id.
        Returns False when this user has no expense with that id."""
        saved = self.get(expense.id)
        if saved is None:
            return False
        saved.description = expense.description
        saved.amount = expense.amount
        saved.date = expense.date
        saved.category = expense.category
        self._commit()  # SQLAlchemy sees which attributes changed and writes the UPDATE
        return True

    def list(self, expense_filter=ExpenseFilter(), newest_first=True):
        order = desc if newest_first else asc
        query = (
            self._mine()
            .where(*expense_filter.conditions())
            # id as a second sort key keeps expenses on the same day in a fixed order
            .order_by(order(Expense.date), order(Expense.id))
        )
        return list(self.session.scalars(query))
