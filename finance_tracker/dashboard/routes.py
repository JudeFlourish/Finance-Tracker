"""Home dashboard: one month at a glance (US-04, US-05), its forecast (US-17) and its PDF report (US-16).

Only reads, through the other features' repositories. It never queries the database itself;
the quick-add forms post to the expenses and income pages, which send the
user back here with the hidden "next" field.
"""
from datetime import date

from flask import Blueprint, Response, render_template, request
from flask_login import current_user

from ..budgets.repository import BudgetRepository
from ..categories import CATEGORIES, COLORS
from ..charts import chart_data, forecast_chart_data
from ..database import db
from ..expenses.filters import ExpenseFilter
from ..expenses.repository import ExpenseRepository
from ..income.repository import IncomeRepository
from . import stats
from .forecast import MODEL_MONTHS, History, build_forecast, history_months
from .pdf import render_pdf
from .report import build_report

bp = Blueprint("dashboard", __name__)

# how many lines "recent activity" shows
RECENT = 5


def _today():
    # its own function, so tests can pretend it is another day
    return date.today()


def _month_from_url(today):
    # a missing or broken month is the current month
    return stats.parse_month(request.args.get("month"), today)


def _load(month):
    """The logged-in user's expenses and income of that month, and their budgets."""
    expenses = ExpenseRepository(db.session, current_user.id).list(ExpenseFilter(start=month.start, end=month.end))
    income = IncomeRepository(db.session, current_user.id).list(start=month.start, end=month.end)
    budgets = BudgetRepository(db.session, current_user.id).list()
    return expenses, income, budgets


def _forecast(month, expenses, income, budgets):
    """Only for the month we are in: the past is known, and the future has no data yet."""
    def history(repo, read):
        # each from the user's own first record, not from before they used the app
        months = history_months(month, repo.first_date(), MODEL_MONTHS)
        if not months:
            return History([], 0)
        return History(read(repo, months[-1].start, months[0].end), len(months))

    past_expenses = history(ExpenseRepository(db.session, current_user.id),
                            lambda repo, start, end: repo.list(ExpenseFilter(start=start, end=end)))
    past_income = history(IncomeRepository(db.session, current_user.id),
                          lambda repo, start, end: repo.list(start=start, end=end))
    return build_forecast(month, expenses, income, past_expenses, past_income, budgets)


@bp.get("/")
def home():
    today = _today()
    month = _month_from_url(today)
    expenses, income, budgets = _load(month)

    # the same numbers as in the PDF report
    report = build_report(month, expenses, income, budgets)
    is_current_month = month.contains(today.isoformat())
    forecast = _forecast(month, expenses, income, budgets) if is_current_month else None
    return render_template(
        "dashboard/home.html",
        month=month,
        is_current_month=is_current_month,
        forecast=forecast,
        forecast_chart=forecast_chart_data(forecast) if forecast else None,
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
    month = _month_from_url(_today())
    report = build_report(month, *_load(month))
    return Response(render_pdf(report), mimetype="application/pdf", headers={
        # attachment: download it as a file, with the month in its name
        "Content-Disposition": f'attachment; filename="{report.filename}"',
        # it is private money data: not kept by the browser or anything in between
        "Cache-Control": "no-store",
    })
