"""Every expense, income and budget belongs to an account (US-12)."""
import re
import sqlite3

import pytest
from flask_migrate import downgrade, upgrade
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, OperationalError

from conftest import PASSWORD
from finance_tracker import create_app
from finance_tracker.auth.repository import UserRepository
from finance_tracker.budgets.models import Budget
from finance_tracker.database import db
from finance_tracker.expenses.models import Expense
from finance_tracker.income.models import Income
from finance_tracker.ownership import claim_unowned

MODELS = [Expense, Income, Budget]


def one_of_each(**fields):
    return [
        Expense(description="Lunch", amount=12.5, date="2026-11-05", category="Food", **fields),
        Income(source="Salary", amount=1500, date="2026-11-01", **fields),
        Budget(category="Food", monthly_limit=300, **fields),
    ]


def owners(session):
    session.expire_all()
    return [row.user_id for model in MODELS for row in session.scalars(select(model))]


# the first account gets the data from before accounts existed

def test_first_account_gets_the_data_without_an_owner(session):
    session.add_all(one_of_each())
    session.commit()
    ann = UserRepository(session).add("ann@example.com", PASSWORD)
    assert owners(session) == [ann.id] * 3


def test_second_account_gets_nothing(session, make_user):
    make_user("ann@example.com")
    session.add_all(one_of_each())
    session.commit()
    UserRepository(session).add("bob@example.com", PASSWORD)
    assert owners(session) == [None] * 3


def test_claiming_never_takes_rows_that_have_an_owner(session, make_user):
    ann, bob = make_user("ann@example.com"), make_user("bob@example.com")
    session.add_all(one_of_each(user_id=ann))
    claim_unowned(session, bob)
    session.commit()
    assert owners(session) == [ann] * 3


def test_if_claiming_fails_there_is_no_account_either(session, monkeypatch):
    def broken(*args):
        raise RuntimeError("stop")
    monkeypatch.setattr("finance_tracker.auth.repository.claim_unowned", broken)
    repo = UserRepository(session)
    with pytest.raises(RuntimeError):
        repo.add("ann@example.com", PASSWORD)
    assert repo.first_id() is None


# new rows

def test_rows_added_on_the_pages_belong_to_the_logged_in_user(client, session):
    client.post("/expenses/add", data={"description": "Lunch", "amount": "1", "category": "Food", "user_id": "99"})
    client.post("/income/", data={"source": "Salary", "amount": "1", "user_id": "99"})
    client.post("/budgets/", data={"category": "Food", "monthly_limit": "1", "user_id": "99"})
    assert owners(session) == [1, 1, 1]  # account 1 is logged in; a typed user_id is ignored


def test_editing_keeps_the_owner(client, session):
    client.post("/expenses/add", data={"description": "Lunch", "amount": "1", "category": "Food"})
    client.post("/expenses/1/edit", data={"description": "Brunch", "amount": "2", "category": "Food"})
    client.post("/budgets/", data={"category": "Food", "monthly_limit": "1"})
    client.post("/budgets/", data={"category": "Food", "monthly_limit": "2"})
    assert owners(session) == [1, 1]


@pytest.mark.parametrize("accounts, owner", [(0, None), (2, 1)])
def test_import_json_belongs_to_the_first_account(app, session, make_user, tmp_path, accounts, owner):
    for number in range(accounts):
        make_user(f"user{number}@example.com")
    path = tmp_path / "expenses.json"
    path.write_text('[{"description": "Lunch", "amount": 1, "date": "2026-11-01", "category": "Food"}]')
    assert app.test_cli_runner().invoke(args=["import-json", str(path)]).exit_code == 0
    assert owners(session) == [owner]


# database rules

@pytest.mark.parametrize("number", [0, 1, 2])
def test_owner_has_to_exist(session, number):
    session.add(one_of_each(user_id=99)[number])
    with pytest.raises(IntegrityError):
        session.commit()


def test_account_with_data_cannot_be_deleted(session, make_user):
    ann = make_user()
    session.add_all(one_of_each(user_id=ann))
    session.commit()
    session.delete(UserRepository(session).get(ann))
    with pytest.raises(IntegrityError):
        session.commit()


def test_two_users_can_have_the_same_budget_but_one_user_cannot(session, make_user):
    for user in (make_user("ann@example.com"), make_user("bob@example.com")):
        session.add(Budget(category="Food", monthly_limit=300, user_id=user))
    session.commit()
    session.add(Budget(category="Food", monthly_limit=100, user_id=1))
    with pytest.raises(IntegrityError):
        session.commit()


