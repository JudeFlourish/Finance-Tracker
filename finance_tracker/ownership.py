"""Which account a row belongs to (US-12). Shared by expenses, income and budgets."""
from sqlalchemy import ForeignKey, update
from sqlalchemy.orm import Mapped, mapped_column

from .database import Base


class Owned:
    """Adds user_id to a model."""

    # empty only for data from before accounts existed, until the first account
    # is registered (see claim_unowned). sort_order: last column in the table
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), sort_order=10)


def claim_unowned(session, user_id):
    """Give every row without an owner to this account. Doesn't commit."""
    for mapper in Base.registry.mappers:
        model = mapper.class_
        if issubclass(model, Owned):
            session.execute(update(model).where(model.user_id.is_(None)).values(user_id=user_id))
