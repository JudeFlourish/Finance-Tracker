"""HTTP layer for accounts (US-10, US-11, US-15). No SQL and no validation rules in here."""
from flask import Blueprint, flash, redirect, render_template, request, session, url_for
from flask_login import current_user, login_user, logout_user
from sqlalchemy.exc import IntegrityError

from ..database import db
from ..validation import ValidationError
from ..web import is_safe_path
from .repository import UserRepository
from .validation import MIN_PASSWORD_LENGTH, parse_email, parse_new_password, validate_registration

bp = Blueprint("auth", __name__)

EMAIL_TAKEN = "An account with this email already exists."
# the same message for a wrong email and a wrong password, so it never says which
LOGIN_FAILED = "Invalid email or password."
WRONG_CURRENT_PASSWORD = "Your current password is not correct."


def _start_session(user):
    """Log the user in with a brand-new session.

    Whatever was in the session before (from before logging in) is thrown
    away, so nobody can prepare a session and then share it once it's logged in.
    """
    session.clear()
    login_user(user)


def _next_url():
    # where to go after logging in: the page that sent the user to /login,
    # but only a page on this site (see web.is_safe_path)
    target = request.values.get("next", "")
    return target if is_safe_path(target) else ""


# ---------- register (US-10) ----------

def _register_page(email="", status=200):
    # only the email is shown again after an error, never the password
    return render_template(
        "auth/register.html", email=email, min_length=MIN_PASSWORD_LENGTH,
    ), status


@bp.route("/register", methods=["GET", "POST"])
def register():
    # someone already logged in doesn't need a new account
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.home"))
    if request.method == "GET":
        return _register_page()

    typed_email = request.form.get("email", "")
    try:
        registration = validate_registration(request.form)
    except ValidationError as error:
        flash(str(error), "error")
        return _register_page(typed_email, 400)

    repo = UserRepository(db.session)
    if repo.get_by_email(registration.email) is not None:
        flash(EMAIL_TAKEN, "error")
        return _register_page(typed_email, 400)
    try:
        user = repo.add(registration.email, registration.password)
    except IntegrityError:
        # two sign-ups with the same email at the same moment: the UNIQUE rule catches the second
        flash(EMAIL_TAKEN, "error")
        return _register_page(typed_email, 400)

    _start_session(user)
    flash("Welcome! Your account is ready.", "success")
    return redirect(url_for("dashboard.home"))


# ---------- log in / log out (US-11) ----------

def _login_page(email="", status=200):
    return render_template("auth/login.html", email=email, next_url=_next_url()), status


@bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(_next_url() or url_for("dashboard.home"))
    if request.method == "GET":
        return _login_page()

    typed_email = request.form.get("email", "")
    password = request.form.get("password", "")
    try:
        # the same clean-up as when the account was made, so the email always matches
        email = parse_email(typed_email)
    except ValidationError:
        email = ""  # no account has it, so it fails below like any wrong email
    user = UserRepository(db.session).authenticate(email, password)
    if user is None:
        flash(LOGIN_FAILED, "error")
        return _login_page(typed_email, 400)

    _start_session(user)
    flash("You are logged in.", "success")
    return redirect(_next_url() or url_for("dashboard.home"))


# POST only: a plain link (GET) could be put on another site and log people out
@bp.post("/logout")
def logout():
    logout_user()
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("auth.login"))


# ---------- change password (US-15) ----------

def _change_password_page(status=200):
    # nothing that was typed is shown again: every field is a password
    return render_template("auth/change_password.html", min_length=MIN_PASSWORD_LENGTH), status


@bp.route("/account/password", methods=["GET", "POST"])
def change_password():
    if request.method == "GET":
        return _change_password_page()

    try:
        new = parse_new_password(request.form.get("password"), request.form.get("confirm"))
    except ValidationError as error:
        flash(str(error), "error")
        return _change_password_page(400)

    # always the logged-in user's own account: the form has no user id to change
    repo = UserRepository(db.session)
    if not repo.change_password(current_user.id, request.form.get("current", ""), new):
        flash(WRONG_CURRENT_PASSWORD, "error")
        return _change_password_page(400)

    flash("Your password has been changed.", "success")
    return redirect(url_for("dashboard.home"))
