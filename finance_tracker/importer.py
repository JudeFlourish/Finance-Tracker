"""Import expenses (and income) from JSON: `flask --app financeapp import-json expenses.json --user you@example.com`.

Two formats: the old expenses.json (a list of expenses), or an object with an
"expenses" list and an "income" list.
"""
import json

import click
from flask.cli import with_appcontext

from .auth.repository import UserRepository
from .auth.validation import parse_email
from .database import db
from .expenses.validation import validate_expense
from .income.validation import validate_income
from .repository import OwnedRepository
from .validation import ValidationError


class ImportFailed(Exception):
    pass


FORMATS = 'Expected a list of expenses, or an object with "expenses" and "income" lists'


def _check_all(records, validate, name):
    """Every record through the same rules as the add form; old ids are dropped,
    the database makes new ones."""
    if not isinstance(records, list):
        raise ImportFailed(FORMATS)
    rows = []
    for number, record in enumerate(records, start=1):
        if not isinstance(record, dict):
            raise ImportFailed(f"{name} {number} is not an object")
        try:
            rows.append(validate(record))
        except ValidationError as error:
            raise ImportFailed(f"{name} {number}: {error}")
    return rows


def read_file(path):
    """Read and check everything first, so a bad file imports nothing. Returns (expenses, income)."""
    try:
        with open(path, encoding="utf-8") as f:
            content = json.load(f)
    except FileNotFoundError:
        raise ImportFailed(f"File not found: {path}")
    except (json.JSONDecodeError, UnicodeDecodeError) as error:
        raise ImportFailed(f"Not valid JSON: {error}")
    if isinstance(content, list):
        return _check_all(content, validate_expense, "Expense"), []
    # unknown keys are refused: a typo like "incomes" would otherwise import nothing without a word
    if not isinstance(content, dict) or not content or set(content) - {"expenses", "income"}:
        raise ImportFailed(FORMATS)
    return (_check_all(content.get("expenses", []), validate_expense, "Expense"),
            _check_all(content.get("income", []), validate_income, "Income"))


@click.command("import-json")
@click.argument("path", type=click.Path(dir_okay=False))
@click.option("--user", "email", required=True, help="Email of the account that gets the expenses.")
@with_appcontext
def import_json_command(path, email):
    """Import expenses (and income) from a JSON file into one account."""
    try:
        user = UserRepository(db.session).get_by_email(parse_email(email))
    except ValidationError:
        user = None
    if user is None:
        raise click.ClickException(f"There is no account with the email {email}. Nothing was imported.")
    try:
        expenses, income = read_file(path)
    except ImportFailed as error:
        raise click.ClickException(f"{error}. Nothing was imported.")
    # one transaction: every expense and income is saved, or none
    OwnedRepository(db.session, user.id).add_many(expenses + income)
    message = f"Imported {len(expenses)} expenses"
    if income:
        message += f" and {len(income)} income entries"
    click.echo(f"{message} for {user.email}.")


def init_app(app):
    app.cli.add_command(import_json_command)
