"""expenses, income and budgets belong to a user

Revision ID: 0003
Revises: 0002
Create Date: 2026-11-29

Existing rows go to the first account. If there is no account yet they stay
without an owner, and the first one registered gets them (ownership.py).
"""
import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

TABLES = ("expenses", "income", "budgets")


def rebuild_budgets(unique, user_id_column):
    """SQLite can't change a UNIQUE rule, so budgets is copied into a new table.

    By hand and not with batch mode, which would lose AUTOINCREMENT and with it
    the highest id ever used.
    """
    bind = op.get_bind()
    last_id = bind.execute(sa.text("SELECT seq FROM sqlite_sequence WHERE name = 'budgets'")).scalar()
    op.create_table(
        "_new_budgets",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("category", sa.Text(), nullable=False),
        sa.Column("monthly_limit", sa.Float(), nullable=False),
        *user_id_column,
        sa.CheckConstraint("monthly_limit > 0", name=op.f("ck_budgets_limit_positive")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_budgets")),
        unique,
        sqlite_autoincrement=True,
    )
    columns = "id, category, monthly_limit" + (", user_id" if user_id_column else "")
    op.execute(f"INSERT INTO _new_budgets ({columns}) SELECT {columns} FROM budgets")
    op.drop_table("budgets")
    op.rename_table("_new_budgets", "budgets")
    if last_id is not None:
        op.execute("DELETE FROM sqlite_sequence WHERE name = 'budgets'")
        op.execute(f"INSERT INTO sqlite_sequence (name, seq) VALUES ('budgets', {int(last_id)})")


def upgrade():
    for table in TABLES:
        # plain SQL: keeps the table as it is, and SQLite can only add a
        # foreign key together with its column
        op.execute(f"ALTER TABLE {table} ADD COLUMN user_id INTEGER "
                   f"CONSTRAINT fk_{table}_user_id_users REFERENCES users (id)")
        # min() is NULL when there is no account yet
        op.execute(f"UPDATE {table} SET user_id = (SELECT min(id) FROM users)")

    rebuild_budgets(
        sa.UniqueConstraint("user_id", "category", name=op.f("uq_budgets_user_id")),
        [sa.Column("user_id", sa.Integer(),
                   sa.ForeignKey("users.id", name=op.f("fk_budgets_user_id_users")), nullable=True)],
    )

    # SQL never sees two empty user_ids as equal, so the rule above misses them
    op.create_index("idx_budgets_unowned_category", "budgets", ["category"], unique=True,
                    sqlite_where=sa.text("user_id IS NULL"))

    # every list is now "this user's rows by date"
    for table in ("expenses", "income"):
        op.drop_index(f"idx_{table}_date", table_name=table)
        op.create_index(f"idx_{table}_user_date", table, ["user_id", "date"])


def downgrade():
    # without user_id nobody could tell whose rows are whose, and upgrading
    # again would give one person everybody's data
    owners = op.get_bind().execute(sa.text(
        " UNION ".join(f"SELECT user_id FROM {t} WHERE user_id IS NOT NULL" for t in TABLES)
    )).all()
    if len(owners) > 1:
        raise RuntimeError("Can't downgrade: more than one account has data, and it would be mixed together.")

    for table in ("expenses", "income"):
        op.drop_index(f"idx_{table}_user_date", table_name=table)
        op.create_index(f"idx_{table}_date", table, ["date"])
        op.execute(f"ALTER TABLE {table} DROP COLUMN user_id")
    rebuild_budgets(sa.UniqueConstraint("category", name=op.f("uq_budgets_category")), [])
