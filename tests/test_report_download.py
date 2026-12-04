"""Downloading the monthly report (US-16)."""
import io
import re
from datetime import date

import pytest
from pypdf import PdfReader

from conftest import log_in
from finance_tracker.budgets.models import Budget
from finance_tracker.expenses.models import Expense
from finance_tracker.income.models import Income


def pdf_lines(response):
    reader = PdfReader(io.BytesIO(response.data))
    return [line.strip() for page in reader.pages for line in page.extract_text().splitlines()]


def pdf_totals(response):
    found = pdf_lines(response)
    return [found[found.index(label) + 1] for label in ("Income", "Spending", "Balance")]


def dashboard_totals(client, month):
    page = client.get(f"/?month={month}").text
    # e.g. <p class="stat-value negative"> -$500.00 </p>
    return [sign + amount for sign, amount in re.findall(r'class="stat-value[^"]*">\s*(-?)(\$[\d.]+)', page)]


@pytest.fixture
def november(session, user_id):
    session.add_all([
        Expense(description="Rent", amount=700, date="2026-11-01", category="Rent", user_id=user_id),
        Expense(description="Lunch", amount=12.5, date="2026-11-05", category="Food", user_id=user_id),
        Expense(description="Old lunch", amount=99, date="2026-10-20", category="Food", user_id=user_id),
        Income(source="Salary", amount=1500, date="2026-11-03", user_id=user_id),
        Income(source="Old salary", amount=1000, date="2026-10-03", user_id=user_id),
        Budget(category="Food", monthly_limit=10, user_id=user_id),
    ])
    session.commit()


def this_month():
    return date.today().strftime("%Y-%m")


# the button

@pytest.mark.parametrize("url, month", [("/?month=2026-03", "2026-03"), ("/?month=2025-12", "2025-12")])
def test_button_is_for_the_month_on_screen(client, url, month):
    page = client.get(url).text
    assert f'<a href="/report.pdf?month={month}" class="btn btn-blue push-right">Download PDF</a>' in page


def test_button_is_for_this_month_by_default(client):
    assert f'href="/report.pdf?month={this_month()}"' in client.get("/").text


def test_button_follows_previous_and_next(client):
    page = client.get("/?month=2026-01").text
    previous = re.search(r'href="(/\?month=[\d-]+)" class="btn">&larr; Previous', page)[1]
    assert 'href="/report.pdf?month=2025-12"' in client.get(previous).text


# the file

def test_downloads_a_pdf_named_after_the_month(client, november):
    response = client.get("/report.pdf?month=2026-11")
    assert response.status_code == 200
    assert response.mimetype == "application/pdf"
    assert response.headers["Content-Disposition"] == 'attachment; filename="finance-report-2026-11.pdf"'
    assert response.data.startswith(b"%PDF-")


def test_is_not_kept_in_any_cache(client):
    assert client.get("/report.pdf").headers["Cache-Control"] == "no-store"


@pytest.mark.parametrize("query", ["", "?month=", "?month=2026-13", "?month=march", "?month=2026-11-05",
                                   "?month=0-1", "?month=%00", "?other=2026-11"])
def test_missing_or_invalid_month_is_the_current_month(client, query):
    response = client.get(f"/report.pdf{query}")
    assert response.status_code == 200
    assert f'filename="finance-report-{this_month()}.pdf"' in response.headers["Content-Disposition"]
    assert pdf_lines(response)[1] == date.today().strftime("%B %Y")


def test_report_has_the_month_on_screen(client, november):
    found = " ".join(pdf_lines(client.get("/report.pdf?month=2026-11")))
    assert "November 2026" in found
    assert "Rent" in found and "Salary" in found and "Food $12.50 $10.00 $2.50 over" in found
    assert "Old lunch" not in found and "Old salary" not in found


@pytest.mark.parametrize("month", ["2026-11", "2026-10", "2026-12"])
def test_totals_match_the_dashboard(client, november, month):
    response = client.get(f"/report.pdf?month={month}")
    assert pdf_totals(response) == dashboard_totals(client, month)


def test_totals_match_with_cents_and_a_negative_balance(client, session, user_id):
    session.add_all([Expense(description="a", amount=0.1, date="2026-11-01", category="Food", user_id=user_id),
                     Expense(description="b", amount=0.2, date="2026-11-02", category="Food", user_id=user_id),
                     Income(source="c", amount=0.25, date="2026-11-03", user_id=user_id)])
    session.commit()
    assert pdf_totals(client.get("/report.pdf?month=2026-11")) == dashboard_totals(client, "2026-11") \
        == ["$0.25", "$0.30", "-$0.05"]


def test_empty_month_is_a_valid_pdf(client):
    response = client.get("/report.pdf?month=2026-12")
    assert response.status_code == 200
    assert "Nothing was recorded in December 2026." in pdf_lines(response)


# only your own

def test_needs_a_login(anonymous):
    response = anonymous.get("/report.pdf?month=2026-11")
    assert response.status_code == 302
    assert response.location == "/login?next=/report.pdf?month%3D2026-11"
    assert not response.data.startswith(b"%PDF")


def test_after_logging_in_the_same_report_downloads(anonymous, make_user):
    make_user()
    target = anonymous.get("/report.pdf?month=2026-11").location
    response = log_in(anonymous, next_url="/report.pdf?month=2026-11")
    assert target.endswith("next=/report.pdf?month%3D2026-11")
    assert response.location == "/report.pdf?month=2026-11"
    assert anonymous.get(response.location).mimetype == "application/pdf"


def test_only_your_own_data(app, session, make_user):
    people = {}
    for name, amount in (("ann", 11), ("bob", 77)):
        user = make_user(f"{name}@example.com")
        session.add_all([
            Expense(description=f"{name}-lunch", amount=amount, date="2026-11-05", category="Food", user_id=user),
            Income(source=f"{name}-salary", amount=amount * 10, date="2026-11-01", user_id=user),
            Budget(category="Rent", monthly_limit=amount * 5, user_id=user),
        ])
        browser = app.test_client()
        with browser.session_transaction() as s:
            s["_user_id"] = str(user)
        people[name] = browser
    session.commit()
    for me, other in (("ann", "bob"), ("bob", "ann")):
        found = " ".join(pdf_lines(people[me].get("/report.pdf?month=2026-11")))
        assert f"{me}-lunch" in found and f"{me}-salary" in found
        assert other not in found
        mine = {"ann": 11, "bob": 77}[me]
        assert f"${mine * 5:.2f} left" in found
        assert pdf_totals(people[me].get("/report.pdf?month=2026-11")) == dashboard_totals(people[me], "2026-11")


def test_is_get_only(client):
    assert client.post("/report.pdf").status_code == 405
