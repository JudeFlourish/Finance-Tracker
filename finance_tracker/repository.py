"""Base classes for the feature repositories. Only they talk to the database."""
from sqlalchemy import func, select


class Repository:
    """Gets its SQLAlchemy session from outside (db.session), so tests can
    use a temporary database."""

    def __init__(self, session):
        self.session = session

    def _commit(self):
        """One transaction: everything since the last commit is saved, or nothing is."""
        try:
            self.session.commit()
        except Exception:
            # after a failed commit the session can't be used until it is rolled back
            self.session.rollback()
            raise


class OwnedRepository(Repository):
    """A repository that only sees one user's rows (US-12).

    The user is asked for when it is made and every query starts from _mine(),
    so a query can't forget whose data it is. Somebody else's row is treated
    like one that doesn't exist.
    """
    model = None  # set by each repository

    def __init__(self, session, user_id):
        super().__init__(session)
        # None would mean "rows without an owner"
        if user_id is None:
            raise ValueError("a user is needed")
        self.user_id = user_id

    def _mine(self):
        return select(self.model).where(self.model.user_id == self.user_id)

    def add(self, row):
        row.user_id = self.user_id
        self.session.add(row)
        self._commit()
        return row.id  # the database gives the id on commit

    def add_many(self, rows):
        """Insert all of them in one transaction: either every row is saved or none.
        Rows of different tables may be mixed (the importer saves expenses and income together)."""
        for row in rows:
            row.user_id = self.user_id
        self.session.add_all(rows)
        self._commit()
        return len(rows)

    def get(self, row_id):
        # not session.get(), which looks for the id only and would find anyone's row
        return self.session.scalars(self._mine().where(self.model.id == row_id)).first()

    def first_date(self):
        """The date of this user's oldest row, or None. Only for models with a date."""
        return self.session.scalar(select(func.min(self.model.date)).where(self.model.user_id == self.user_id))

    def delete(self, row_id):
        """Returns False when this user has no row with that id."""
        saved = self.get(row_id)
        if saved is None:
            return False
        self.session.delete(saved)
        self._commit()
        return True
