"""Error logging (Q-4): every unhandled error is written to a log file.

The visitor only sees a short "Something went wrong" page; the details (time,
page, user id and the traceback) go to the file, for the developer.
"""
import logging
import os
from logging.handlers import RotatingFileHandler

from flask import got_request_exception, request
from flask_login import current_user

# a new file is started at 1 MB, and the 5 newest old ones are kept (finance.log.1 ... .5)
MAX_BYTES = 1_000_000
BACKUPS = 5


def _who():
    # current_user may itself fail, for example when the database is broken
    try:
        return current_user.get_id() or "-"
    except Exception:
        return "?"


def _make_logger(path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    # delay: the file is only created when the first error happens
    handler = RotatingFileHandler(path, maxBytes=MAX_BYTES, backupCount=BACKUPS, encoding="utf-8", delay=True)
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    # a logger of its own for each app (not logging.getLogger, which keeps every logger
    # forever), so the apps the tests make never write into each other's file
    logger = logging.Logger("finance_tracker.errors", logging.ERROR)
    logger.addHandler(handler)
    return logger


def init_app(app):
    # next to the database by default, so it is in instance/ (not committed)
    path = app.config.setdefault("LOG_FILE", os.path.join(os.path.dirname(os.path.abspath(app.config["DATABASE"])), "finance.log"))
    logger = _make_logger(path)
    app.extensions["error_log"] = logger

    # sent by Flask for every unhandled error, in debug mode too
    def log_error(sender, exception, **extra):
        # the path only, never the form: it can hold a password
        logger.error("%s %s user=%s: %s", request.method, request.path, _who(), exception, exc_info=exception)

    got_request_exception.connect(log_error, app, weak=False)

    @app.errorhandler(500)
    def server_error(error):
        # not render_template: it adds current_user to every page, which asks the
        # database, and the error may be that the database is broken
        return app.jinja_env.get_template("500.html").render(), 500
