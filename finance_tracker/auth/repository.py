from sqlalchemy import func, select

from ..ownership import claim_unowned
from ..repository import Repository
from .models import User
from .passwords import check_password, hash_password, waste_a_check


class UserRepository(Repository):
    """All database access for user accounts."""

    def add(self, email, password):
        """Create an account and return it. The password is hashed here, so a
        plain password can never reach the database by mistake.

        The first account also gets the data from before accounts existed, in
        the same transaction: the account and its data are saved together."""
        user = User(email=email, password_hash=hash_password(password))
        self.session.add(user)
        try:
            self.session.flush()  # sends the INSERT, so the user has an id
            if user.id == self.first_id():
                claim_unowned(self.session, user.id)
        except Exception:
            self.session.rollback()
            raise
        self._commit()
        return user

    def first_id(self):
        """The id of the oldest account, or None when there is none."""
        return self.session.scalar(select(func.min(User.id)))

    def get(self, user_id):
        return self.session.get(User, user_id)

    def get_by_email(self, email):
        # the email column is NOCASE, so any mix of upper and lower case matches
        return self.session.scalars(select(User).where(User.email == email)).first()

    def authenticate(self, email, password):
        """The user with this email and password, or None.

        Gives no hint which one was wrong: an unknown email and a wrong password
        both return None, after the same amount of work.
        """
        user = self.get_by_email(email)
        if user is None:
            waste_a_check(password)
            return None
        return user if check_password(user.password_hash, password) else None

    def change_password(self, user_id, current, new):
        """Save a new password, but only when current is the right one.
        Returns False, and changes nothing, when it isn't."""
        user = self.get(user_id)
        if user is None or not check_password(user.password_hash, current):
            return False
        user.password_hash = hash_password(new)
        self._commit()
        return True
