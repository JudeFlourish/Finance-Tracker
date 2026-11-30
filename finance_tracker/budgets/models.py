from sqlalchemy import CheckConstraint, Float, Index, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from ..database import db
from ..ownership import Owned


# not an Entry: a budget is a limit per month, it has no date of its own.
# No link to expenses either: removing a budget never touches any expense.
class Budget(Owned, db.Model):
    __tablename__ = "budgets"
    __table_args__ = (
        CheckConstraint("monthly_limit > 0", name="limit_positive"),
        # one monthly spending limit per user and category
        UniqueConstraint("user_id", "category"),
        # SQL never sees two empty user_ids as equal, so budgets without an owner need their own rule
        Index("idx_budgets_unowned_category", "category", unique=True, sqlite_where=text("user_id IS NULL")),
        {"sqlite_autoincrement": True},
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    category: Mapped[str] = mapped_column(Text)
    monthly_limit: Mapped[float] = mapped_column(Float)
