"""Made-up data to show the forecast: `flask --app financeapp seed-demo`.

Creates an account with three years of expenses and income up to today, with the
patterns real spending has: rent that stays the same and goes up once a year,
food that slowly costs more, heating that is high every winter, presents in
December, course fees twice a year, and some noise. The same seed gives the
same data every time.
"""
import random
from datetime import date

import click
from flask.cli import with_appcontext

from .auth.repository import UserRepository
from .auth.validation import parse_email, parse_new_password
from .budgets.models import Budget
from .budgets.repository import BudgetRepository
from .dashboard.stats import Month
from .database import db
from .expenses.models import Expense
from .expenses.repository import ExpenseRepository
from .income.models import Income
from .income.repository import IncomeRepository
from .validation import ValidationError

MONTHS = 36
BUDGETS = {"Food": 450, "Utilities": 150, "Entertainment": 120, "Transport": 160}
WINTER = {12: 1.0, 1: 1.0, 2: 0.8, 11: 0.5, 3: 0.4}  # how much extra heating


def _day(month, day):
    last = int(month.end[-2:])
    return f"{month.param}-{min(day, last):02d}"


def demo_month(month, index, rng):
    """Expenses and income of one month; index counts months from the start (0, 1, ...)."""
    expenses, income = [], []

    def spend(description, category, amount, day):
        expenses.append(Expense(description=description, category=category, amount=round(amount, 2),
                                date=_day(month, day)))

    # the same every month, 5% more after a year
    spend("Rent", "Rent", 1200 if index < 12 else 1260, 1)
    # groceries every week, about 1.2% dearer each month, more in December
    for week in range(4):
        festive = 1.3 if month.month == 12 else 1.0
        spend("Groceries", "Food", (70 + index * 0.9) * festive * rng.uniform(0.85, 1.15), 3 + week * 7)
    spend("Eating out", "Food", rng.uniform(20, 60), 18)
    # bus pass and the odd taxi
    spend("Bus pass", "Transport", 95, 2)
    if rng.random() < 0.6:
        spend("Taxi", "Transport", rng.uniform(15, 45), rng.randint(5, 26))
    # power: high in winter
    spend("Electricity", "Utilities", 70 + 110 * WINTER.get(month.month, 0) + rng.uniform(-8, 8), 12)
    spend("Internet", "Utilities", 60, 20)
    # going out, more over the holidays
    spend("Cinema and streaming", "Entertainment", rng.uniform(40, 80) + (90 if month.month == 12 else 0), 22)
    # course fees twice a year
    if month.month in (2, 7):
        spend("Course fees", "Education", 450, 10)
    # the dentist now and then
    if rng.random() < 0.3:
        spend("Pharmacy", "Health", rng.uniform(20, 90), rng.randint(3, 27))
    if month.month == 12:
        spend("Presents", "Other", rng.uniform(200, 300), 15)

    income.append(Income(source="Salary", amount=3800 if index < 12 else 4000, date=_day(month, 1)))
    if rng.random() < 0.5:
        income.append(Income(source="Freelance work", amount=round(rng.uniform(150, 600), 2), date=_day(month, 20)))
    if month.month == 12:
        income.append(Income(source="Year-end bonus", amount=800, date=_day(month, 18)))
    return expenses, income


def demo_data(today, months=MONTHS, seed=7):
    """The full months before today's month, and today's month up to today."""
    rng = random.Random(seed)
    month = Month(today.year, today.month)
    first = month
    for _ in range(months):
        first = first.previous()
    expenses, income = [], []
    current, index = first, 0
    while current != month.next():
        e, i = demo_month(current, index, rng)
        expenses += e
        income += i
        current, index = current.next(), index + 1
    # nothing after today: this month is only half done
    upto = today.isoformat()
    return [e for e in expenses if e.date <= upto], [i for i in income if i.date <= upto]


@click.command("seed-demo")
@click.option("--email", default="demo@example.com", show_default=True, help="Email of the new demo account.")
@click.option("--password", default="demo-password", show_default=True, help="Its password.")
@with_appcontext
def seed_demo_command(email, password):
    """Create an account with three years of made-up data, to show the forecast."""
    users = UserRepository(db.session)
    try:
        email = parse_email(email)
        password = parse_new_password(password, password)
    except ValidationError as error:
        raise click.ClickException(str(error))
    if users.get_by_email(email) is not None:
        raise click.ClickException(f"There is already an account with the email {email}. Nothing was added.")
    user = users.add(email, password)

    expenses, income = demo_data(date.today())
    ExpenseRepository(db.session, user.id).add_many(expenses)
    income_repo = IncomeRepository(db.session, user.id)
    for row in income:
        income_repo.add(row)
    budgets = BudgetRepository(db.session, user.id)
    for category, limit in BUDGETS.items():
        budgets.save(Budget(category=category, monthly_limit=limit))
    click.echo(f"Created {email} (password: {password}) with {len(expenses)} expenses and "
               f"{len(income)} income entries over {MONTHS} months.")


def init_app(app):
    app.cli.add_command(seed_demo_command)
