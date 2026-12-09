# Finance Tracker

A web-based finance tracker built with **Python and Flask**. Users can log expenses and income and set a monthly budget per category. Expenses can be filtered by date range and category, shown in charts, and exported to CSV.

The goal of this project was to learn server-side web development: routing, handling forms, rendering templates, saving data, and validating input.

## Features

- **Add, edit and delete expenses** with a description, amount, date and category
- **Home dashboard:** pick a month and see its income, spending and balance (income − spending), quick-add an expense or income, budget progress (spent vs limit per category), recent activity and charts
- **Income:** record money coming in (source, amount, date), see the total, delete entries; kept apart from expenses
- **Accounts:** register, log in and change your password, with a Show / Hide button in every password field; your data is private to you
- **Forecast** of the current month: expected spending per category, income and balance, and budgets it will go over
- **Forecasting model**: per category it picks the method (average, weighted average, trend or seasonal) that was most accurate on that category's past months, and shows how much better it did than a plain average
- **Forecast charts**: income and spending of the last 12 months with this month's forecast (dashed) and what the model would have forecast for those months, and per category: so far, expected and the budget
- **Demo data**: `flask seed-demo` creates an account with three years of made-up data to try the forecast
- **Monthly budgets:** set, change or remove a spending limit for any category
- **Filter** by start date, end date and category
- **Running total** for the current filter
- **Charts:** spending by category (pie) and spending over time (bar)
- **CSV export** of exactly what the current filter shows
- **PDF report** of any month from the dashboard: totals, budgets, spending by category and every transaction
- **Server-side validation** of every form field (required, numeric, positive, known category)
- **Responsive dark UI** that stacks into a single column on small screens

## Tech Stack

| Layer    | Technology                          |
|----------|-------------------------------------|
| Backend  | Python 3, Flask                     |
| Frontend | HTML (Jinja2 templates), CSS, JavaScript |
| Charts   | Chart.js                            |
| Storage  | SQLite, through SQLAlchemy (Flask-SQLAlchemy), migrations with Flask-Migrate (Alembic) |
| PDF      | fpdf2                               |
| Tooling  | uv (dependencies), pytest (tests)   |

## Getting Started

### Prerequisites

