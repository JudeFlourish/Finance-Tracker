"""Password hashing. The only place that knows how passwords are stored.

werkzeug (comes with Flask) hashes with scrypt and a random salt, so the same
password gives a different hash every time, and the hash can't be turned back
into the password.
"""
from functools import cache

from werkzeug.security import check_password_hash, generate_password_hash


def hash_password(password):
    return generate_password_hash(password)


def check_password(password_hash, password):
    """True when password is the one the hash was made from."""
    return check_password_hash(password_hash, password)


@cache
def _dummy_hash():
    # made once, the first time someone logs in with an unknown email
    return generate_password_hash("not a real password")


def waste_a_check(password):
    """Do the same slow work as a real check, for an email that has no account.

    Without it, a wrong email would answer faster than a wrong password, and
    timing the answer would tell an attacker which emails have accounts.
    """
    check_password_hash(_dummy_hash(), password)
