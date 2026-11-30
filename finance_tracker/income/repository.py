from ..repository import OwnedRepository
from .models import Income


class IncomeRepository(OwnedRepository):
    """All database access for one user's income."""
    model = Income

    def list(self, start="", end=""):
        """Newest first. start and end are optional "YYYY-MM-DD" dates, both included,
        so the dashboard can ask for one month."""
        query = self._mine()
        if start:
            query = query.where(Income.date >= start)
        if end:
            query = query.where(Income.date <= end)
        # id as a second sort key keeps income on the same day in a fixed order
        query = query.order_by(Income.date.desc(), Income.id.desc())
        return list(self.session.scalars(query))