- [uv](https://docs.astral.sh/uv/). It installs the right Python version (3.10+) for you if needed.

| OS | Install uv |
|---|---|
| Windows (PowerShell) | `powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 \| iex"` |
| macOS / Linux / WSL | `curl -LsSf https://astral.sh/uv/install.sh \| sh` |

### Installation

```bash
git clone https://github.com/firdavz/python-finance-tracker.git
cd python-finance-tracker

uv sync            # creates .venv and installs the exact versions from uv.lock
cp .env.example .env   # then put your own SECRET_KEY in .env, the app needs it to start
uv run flask --app financeapp db upgrade   # creates the database and its tables
```

### Run

```bash
uv run python financeapp.py
# or: uv run flask --app financeapp run
```

Then open **http://127.0.0.1:5000** in your browser.

Expenses are saved in a SQLite database (`instance/finance.db`). The tables are
defined as SQLAlchemy models (`models.py` in each feature folder) and created by the
migrations in `migrations/versions/`.

### Database migrations

Run this **after every `git pull`** that changes `migrations/`, and once after cloning:

```bash
uv run flask --app financeapp db upgrade
```

It brings your database up to the latest version and keeps your data. If you forget,
the app still starts but writes a reminder to the terminal.

A database made before migrations existed (by `init-db`) is upgraded the same way:
its tables are rebuilt into the new shape and every row and id is kept. If an old row
breaks a rule (for example an amount of 0), the upgrade stops before changing anything
and says which rows to fix.

To change a table:

1. Change the model, e.g. add a column in `expenses/models.py`.
2. Make a migration: `uv run flask --app financeapp db migrate -m "add notes to expenses" --rev-id 0002`
   (use the next number after the newest file in `migrations/versions/`).
3. Read the new file in `migrations/versions/` and fix it if needed. Autogenerate does not
   notice everything, for example a renamed column looks like a drop plus an add.
4. Apply it: `uv run flask --app financeapp db upgrade`, then run `uv run pytest`.
5. Commit the model change and the migration file together.

Other commands: `db current` (version your database is on), `db history` (all migrations),
`db check` (fails if a model changed without a migration), `db downgrade` (undo the last one).

### Import old data

Earlier versions saved expenses in `expenses.json`. To move them into the database:

```bash
uv run flask --app financeapp import-json expenses.json --user you@example.com
```

The file can also hold income: an object with an `"expenses"` list and an `"income"` list
(each income has `source`, `amount` and `date`).

Every expense and income is checked first with the same rules as the add forms. If any one is
invalid, or the file is missing or not valid JSON, nothing is imported. Old ids are
not kept; the database gives each expense a new one. Run it only once, because
running it again adds the same expenses a second time.

### Demo data

To see the forecast with enough history, create a demo account with three years of
made-up expenses, income and budgets, up to today:

```bash
uv run flask --app financeapp seed-demo
# log in as demo@example.com / demo-password
# or choose them: --email you@example.com --password something-long
```

The data has the patterns real spending has: rent that goes up once a year, food that
slowly costs more, heating that is high in winter, presents in December. It is the same
every time. The command refuses an email that already has an account.

### Configuration

Settings are read from environment variables, or from a `.env` file in the project folder.
`.env` is git-ignored; `.env.example` shows every setting with placeholder values. Only `SECRET_KEY`
is required. A missing key or an unclear value stops the app from starting, with a message that says what to fix.

| Variable     | Default                           | Purpose                     |
|--------------|-----------------------------------|-----------------------------|
| `SECRET_KEY` | none, required (random in debug mode and tests) | Signs the login cookie. The placeholder `change-me` counts as missing |
| `FLASK_DEBUG` | `0` (off)                        | `1`: restart on code changes and show errors in the browser. Only on your own machine |
| `DATABASE`   | `instance/finance.db`             | SQLite database file        |
| `LOG_FILE`   | `finance.log` next to the database | Where unhandled errors are written, with the time and the traceback |
| `SESSION_COOKIE_SECURE` | `0`: Secure when the request is HTTPS | `1`: always Secure, for a proxy that handles HTTPS. Over plain HTTP nobody can log in with it |

While developing, put `FLASK_DEBUG=1` in `.env`. The login cookie is always `HttpOnly` and `SameSite=Lax`.

### Tests

```bash
uv run pytest
```

Each test uses its own temporary database, so your real data is never touched.

## Contributing

- **One branch per card**, named `feature/<card-id>-short-name` (for example `feature/US-03-edit-expense`), created from an up-to-date `main`.
- **Tests must pass before merge.** Run `uv run pytest` before opening a pull request. No pull request is merged into `main` while a test is failing.
- **Add tests with every change**, one test file per feature (`tests/test_<feature>.py`).
- **Every pull request is reviewed** and approved by another team member before it is merged.
- **A model change always comes with its migration** in the same pull request (see Database migrations).
- **Follow the structure:** code is grouped by feature (`expenses/`, `income/`, `budgets/`, `dashboard/`); routes handle HTTP only, rules go in `validation.py` and database access in `repository.py`; features don't import each other, except the dashboard reading repositories.

## Project Structure

```
python-finance-tracker/
├── financeapp.py            # entry point: create_app() and run
├── finance_tracker/
│   ├── __init__.py          # create_app(): config, database, one blueprint per feature
│   ├── config.py            # settings from environment variables, checked at startup; cookie settings
│   ├── csrf.py              # CSRF protection on every form (Flask-WTF)
│   ├── database.py          # SQLAlchemy (db) and Flask-Migrate set-up, up-to-date check
│   ├── categories.py        # category list and chart colours
│   ├── models.py            # Entry base model (shared by expenses and income)
│   ├── ownership.py         # Owned (user_id on a model), old data goes to the first account
│   ├── repository.py        # Repository (one transaction per save), OwnedRepository (one user's rows only, first_date)
│   ├── validation.py        # ValidationError + shared field parsers
│   ├── web.py               # redirect_back(), nav bar links, 404 page
│   ├── charts.py            # chart data: expenses per category and per day, and the forecast charts
│   ├── errors.py            # unhandled errors: written to the log file, short page for the visitor
│   ├── importer.py          # flask import-json command (expenses, and income too)
│   ├── demo.py              # flask seed-demo command (three years of made-up data)
│   ├── auth/
│   │   ├── models.py        # User model (users table: email, password hash, created_at)
│   │   ├── passwords.py     # hash_password() / check_password() (werkzeug, scrypt + salt)
│   │   ├── validation.py    # validate_registration(): email and password rules
│   │   ├── repository.py    # UserRepository: add, get, get_by_email, authenticate, change_password
│   │   ├── login.py         # Flask-Login set-up: finds the logged-in user, sends everyone else to /login
│   │   └── routes.py        # /register, /login, /logout, /account/password
│   ├── expenses/
│   │   ├── models.py        # Expense model (expenses table)
│   │   ├── filters.py       # ExpenseFilter (date range and category from the url, as query conditions)
│   │   ├── validation.py    # validate_expense()
│   │   ├── repository.py    # ExpenseRepository (SQLAlchemy session)
│   │   └── routes.py        # list, add, edit, delete, export
│   ├── income/
│   │   ├── models.py        # Income model (an Entry, like Expense)
│   │   ├── validation.py    # validate_income()
│   │   ├── repository.py    # IncomeRepository (SQLAlchemy session)
│   │   └── routes.py        # income page: list, total, add, delete
│   ├── budgets/
│   │   ├── models.py        # Budget model (budgets table)
│   │   ├── validation.py    # validate_budget()
│   │   ├── repository.py    # BudgetRepository (SQLAlchemy session, one budget per category)
│   │   └── routes.py        # budgets page: set, change, remove
│   ├── dashboard/
│   │   ├── stats.py         # Month, recent_transactions(), budget_progress() (plain functions)
│   │   ├── report.py        # build_report(): the month's numbers, for the dashboard and the PDF report
│   │   ├── forecast.py      # build_forecast(): how the current month will probably end
│   │   ├── methods.py       # forecasting methods and choosing the best one by backtest
│   │   ├── pdf.py           # render_pdf(): the report as a PDF (fpdf2)
│   │   └── routes.py        # home page and /report.pdf; only reads the other features' repositories
│   ├── templates/
│   │   ├── base.html        # shared layout: nav bar (Log in / Register, or your email and Log out), flash messages
│   │   ├── 404.html         # page not found, in the app's layout
│   │   ├── 500.html         # something went wrong (on its own, without the layout)
│   │   ├── csrf_error.html  # shown when a form has no valid token
│   │   ├── _forms.html      # expense, income and password form fields, shared by every form
│   │   ├── auth/
│   │   │   ├── register.html  # create an account
│   │   │   ├── login.html     # log in
│   │   │   └── change_password.html  # current password, then the new one twice
│   │   ├── dashboard/
│   │   │   └── home.html    # month totals, balance, budget progress, quick add, recent activity, charts
│   │   ├── expenses/
│   │   │   ├── list.html    # expenses page (filters, add form, list, charts)
│   │   │   └── edit.html    # edit one expense
│   │   ├── income/
│   │   │   └── list.html    # add form, income list and total
│   │   └── budgets/
│   │       └── list.html    # one row per category: set, change or remove its budget
│   ├── fonts/               # DejaVu Sans for the PDF, with its license
│   └── static/
│       ├── style.css        # Layout and dark theme
│       ├── script.js        # chart rendering (expenses page and dashboard)
│       ├── confirm.js       # asks before delete / remove (every page)
│       └── password.js      # Show / Hide in every password field
├── tests/
│   ├── conftest.py          # app, client (logged in), anonymous and session fixtures (temporary, migrated database)
│   ├── test_app_factory.py
│   ├── test_auth.py         # password hashing, registration rules, UserRepository
│   ├── test_budgets.py      # budgets page, repository, rules and validation
│   ├── test_change_password.py  # success, wrong current password, rules, only your own account
│   ├── test_config.py       # secret key required, debug off by default, cookie settings
│   ├── test_csrf.py         # every form has a token, nothing works without it, escaping
│   ├── test_dashboard.py    # months, balance, budget progress, recent activity, quick add
│   ├── test_db.py           # tables, constraints, SQLAlchemy session
│   ├── test_forecast.py     # the forecast: history months, averages, budgets, on the dashboard
│   ├── test_forecast_model.py  # the methods, choosing by backtest, accuracy, demo data
│   ├── test_forecast_chart.py  # data of the forecast charts, on the dashboard
│   ├── test_errors.py       # an error is logged with time and message, the visitor sees no details
│   ├── test_expense_repository.py  # repository, filters, validate_expense
│   ├── test_expenses.py     # routes, filters, export, charts
│   ├── test_importer.py     # import-json: good, bad and partly bad files
│   ├── test_income.py       # income page, repository, rules and validation
│   ├── test_migrations.py   # new and old databases upgrade, data kept, models match migrations
│   ├── test_ownership.py    # every row has an owner, migration 0003 keeps all data
│   ├── test_performance.py  # pages under 2 s and the PDF under 3 s, with 1,000 expenses
│   ├── test_layout.py       # forms are in the same place on every page
│   ├── test_login.py        # log in and out, same error for any wrong detail, safe next, cookie
│   ├── test_private_data.py # two people: neither sees or changes the other's data
│   ├── test_protected_pages.py  # every route needs a login, back to the same page afterwards
│   ├── test_password_field.py  # every password field has a Show / Hide button
│   ├── test_register.py     # register page: success, each error, duplicate email, logged in after
│   ├── test_report.py       # the report's numbers: totals, categories, order, cents
│   ├── test_report_download.py  # /report.pdf: button, file, same totals as the dashboard, own data only
│   ├── test_report_pdf.py   # the PDF's text: every part, long texts, other alphabets, page breaks, speed
│   └── test_validation.py   # shared parsers and redirect_back
├── migrations/
│   ├── env.py               # Alembic set-up (made by flask db init)
│   └── versions/            # one file per database change, applied in order
│       ├── 0001_create_tables.py
│       ├── 0002_create_the_users_table.py
│       └── 0003_add_user_id.py
├── pyproject.toml           # dependencies
└── uv.lock                  # pinned versions
```

## Routes

Every POST needs a CSRF token, or it is refused with 400. A new POST form needs this line inside it:
`<input type="hidden" name="csrf_token" value="{{ csrf_token() }}">`

Each account only sees and changes its own data. Somebody else's expense, income or budget answers 404,
as if it didn't exist.

Every route needs a login, except `/login`, `/register` and the static files. Without one you are
sent to `/login` and back afterwards. A new route is private automatically; the few public ones are
listed in `PUBLIC_ENDPOINTS` in `auth/login.py`.

| Method | Route                   | Description                                                        |
|--------|-------------------------|--------------------------------------------------------------------|
| GET    | `/`                     | Home dashboard for a month. Optional query param: `month=YYYY-MM`  |
| GET    | `/report.pdf`           | PDF report of a month, `finance-report-YYYY-MM.pdf`. Optional query param: `month=YYYY-MM` |
| GET    | `/expenses/`            | Expenses page. Optional query params: `start`, `end`, `category`   |
| POST   | `/expenses/add`         | Validates the form and creates an expense                          |
| GET    | `/expenses/<id>/edit`   | Edit page, filled in with the expense's current values             |
| POST   | `/expenses/<id>/edit`   | Validates and saves; on an error shows the form again as typed     |
| POST   | `/expenses/delete/<id>` | Deletes an expense by id                                           |
| GET    | `/expenses/export`      | Downloads filtered expenses as CSV (same query params as the page) |
| GET    | `/income/`              | Income page: add form, income list (newest first) and total        |
| POST   | `/income/`              | Validates the form and adds income                                 |
| POST   | `/income/<id>/delete`   | Deletes an income entry                                            |
| GET    | `/budgets/`             | Budgets page: every category with its monthly limit                |
| POST   | `/budgets/`             | Sets a category's budget, or changes it if it already has one      |
| POST   | `/budgets/<id>/delete`  | Removes a budget (its category's expenses are kept)                |
| GET    | `/register`             | Register page (sends you to the dashboard if already logged in)    |
| POST   | `/register`             | Creates the account, logs you in and opens the dashboard           |
| GET    | `/login`                | Log in page. Optional query param: `next` (a page on this site)    |
| POST   | `/login`                | Logs you in and goes to `next` or the dashboard                    |
| POST   | `/logout`               | Logs you out and shows the log in page                             |
| GET    | `/account/password`     | Change password page                                               |
| POST   | `/account/password`     | Changes it if the current password is right and the new one valid  |

## Data Model

Each expense is one row in the `expenses` table (see `finance_tracker/expenses/models.py`):

| Column        | Type    | Rule                                   |
|---------------|---------|----------------------------------------|
| `id`          | INTEGER | primary key, never reused              |
| `description` | TEXT    | not blank                              |
| `amount`      | REAL    | greater than 0                         |
| `date`        | TEXT    | `YYYY-MM-DD`                           |
| `category`    | TEXT    | one of the categories below            |
| `user_id` | INTEGER | the account it belongs to; empty only until the first account is registered |

Each monthly budget is one row in the `budgets` table:

| Column          | Type    | Rule                                   |
|-----------------|---------|----------------------------------------|
| `id`            | INTEGER | primary key, never reused              |
| `category`      | TEXT    | one of the categories below, unique per user (one budget per user and category) |
| `monthly_limit` | REAL    | greater than 0                         |
| `user_id` | INTEGER | the account it belongs to; empty only until the first account is registered |

Budgets are not linked to expenses, so removing a budget never deletes any expense.

Each income entry is one row in the `income` table, kept apart from expenses:

| Column   | Type    | Rule                                   |
|----------|---------|----------------------------------------|
| `id`     | INTEGER | primary key, never reused              |
| `source` | TEXT    | not blank (e.g. "Salary")              |
| `amount` | REAL    | greater than 0                         |
| `date`   | TEXT    | `YYYY-MM-DD`                           |
| `user_id` | INTEGER | the account it belongs to; empty only until the first account is registered |

Tables are created and changed only by migrations (`flask db upgrade`), so an existing database gets every change without losing data.

Categories: Food, Transport, Rent, Utilities, Health, Entertainment, Education, Business, Other.

## Design Decisions

- **Post/Redirect/Get.** Every POST request ends with a redirect and a one-time flash message. Refreshing the page after adding, editing or deleting never resubmits the form.
- **Back to the same view.** Forms send the current filtered page in a hidden `next` field, and only paths on this site are accepted.
- **Filters live in the URL.** Filtering uses GET query parameters, so any filtered view can be bookmarked or shared. The CSV export reuses the same parameters, so it always matches what is on screen.
- **ISO dates.** Dates are stored as `YYYY-MM-DD` strings, so date-range filtering is a simple string comparison with no parsing.
- **Validation on the server.** The HTML form checks input in the browser, but the backend validates everything again, because requests can be sent without using the form.
- **Safe ids.** SQLite `AUTOINCREMENT` ids are never reused, even after deletions. Unknown ids return 404.
- **Layers.** Routes only handle HTTP; validation and database access live in their own modules (`validation.py`, `repository.py`).
- **Safe output and queries.** Jinja2 escapes user input when rendering, chart data is passed to JavaScript with `tojson`, and SQL always uses `?` parameters.
- **Charts are prepared in Python.** Totals per category and per day are calculated on the backend; JavaScript only draws them.
- **A simple forecast first.** The forecast uses the average of your last 3 full months, never less than what you already spent. With only a few months of data, models like ARIMA or pretrained ones (Chronos, TimesFM) have too little to learn from; the average is also the benchmark they would have to beat. It lives in `dashboard/forecast.py`, so it can be replaced without changing the page.
- **Then a model chosen by backtest.** With 6 or more months, `dashboard/methods.py` tries several methods on every category: the 3-month average, exponential smoothing (a weighted average), Holt's damped trend, "same month last year" and "last year plus the recent change". Each one forecasts every one of the last 12 months from only the months before it; the one with the smallest mean absolute error wins, and on a tie the simpler one. The dashboard also tests the whole forecast this way, choosing again each month without seeing the month it forecasts, and shows its error next to the plain average's. Everything is plain Python: no numpy, statsmodels or PyTorch on the server, and no data leaves it.
- **Fast with real amounts of data.** With 1,000 expenses the dashboard and the expenses page are each served in well under 0.1 seconds (the target is under 2 seconds). Filtering by date uses an index; `tests/test_performance.py` checks the target on every test run.

## Known Limitations

This is a learning project, and these trade-offs were made on purpose:

- **Changing the password doesn't log out other browsers** that are already logged in.
- **Errors are only logged to a file**, nobody is told. Read `instance/finance.log` now and then.
- **Charts need internet**, because Chart.js is loaded from a CDN.

## Roadmap

- [x] Move storage to SQLite
- [x] Add unit tests with pytest
- [x] Edit existing expenses
- [ ] Track income as well as expenses
- [x] User accounts and CSRF protection (Flask-Login, Flask-WTF)
# Finance-Tracker
