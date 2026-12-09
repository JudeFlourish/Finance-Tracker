import json

import pytest

from finance_tracker.expenses.models import Expense
from finance_tracker.expenses.repository import ExpenseRepository

# exactly what the old app wrote to expenses.json (json.dump with indent=4)
OLD_FILE = """[
    {
        "id": 1,
        "description": "Lunch",
        "amount": 12.5,
        "date": "2026-11-01",
        "category": "Food"
    },
    {
        "id": 4,
        "description": "Bus",
        "amount": 3.0,
        "date": "2026-11-05",
        "category": "Transport"
    }
]"""


@pytest.fixture
def run_import(app, user_id, tmp_path):
    """Write content to a file and run `flask import-json` on it."""
    def _run(content, name="expenses.json"):
        path = tmp_path / name
        if content is not None:
            path.write_text(content if isinstance(content, str) else json.dumps(content))
        return app.test_cli_runner().invoke(args=["import-json", str(path), "--user", "tester@example.com"])
    return _run


def saved(session, user_id):
    return ExpenseRepository(session, user_id).list(newest_first=False)


def good(**fields):
    record = {"id": 1, "description": "Lunch", "amount": 12.5, "date": "2026-11-01", "category": "Food"}
    record.update(fields)
    return record


def test_imports_old_file_with_same_values(run_import, session, user_id):
    result = run_import(OLD_FILE)
    assert result.exit_code == 0
    assert result.output.strip() == "Imported 2 expenses for tester@example.com."
    assert [e.to_dict() for e in saved(session, user_id)] == [
        {"id": 1, "description": "Lunch", "amount": 12.5, "date": "2026-11-01", "category": "Food", "user_id": 1},
        {"id": 2, "description": "Bus", "amount": 3.0, "date": "2026-11-05", "category": "Transport", "user_id": 1},
    ]


def test_empty_list_imports_nothing(run_import, session, user_id):
    result = run_import([])
    assert result.exit_code == 0
    assert result.output.strip() == "Imported 0 expenses for tester@example.com."
    assert saved(session, user_id) == []


def test_old_ids_are_not_kept(run_import, session, user_id):
    # new ids come from the database, so they never clash with existing rows
    ExpenseRepository(session, user_id).add(Expense(description="Tea", amount=2, date="2026-11-01", category="Food"))
    run_import([good(id=1)])
    assert [e.id for e in saved(session, user_id)] == [1, 2]


def test_unknown_category_becomes_other(run_import, session, user_id):
    run_import([good(category="Pizza")])
    assert saved(session, user_id)[0].category == "Other"


@pytest.mark.parametrize("content, message", [
    (None, "File not found"),
    ("{not json", "Not valid JSON"),
    ('{"id": 1}', "Expected a list of expenses"),
    ('["Lunch"]', "Expense 1 is not an object"),
])
def test_bad_file_imports_nothing(run_import, session, user_id, content, message):
    result = run_import(content)
    assert result.exit_code == 1
    assert message in result.output
    assert "Nothing was imported." in result.output
    assert saved(session, user_id) == []


@pytest.mark.parametrize("bad, message", [
    ({"description": ""}, "Please write a description"),
    ({"description": 123}, "Please write a description"),
    ({"amount": 0}, "Please enter a positive number"),
    ({"amount": "abc"}, "Amount must be a number"),
    ({"amount": True}, "Amount must be a number"),
    ({"amount": None}, "Amount must be a number"),
    ({"date": "2026-02-30"}, "Please enter a valid date"),
    ({"date": 20261105}, "Please enter a valid date"),
])
def test_one_bad_expense_imports_nothing(run_import, session, user_id, bad, message):
    # the third expense is broken, so the two good ones are not saved either
    result = run_import([good(), good(), good(**bad)])
    assert result.exit_code == 1
    assert f"Expense 3: {message}" in result.output
    assert saved(session, user_id) == []


def test_not_utf8_file_imports_nothing(app, tmp_path, session, user_id):
    path = tmp_path / "expenses.json"
    path.write_bytes(b"\xff\xfe\x00")
    result = app.test_cli_runner().invoke(args=["import-json", str(path), "--user", "tester@example.com"])
    assert result.exit_code == 1
    assert "Not valid JSON" in result.output
    assert saved(session, user_id) == []


# expenses and income in one file

def income(**fields):
    record = {"source": "Salary", "amount": 2000, "date": "2026-11-01"}
    record.update(fields)
    return record


def saved_income(session, user_id):
    from finance_tracker.income.repository import IncomeRepository
    return IncomeRepository(session, user_id).list()


def test_imports_expenses_and_income(run_import, session, user_id):
    result = run_import({"expenses": [good(), good(description="Bus")], "income": [income()]})
    assert result.exit_code == 0, result.output
    assert "Imported 2 expenses and 1 income entries" in result.output
    assert [e.description for e in saved(session, user_id)] == ["Lunch", "Bus"]
    assert [(i.source, i.amount, i.user_id) for i in saved_income(session, user_id)] == [("Salary", 2000, user_id)]


def test_only_income(run_import, session, user_id):
    result = run_import({"income": [income()]})
    assert result.exit_code == 0, result.output
    assert saved(session, user_id) == []
    assert len(saved_income(session, user_id)) == 1


@pytest.mark.parametrize("content, message", [
    ({}, "Expected a list of expenses"),
    ({"expenses": [], "incomes": []}, "Expected a list of expenses"),  # a typo is not ignored
    ({"income": {"source": "x"}}, "Expected a list of expenses"),
    ({"income": ["Salary"]}, "Income 1 is not an object"),
    ({"income": [income(source="")]}, "Income 1: Please write where the income came from"),
    ({"income": [income(), income(amount=-5)]}, "Income 2: Please enter a positive number"),
])
def test_bad_income_imports_nothing(run_import, session, user_id, content, message):
    result = run_import({"expenses": [good()], **content} if content else content)
    assert result.exit_code == 1
    assert message in result.output
    assert saved(session, user_id) == []
    assert saved_income(session, user_id) == []
