import pytest
from flask.testing import FlaskClient
from flask_migrate import upgrade

from finance_tracker import create_app
from finance_tracker.auth.models import User
from finance_tracker.auth.repository import UserRepository
from finance_tracker.database import db


class Client(FlaskClient):
    """Every request gets its own app context, like in the real app.

    Without this, a request made while a test holds an app context open (the
    session fixture) would reuse that context and its `g`, where Flask-Login
    keeps the logged-in user. Then one client would look logged in as another.
    """

    def open(self, *args, **kwargs):
        with self.application.app_context():
            return super().open(*args, **kwargs)


@pytest.fixture
def app(tmp_path):
    # every test gets its own empty database, so the real one is never touched
    app = create_app({
        "TESTING": True,
        # most tests post without opening the page first; test_csrf.py turns it on
        "WTF_CSRF_ENABLED": False,
        "DATABASE": str(tmp_path / "test.db"),
    })
    app.test_client_class = Client
    # the real migrations, so tests use exactly the tables everyone else gets
    with app.app_context():
        upgrade()
    return app


@pytest.fixture
def anonymous(app):
    """A browser that is not logged in."""
    return app.test_client()


@pytest.fixture
def user_id(app):
    """The account that client is logged in with."""
    with app.app_context():
        # no real password: hashing one for every test would be slow
        user = User(email="tester@example.com", password_hash="unused")
        db.session.add(user)
        db.session.commit()
        return user.id


@pytest.fixture
def client(app, user_id):
    """A browser that is logged in, because every page needs it."""
    client = app.test_client()
    with client.session_transaction() as session:
        session["_user_id"] = str(user_id)  # what login_user() stores
    return client


@pytest.fixture
def app_context(app):
    # one app context for the test's own database work (requests get their own, see Client)
    with app.app_context():
        yield


@pytest.fixture
def session(app_context):
    """The SQLAlchemy session that the repositories use."""
    return db.session


PASSWORD = "correct horse"


@pytest.fixture
def make_user(app):
    """Create an account straight in the database; returns its id."""
    def _make(email="ann@example.com", password=PASSWORD):
        with app.app_context():
            return UserRepository(db.session).add(email, password).id
    return _make


def log_in(client, email="ann@example.com", password=PASSWORD, next_url=None):
    """Post the login form, like a person would."""
    form = {"email": email, "password": password}
    if next_url is not None:
        form["next"] = next_url
    return client.post("/login", data=form)


@pytest.fixture
def add_expense(client):
    """Post the add-expense form; any field can be overridden."""
    def _add(**fields):
        form = {"description": "Lunch", "amount": "12.50", "date": "2026-11-05", "category": "Food"}
        form.update(fields)
        return client.post("/expenses/add", data=form)
    return _add
