"""Turns a MonthReport into a PDF (US-16). Only how it looks; the numbers come from report.py."""
from pathlib import Path

from fpdf import FPDF
from fpdf.enums import XPos, YPos

from ..categories import COLORS, DEFAULT_CATEGORY

# DejaVu comes with the app: the fonts built into PDF only know Western European letters
FONTS = Path(__file__).parent.parent / "fonts"
FONT = "DejaVu"

TEXT = "#0f172a"
MUTED = "#64748b"
LINE = "#e2e8f0"
GREEN = "#15803d"
RED = "#b91c1c"

LINE_HEIGHT = 5
ROW_HEIGHT = 7
# a longer description is cut, so one row always fits on a page
MAX_TEXT = 200
# bigger amounts are written like 1.00e+09, so they fit in their column
MAX_PLAIN_AMOUNT = 1e9

# column widths, 180 mm in all
BUDGET_COLUMNS = [("Category", 48, "L"), ("Spent", 44, "R"), ("Limit", 44, "R"), ("Left or over", 44, "R")]
CATEGORY_COLUMNS = [("Category", 90, "L"), ("Amount", 50, "R"), ("Share", 40, "R")]
TRANSACTION_COLUMNS = [("Date", 26, "L"), ("What", 86, "L"), ("Category", 34, "L"), ("Amount", 34, "R")]


def money(amount):
    sign = "-" if amount < 0 else ""
    amount = abs(amount)
    style = ".2f" if amount < MAX_PLAIN_AMOUNT else ".2e"
    return f"{sign}${amount:{style}}"


