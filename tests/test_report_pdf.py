"""The monthly report as a PDF (US-16). pypdf reads the text back out of it."""
import io
import time

import pytest
from pypdf import PdfReader

from finance_tracker.budgets.models import Budget
from finance_tracker.categories import CATEGORIES
from finance_tracker.dashboard.pdf import FONTS, MAX_TEXT, ReportPDF, money, render_pdf
from finance_tracker.dashboard.report import build_report
from finance_tracker.dashboard.stats import Month
from finance_tracker.expenses.models import Expense
from finance_tracker.income.models import Income

NOVEMBER = Month(2026, 11)


def expense(amount=12.5, description="Lunch", category="Food", date="2026-11-05"):
    return Expense(description=description, amount=amount, date=date, category=category)


def salary(amount=1500):
    return Income(source="Salary", amount=amount, date="2026-11-03")


def report(expenses=(), incomes=(), budgets=()):
    budgets = [Budget(category=c, monthly_limit=limit) for c, limit in budgets]
    return build_report(NOVEMBER, list(expenses), list(incomes), budgets)


def pages(*args, **kwargs):
    """The lines of text on every page."""
    data = render_pdf(report(*args, **kwargs))
    assert data.startswith(b"%PDF-")
    return [[line.strip() for line in page.extract_text().splitlines()] for page in PdfReader(io.BytesIO(data)).pages]


def lines(*args, **kwargs):
    return [line for page in pages(*args, **kwargs) for line in page]


def text(*args, **kwargs):
    return " ".join(lines(*args, **kwargs))


# the parts

def test_title_and_month():
    first = lines([expense()])
    assert first[:2] == ["Finance report", "November 2026"]


def test_file_details():
    info = PdfReader(io.BytesIO(render_pdf(report()))).metadata
    assert info.title == "Finance report November 2026"
    assert info.creator == "Finance Tracker"


def after(label, *args):
    """The amount in the summary box with that label."""
    found = lines(*args)
    return found[found.index(label) + 1]


def test_summary():
    args = [expense(712.5)], [salary(1500)]
    assert [after(label, *args) for label in ("Income", "Spending", "Balance")] == ["$1500.00", "$712.50", "$787.50"]


def test_negative_balance():
    assert after("Balance", [expense(700)], [salary(200)]) == "-$500.00"


def test_budgets_show_spent_limit_and_left_or_over():
    page = text([expense(50), expense(10, category="Rent")], budgets=[("Food", 40), ("Rent", 100)])
    assert "Budgets" in page
    assert "Food $50.00 $40.00 $10.00 over" in page
    assert "Rent $10.00 $100.00 $90.00 left" in page


def test_spending_by_category():
    page = text([expense(30), expense(10, category="Rent")])
    assert "Spending by category" in page
    assert "Food $30.00 75%" in page
    assert "Rent $10.00 25%" in page


def test_every_transaction_with_its_sign():
    page = text([expense()], [salary()])
    assert "All income and expenses" in page
    assert "2026-11-05 Lunch Food -$12.50" in page
    assert "2026-11-03 Salary Income +$1500.00" in page


def test_transactions_newest_first():
    page = text([expense(date="2026-11-09"), expense(date="2026-11-02")], [salary()])
    assert page.index("2026-11-09") < page.index("2026-11-03") < page.index("2026-11-02")


# parts with nothing in them

def test_empty_month():
    found = text()
    assert "Nothing was recorded in November 2026." in found
    assert "$0.00" in found
    for heading in ("Budgets", "Spending by category", "All income and expenses"):
        assert heading not in found


def test_empty_month_still_shows_the_budgets():
    page = text(budgets=[("Food", 40)])
    assert "Food $0.00 $40.00 $40.00 left" in page
    assert "Nothing was recorded" in page


def test_month_with_only_income():
    page = text(incomes=[salary()])
    assert "Spending by category" not in page
    assert "All income and expenses" in page
    assert "Nothing was recorded" not in page


# what people type

@pytest.mark.parametrize("typed", ["Café Zoë", "Кофе", "καφές", "5 € – “tea”", "**bold** <b>&amp;", "100% \\ (a)"])
def test_text_is_shown_as_typed(typed):
    assert typed in text([expense(description=typed)])