# migration 0003

class Database:
    """A database at 0002 with data, where the highest id of each table was deleted."""

    def __init__(self, path, accounts):
        self.path = path
        self.app = create_app({"TESTING": True, "DATABASE": str(path)})
        self.migrate(upgrade, "0002")
        self.sql("".join(f"INSERT INTO users (email, password_hash) VALUES ('u{i}@x.com', 'h');" for i in range(accounts)) + """
            INSERT INTO expenses VALUES (3, 'Lunch', 'Food', 12.5, '2026-11-05'), (9, 'Gone', 'Food', 1, '2026-11-05');
            INSERT INTO income VALUES (2, 'Salary', 1500, '2026-11-01'), (8, 'Gone', 1, '2026-11-01');
            INSERT INTO budgets VALUES (4, 'Food', 300), (7, 'Rent', 1);
            DELETE FROM expenses WHERE id = 9; DELETE FROM income WHERE id = 8; DELETE FROM budgets WHERE id = 7;
        """)

    def migrate(self, command, revision):
        with self.app.app_context():
            command(revision=revision)
            db.engine.dispose()

    def sql(self, script):
        conn = sqlite3.connect(self.path)
        conn.executescript(script)
        conn.close()

    def rows(self, query):
        conn = sqlite3.connect(self.path)
        rows = conn.execute(query).fetchall()
        conn.close()
        return rows

    def everything(self):
        conn = sqlite3.connect(self.path)
        # every row, rule and index; the order of the rules inside a table and
        # quotes around its name don't matter
        dump = [sorted(re.split(r",\s*\n|\n", line.replace('"', ""))) for line in conn.iterdump()]
        conn.close()
        return sorted([part.strip(" ,\t") for part in parts] for parts in dump)


@pytest.fixture
def old(tmp_path):
    return lambda accounts=1: Database(tmp_path / "old.db", accounts)


@pytest.mark.parametrize("accounts, owner", [(0, None), (1, 1), (3, 1)])
def test_upgrade_keeps_every_row_and_gives_it_to_the_first_account(old, accounts, owner):
    data = old(accounts)
    data.migrate(upgrade, "0003")
    assert data.rows("SELECT id, description, category, amount, date, user_id FROM expenses") == [
        (3, "Lunch", "Food", 12.5, "2026-11-05", owner)]
    assert data.rows("SELECT id, source, amount, date, user_id FROM income") == [(2, "Salary", 1500, "2026-11-01", owner)]
    assert data.rows("SELECT id, category, monthly_limit, user_id FROM budgets") == [(4, "Food", 300, owner)]
    assert data.rows("PRAGMA foreign_key_check") == []


def test_upgrade_never_reuses_a_deleted_id(old):
    data = old()
    data.migrate(upgrade, "0003")
    data.sql("""INSERT INTO expenses (description, category, amount, date) VALUES ('New', 'Food', 1, '2026-11-06');
                INSERT INTO income (source, amount, date) VALUES ('New', 1, '2026-11-06');
                INSERT INTO budgets (category, monthly_limit) VALUES ('Rent', 1);""")
    assert [data.rows(f"SELECT max(id) FROM {t}")[0][0] for t in ("expenses", "income", "budgets")] == [10, 9, 8]


@pytest.mark.parametrize("accounts", [0, 1, 3])
def test_down_and_up_again_is_the_same_database(old, accounts):
    data = old(accounts)
    before = data.everything()
    data.migrate(upgrade, "0003")
    after = data.everything()
    data.migrate(downgrade, "0002")
    assert data.everything() == before
    data.migrate(upgrade, "0003")
    assert data.everything() == after


def test_downgrade_refuses_to_mix_two_accounts(old):
    data = old(2)
    data.migrate(upgrade, "0003")
    data.sql("INSERT INTO budgets (category, monthly_limit, user_id) VALUES ('Rent', 1, 2)")
    before = data.everything()
    with pytest.raises(SystemExit):
        data.migrate(downgrade, "0002")
    assert data.everything() == before


def test_failed_upgrade_undoes_everything(old):
    # the name the budgets copy needs is taken, so it fails after expenses and income are changed
    data = old()
    data.sql("CREATE TABLE _new_budgets (x)")
    before = data.everything()
    with pytest.raises(OperationalError, match="_new_budgets already exists"):
        data.migrate(upgrade, "0003")
    assert data.everything() == before

    data.sql("DROP TABLE _new_budgets")
    data.migrate(upgrade, "0003")
    assert data.rows("SELECT user_id FROM expenses") == [(1,)]