class ReportPDF(FPDF):
    def __init__(self, report):
        super().__init__(format="A4", unit="mm")
        self.report = report
        self.add_font(FONT, "", FONTS / "DejaVuSans.ttf")
        self.add_font(FONT, "B", FONTS / "DejaVuSans-Bold.ttf")
        self.known_characters = self.fonts[FONT.lower()].cmap
        self.set_margins(15, 15)
        self.set_auto_page_break(True, margin=18)
        self.set_title(f"Finance report {report.month.label}")
        self.set_creator("Finance Tracker")
        self.add_page()

    # fpdf2 calls this at the bottom of every page; {nb} becomes the number of pages
    def footer(self):
        self.set_y(-13)
        self.write_text(f"{self.report.month.label} · Page {self.page_no()} of {{nb}}",
                        self.epw, "C", size=8, color=MUTED)

    # ---------- small helpers ----------

    def safe(self, text):
        """What a user typed, on one line. A character the font doesn't have becomes "?"."""
        text = " ".join(text.split())
        if len(text) > MAX_TEXT:
            text = text[:MAX_TEXT - 1] + "…"
        # {nb} would be replaced by the number of pages, like in the footer
        text = "".join(c if c.isprintable() and ord(c) in self.known_characters else "?" for c in text)
        return text.replace("{nb}", "{ nb }")

    def style(self, size=9, bold=False, color=TEXT):
        self.set_font(FONT, "B" if bold else "", size)
        self.set_text_color(color)

    def write_text(self, text, width, align="L", size=9, bold=False, color=TEXT, height=ROW_HEIGHT, last=False):
        self.style(size, bold, color)
        self.cell(width, height, text, align=align,
                  new_x=XPos.LMARGIN if last else XPos.RIGHT, new_y=YPos.NEXT if last else YPos.TOP)

    def heading(self, text):
        # a heading is never left alone at the bottom: the table header and a row fit below it
        if self.will_page_break(14 + 3 * ROW_HEIGHT):
            self.add_page()
        self.ln(6)
        self.write_text(text, self.epw, size=12, bold=True, height=8, last=True)

    def line_below(self):
        self.set_draw_color(LINE)
        self.line(self.l_margin, self.get_y(), self.l_margin + self.epw, self.get_y())

    def table_header(self, columns):
        for i, (name, width, align) in enumerate(columns):
            self.write_text(name, width, align, size=8, bold=True, color=MUTED, last=i == len(columns) - 1)
        self.line_below()

    def row(self, columns, values, colors=None, dot=None):
        """One table row. A long text continues on the next line, and the row
        (never half of it) moves to a new page when it doesn't fit."""
        colors = colors or {}
        self.style()
        cells = [self.multi_cell(width, LINE_HEIGHT, value, align="L", dry_run=True, output="LINES")
                 for (_, width, _), value in zip(columns, values)]
        height = max(len(lines) for lines in cells) * LINE_HEIGHT + (ROW_HEIGHT - LINE_HEIGHT)
        if self.will_page_break(height):
            self.add_page()
            self.table_header(columns)

        top = self.get_y()
        x = self.l_margin
        for i, ((_, width, align), lines) in enumerate(zip(columns, cells)):
            for n, line in enumerate(lines):
                self.set_xy(x, top + 1 + n * LINE_HEIGHT)
                # the dot is drawn left of the first column's text
                indent = 4 if dot and i == 0 else 0
                self.set_x(x + indent)
                self.write_text(line, width - indent, align, color=colors.get(i, TEXT), height=LINE_HEIGHT)
            x += width
        if dot:
            self.set_fill_color(dot)
            self.ellipse(self.l_margin + 1, top + 2.4, 2.4, 2.4, style="F")
        self.set_xy(self.l_margin, top + height)
        self.line_below()

    # ---------- the parts of the report ----------

    def title_and_summary(self):
        r = self.report
        self.write_text("Finance report", self.epw, size=20, bold=True, height=10, last=True)
        self.write_text(r.month.label, self.epw, size=12, color=MUTED, height=8, last=True)
        self.ln(4)
        boxes = [("Income", r.earned, GREEN), ("Spending", r.spent, TEXT),
                 ("Balance", r.balance, RED if r.balance < 0 else GREEN)]
        gap = 6
        width = (self.epw - 2 * gap) / 3
        top = self.get_y()
        self.set_draw_color(LINE)
        for i, (label, amount, color) in enumerate(boxes):
            x = self.l_margin + i * (width + gap)
            self.rect(x, top, width, 20, round_corners=True, corner_radius=2)
            self.set_xy(x + 3, top + 2)
            self.write_text(label, width - 6, size=9, color=MUTED)
            self.set_xy(x + 3, top + 9)
            self.write_text(money(amount), width - 6, size=14, bold=True, color=color, height=9)
        self.set_xy(self.l_margin, top + 20)

    def budgets(self):
        self.heading("Budgets")
        self.table_header(BUDGET_COLUMNS)
        for b in self.report.budgets:
            left = f"{money(-b.remaining)} over" if b.over else f"{money(b.remaining)} left"
            self.row(BUDGET_COLUMNS, [self.safe(b.category), money(b.spent), money(b.limit), left],
                     {3: RED if b.over else GREEN}, dot_color(b.category))

    def spending_by_category(self):
        self.heading("Spending by category")
        self.table_header(CATEGORY_COLUMNS)
        for c in self.report.by_category:
            self.row(CATEGORY_COLUMNS, [self.safe(c.category), money(c.amount), f"{c.percent}%"],
                     dot=dot_color(c.category))

    def transactions(self):
        self.heading("All income and expenses")
        self.table_header(TRANSACTION_COLUMNS)
        for t in self.report.transactions:
            is_income = t.kind == "income"
            # income adds money (+), an expense takes it away (-), like on the dashboard
            amount = f"{'+' if is_income else '-'}{money(t.amount)}"
            self.row(TRANSACTION_COLUMNS, [t.date, self.safe(t.label), self.safe(t.detail), amount],
                     {3: GREEN} if is_income else None)


def dot_color(category):
    return COLORS.get(category, COLORS[DEFAULT_CATEGORY])


def render_pdf(report):
    """The report as a PDF file, in bytes."""
    pdf = ReportPDF(report)
    pdf.title_and_summary()
    if report.budgets:
        pdf.budgets()
    if report.is_empty:
        pdf.ln(8)
        pdf.write_text(f"Nothing was recorded in {report.month.label}.", pdf.epw, color=MUTED, last=True)
    else:
        if report.by_category:
            pdf.spending_by_category()
        pdf.transactions()
    return bytes(pdf.output())
