# Expense Tracker
# entry point only, the app itself is in the finance_tracker package
#
#   uv run python financeapp.py
#   or: uv run flask --app financeapp run

import sys

from dotenv import load_dotenv

from finance_tracker import create_app
from finance_tracker.config import ConfigError

# read .env before the app is built, so its settings are used
# (flask run does this by itself, python financeapp.py does not)
load_dotenv()

try:
    app = create_app()
except ConfigError as error:
    # the message is enough, no need for a traceback
    sys.exit(f"Finance Tracker can't start: {error}")

if __name__ == "__main__":
    # debug mode comes from FLASK_DEBUG: set it to 1 in .env while developing, so
    # the server restarts by itself when the code changes
    app.run()
