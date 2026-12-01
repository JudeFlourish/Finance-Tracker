"""Every password field has a Show / Hide button."""
import re
from html.parser import HTMLParser
from pathlib import Path

import pytest

TEMPLATES = Path(__file__).parent.parent / "finance_tracker" / "templates"
PAGES = [
    ("/login", [("password", "password", "current-password")]),
    ("/register", [("password", "password", "new-password"), ("confirm", "confirm password", "new-password")]),
    ("/account/password", [("current", "current password", "current-password"),
                           ("password", "new password", "new-password"),
                           ("confirm", "confirm new password", "new-password")]),
]


class Fields(HTMLParser):
    """The password inputs and Show buttons of a page, and all its ids."""

    def __init__(self, html):
        super().__init__()
        self.inputs, self.buttons, self.ids = [], [], []
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if "id" in attrs:
            self.ids.append(attrs["id"])
        if tag == "input" and attrs.get("type") == "password":
            self.inputs.append(attrs)
        if tag == "button" and attrs.get("class") == "password-toggle":
            self.buttons.append(attrs)


@pytest.fixture
def open_page(client, anonymous):
    def _open(url):
        # login and register send a logged-in user away
        return (client if url.startswith("/account") else anonymous).get(url).text
    return _open


@pytest.mark.parametrize("url, expected", PAGES)
def test_every_password_field_has_its_own_button(open_page, url, expected):
    fields = Fields(open_page(url))
    assert [(i["id"], i["name"], i["autocomplete"]) for i in fields.inputs] == [(n, n, a) for n, _, a in expected]
    assert [(b["aria-controls"], b["data-label"]) for b in fields.buttons] == [(n, label) for n, label, _ in expected]
    assert [b["aria-label"] for b in fields.buttons] == [f"Show {label}" for _, label, _ in expected]
    assert len(fields.ids) == len(set(fields.ids))  # a button finds its field by id


@pytest.mark.parametrize("url, _", PAGES)
def test_button_never_sends_the_form_and_waits_for_the_script(open_page, url, _):
    page = open_page(url)
    for button in Fields(page).buttons:
        assert button["type"] == "button"
        assert "hidden" in button
    assert 'src="/static/password.js"' in page


@pytest.mark.parametrize("url, _", PAGES)
def test_field_attributes(open_page, url, _):
    fields = Fields(open_page(url))
    for field in fields.inputs:
        assert "required" in field and "value" not in field
        assert field["autocapitalize"] == "none" and field["spellcheck"] == "false"
        is_new = field["autocomplete"] == "new-password"
        limits = ("8", "128") if is_new else (None, None)
        assert (field.get("minlength"), field.get("maxlength")) == limits
        if "aria-describedby" in field:
            assert field["aria-describedby"] in fields.ids
    if url != "/login":
        assert sum("aria-describedby" in f for f in fields.inputs) == 1


def test_only_the_current_password_has_the_focus(open_page):
    fields = Fields(open_page("/account/password"))
    assert [f["id"] for f in fields.inputs if "autofocus" in f] == ["current"]


def test_script_is_public(anonymous):
    assert anonymous.get("/static/password.js").status_code == 200


def test_no_template_writes_its_own_password_field():
    # a new page must use password_field from _forms.html, so it gets the button too
    written = {p.name for p in TEMPLATES.rglob("*.html") if re.search(r"""type=["']?password""", p.read_text())}
    assert written == {"_forms.html"}
