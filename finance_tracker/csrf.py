"""CSRF protection (US-13): a form is only accepted if it came from our own page.

Without it another website could contain a hidden form that posts to this app,
and the browser of a logged-in user would send it. Every form here carries a
token that another site can't read, and a POST without it is refused.
"""
from flask import render_template
from flask_wtf.csrf import CSRFError, CSRFProtect

csrf = CSRFProtect()


def init_app(app):
    # no time limit: the token is valid as long as the session (a login starts a
    # new one), so a page left open over lunch can still be saved
    app.config.setdefault("WTF_CSRF_TIME_LIMIT", None)
    csrf.init_app(app)

    @app.errorhandler(CSRFError)
    def token_missing_or_wrong(error):
        return render_template("csrf_error.html"), 400
