"""Home dashboard: one month at a glance (US-04, US-05), and its PDF report (US-16).

Only reads, through the other features' repositories. It never queries the database itself;
the quick-add forms post to the expenses and income pages, which send the
user back here with the hidden "next" field.
"""
from datetime import date

from flask import Blueprint, Response, render_template, request
from flask_login import current_user

from ..budgets.repository import BudgetRepository
from ..categories import CATEGORIES, COLORS
from ..charts import chart_data
from ..database import db
from ..expenses.filters import ExpenseFilter
from ..expenses.repository import ExpenseRepository
from ..income.repository import IncomeRepository
from . import stats
from .pdf import render_pdf
from .report import build_report

bp = Blueprint("dashboard", __name__)

# how many lines "recent activity" shows
RECENT = 5


def _month_from_url(today):
    # a missing or broken month is the current month
    return stats.parse_month(request.args.get("month"), today)


def _load(month):
    """The logged-in user's expenses and income of that month, and their budgets."""
    expenses = ExpenseRepository(db.session, current_user.id).list(ExpenseFilter(start=month.start, end=month.end))
    income = IncomeRepository(db.session, current_user.id).list(start=month.start, end=month.end)
    budgets = BudgetRepository(db.session, current_user.id).list()
    return expenses, income, budgets


@bp.get("/")
def home():
    today = date.today()
    month = _month_from_url(today)
    expenses, income, budgets = _load(month)

    # the same numbers as in the PDF report
    report = build_report(month, expenses, income, budgets)
    return render_template(
        "dashboard/home.html",
        month=month,
        is_current_month=month.contains(today.isoformat()),
        earned=report.earned,
        spent=report.spent,
        balance=report.balance,
        budgets=report.budgets,
        colors=COLORS,
        recent=report.transactions[:RECENT],
        chart_data=chart_data(expenses),
        has_expenses=bool(expenses),
        categories=CATEGORIES,
        # quick add uses today, or the 1st when looking at another month
        default_date=today.isoformat() if month.contains(today.isoformat()) else month.start,
        next_url=request.full_path.rstrip("?"),
    )


@bp.get("/report.pdf")
def report_pdf():
    month = _month_from_url(date.today())
    report = build_report(month, *_load(month))
    return Response(render_pdf(report), mimetype="application/pdf", headers={
        # attachment: download it as a file, with the month in its name
        "Content-Disposition": f'attachment; filename="{report.filename}"',
        # it is private money data: not kept by the browser or anything in between
        "Cache-Control": "no-store",
    })