@pytest.mark.parametrize("typed, shown", [
    ("Pizza 🍕", "Pizza ?"),
    ("漢字", "??"),
    ("a\x00b", "a?b"),
    ("a\u202eb", "a?b"),  # in the font, but invisible: it turns the text after it around
    ("two\nlines\tand tab", "two lines and tab"),
    ("page {nb}", "page { nb }"),
])
def test_text_the_pdf_cannot_show(typed, shown):
    assert f"2026-11-05 {shown} Food" in text([expense(description=typed)])


def test_income_source_and_category_are_cleaned_too():
    page = text([expense(category="Pets 🐕")], [Income(source="Tip 🍕", amount=1, date="2026-11-01")])
    assert "Tip ? Income" in page
    assert page.count("Pets ?") == 2  # by category, and in the transactions


def test_long_text_continues_on_the_next_line():
    words = "breakfast with the whole team in the new place next to the office"
    found = lines([expense(description=words)])
    assert words not in found
    assert words in " ".join(found)


@pytest.mark.parametrize("typed", ["x" * 5000, "word " * 1000])
def test_very_long_text_is_cut(typed):
    found = "".join(lines([expense(description=typed)])).replace(" ", "")
    assert "…" in found
    assert max(found.count("x"), found.count("word") * 4) <= MAX_TEXT


def test_text_of_the_longest_length_is_not_cut():
    assert "…" not in text([expense(description="x" * MAX_TEXT)])


@pytest.mark.parametrize("amount, shown", [
    (0, "$0.00"), (0.5, "$0.50"), (-3, "-$3.00"), (999999999, "$999999999.00"),
    (1e9, "$1.00e+09"), (-1e300, "-$1.00e+300"), (float("inf"), "$inf"),
])
def test_money(amount, shown):
    assert money(amount) == shown


def test_huge_amounts_make_a_pdf():
    assert "1.00e+308" in text([expense(1e308), expense(1e308)], budgets=[("Food", 0.01)])


def test_widest_amounts_fit_their_column():
    pdf = ReportPDF(report())
    pdf.style()
    assert pdf.get_string_width("-" + money(999999999.99)) < 34 - 2
    assert pdf.get_string_width(f"{money(999999999.99)} over") < 44 - 2
    pdf.style(14, bold=True)
    assert pdf.get_string_width(money(-999999999.99)) < (pdf.epw - 12) / 3 - 6 - 2


# more than one page

def test_every_page_has_the_table_header_and_its_number():
    found = pages([expense(description=f"Item {i}.") for i in range(200)])
    assert len(found) > 2
    for number, page in enumerate(found, start=1):
        assert f"November 2026 · Page {number} of {len(found)}" in page
        assert [w for w in ("Date", "What", "Amount") if w not in " ".join(page)] == []
    everything = " ".join(line for page in found for line in page)
    assert [i for i in range(200) if everything.count(f"Item {i}. ") != 1] == []


@pytest.mark.parametrize("rows", range(20, 34))
def test_a_tall_row_is_never_split_over_two_pages(rows):
    tall = " ".join(f"w{i:02d}" for i in range(50))
    found = pages([expense(description="Short", date="2026-11-06")] * rows + [expense(description=tall)])
    with_words = [page for page in found if any("w00" in line or "w49" in line for line in page)]
    assert len(with_words) == 1
    assert "w49" in " ".join(with_words[0]) and "w00" in " ".join(with_words[0])


@pytest.mark.parametrize("budgets", range(0, 40))
def test_a_heading_is_never_alone_at_the_bottom(budgets):
    # more budgets push the next heading further down, over the page break
    found = pages([expense()], budgets=[("Food", i + 1) for i in range(budgets)])
    [page] = [p for p in found if "Spending by category" in p]
    assert "12.50" in " ".join(page[page.index("Spending by category"):])


# the rest

def test_fonts_come_with_the_app_and_their_license():
    assert {p.name for p in FONTS.iterdir()} == {"DejaVuSans.ttf", "DejaVuSans-Bold.ttf", "LICENSE.txt"}
    assert "Permission is hereby granted, free of charge" in (FONTS / "LICENSE.txt").read_text()


def test_under_3_seconds_with_1000_expenses():
    data = report([expense(i % 200 + 1, f"Expense {i}", CATEGORIES[i % 9], f"2026-11-{28 - i % 28:02d}")
                   for i in range(1000)])
    start = time.perf_counter()
    render_pdf(data)
    seconds = time.perf_counter() - start
    assert seconds < 3, f"the PDF took {seconds:.2f} s"
