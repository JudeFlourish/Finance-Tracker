"""Import the old expenses.json into SQLite: `flask --app financeapp import-json expenses.json --user you@example.com`."""
import json

import click
from flask.cli import with_appcontext

from .auth.repository import UserRepository
from .auth.validation import parse_email
from .database import db
from .expenses.repository import ExpenseRepository
from .expenses.validation import validate_expense
from .validation import ValidationError


class ImportFailed(Exception):
    pass


def read_expenses(path):
    """Read and check every expense first, so a bad file imports nothing."""
    try:
        with open(path, encoding="utf-8") as f:
            records = json.load(f)
    except FileNotFoundError:
        raise ImportFailed(f"File not found: {path}")
    except (json.JSONDecodeError, UnicodeDecodeError) as error:
        raise ImportFailed(f"Not valid JSON: {error}")
    if not isinstance(records, list):
        raise ImportFailed("Expected a list of expenses")

    expenses = []
    for number, record in enumerate(records, start=1):
        if not isinstance(record, dict):
            raise ImportFailed(f"Expense {number} is not an object")
        try:
            # same rules as the add form; old ids are dropped, the database makes new ones
            expenses.append(validate_expense(record))
        except ValidationError as error:
            raise ImportFailed(f"Expense {number}: {error}")
    return expenses


@click.command("import-json")
@click.argument("path", type=click.Path(dir_okay=False))
@click.option("--user", "email", required=True, help="Email of the account that gets the expenses.")
@with_appcontext
def import_json_command(path, email):
    """Import expenses from an old expenses.json file into one account."""
    try:
        user = UserRepository(db.session).get_by_email(parse_email(email))
    except ValidationError:
        user = None
    if user is None:
        raise click.ClickException(f"There is no account with the email {email}. Nothing was imported.")
    try:
        expenses = read_expenses(path)
    except ImportFailed as error:
        raise click.ClickException(f"{error}. Nothing was imported.")
    # one transaction: every expense is saved, or none
    count = ExpenseRepository(db.session, user.id).add_many(expenses)
    click.echo(f"Imported {count} expenses for {user.email}.")


def init_app(app):
    app.cli.add_command(import_json_command)
