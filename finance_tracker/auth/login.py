"""Flask-Login set-up: how a logged-in user is found again on every request.

After login_user(user), Flask-Login keeps only the user's id in the signed
session cookie. On the next request it calls load_user(id) to get the User back
as current_user.

Every page needs a login unless it is listed in PUBLIC_ENDPOINTS, so a new page
is private without anyone having to remember it.
"""
from flask import flash, redirect, request, url_for
from flask_login import LoginManager, current_user

from ..database import db
from ..web import is_safe_path
from .repository import UserRepository

login_manager = LoginManager()

# what a visitor can open without logging in (static: the css and scripts)
PUBLIC_ENDPOINTS = {"auth.login", "auth.register", "static"}


@login_manager.user_loader
def load_user(user_id):
    # the id comes from the session cookie as text; a deleted account gives None,
    # which Flask-Login treats as "not logged in"
    try:
        return UserRepository(db.session).get(int(user_id))
    except ValueError:
        return None


def _page_to_return_to():
    """The page to open after logging in, or None for the dashboard."""
    if request.method == "GET":
        # full_path keeps the filters; it ends with "?" when there are none
        target = request.full_path.rstrip("?")
    else:
        # a form can't be sent again after the login, so go to the page it was on
        target = request.form.get("next", "")
    return target if is_safe_path(target) else None


def require_login():
    # no endpoint: the address doesn't exist, let the 404 page answer
    if request.endpoint is None or request.endpoint in PUBLIC_ENDPOINTS:
        return None
    if current_user.is_authenticated:
        return None
    flash("Please log in first.", "error")
    return redirect(url_for("auth.login", next=_page_to_return_to()))


def init_app(app):
    login_manager.init_app(app)
    app.before_request(require_login)
