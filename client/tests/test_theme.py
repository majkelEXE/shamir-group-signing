"""Style sheet, font and login window of the desktop application."""

from pathlib import Path

import pytest
from PySide6.QtGui import QColor, QFontDatabase, QFontMetrics
from PySide6.QtSvg import QSvgRenderer

from client.app.gui.theme import FONT_FAMILY, build_style_sheet, icon_path
from client.app.gui.theme.colors import AVATAR_COLORS, Color, avatar_color
from client.app.gui.theme.svg_icons import load_icon
from client.app.gui.windows.login_window import LoginWindow


@pytest.fixture
def login_window(qt_app):
    window = LoginWindow("127.0.0.1:8000")
    yield window
    window.deleteLater()


def test_style_sheet_has_no_unresolved_names():
    assert "$" not in build_style_sheet()


def test_bundled_icons_are_valid_and_can_be_recolored(qt_app):
    icons = sorted(Path(icon_path("key")).parent.glob("*.svg"))

    assert icons
    for path in icons:
        assert QSvgRenderer(str(path)).isValid()
        assert not load_icon(path.stem, Color.SUCCESS).isNull()


def test_colors_are_valid():
    assert all(QColor(color).isValid() for color in [*Color, *AVATAR_COLORS])


def test_team_members_have_different_avatar_colors():
    assert len({avatar_color(name) for name in ("maciej", "piotr", "mateusz", "michal")}) == 4


def test_bundled_font_covers_polish_letters(qt_app):
    assert FONT_FAMILY in QFontDatabase.families()
    metrics = QFontMetrics(qt_app.font())
    assert all(metrics.inFont(letter) for letter in "ąćęłńóśźżĄĆĘŁŃÓŚŹŻ„”…—")


def test_login_window_emits_valid_credentials(login_window):
    submitted = []
    login_window.submitted.connect(lambda *values: submitted.append(values))
    login_window._username.setText(" michal ")
    login_window._password.setText("haslo123")

    login_window._login_button.click()

    assert submitted == [("127.0.0.1:8000", "michal", "haslo123")]
    assert login_window._error.isHidden()
    assert not login_window._login_button.isEnabled()


@pytest.mark.parametrize(
    ("address", "username", "password"),
    [("127.0.0.1", "michal", "x"), ("127.0.0.1:0", "michal", "x"),
     ("127.0.0.1:8000", " ", "x"), ("127.0.0.1:8000", "michal", "")],
    ids=["no port", "port out of range", "blank username", "no password"],
)
def test_login_window_reports_invalid_input(login_window, address, username, password):
    submitted = []
    login_window.submitted.connect(lambda *values: submitted.append(values))
    login_window._address.setText(address)
    login_window._username.setText(username)
    login_window._password.setText(password)

    login_window._login_button.click()

    assert submitted == []
    assert login_window._error.text()
    assert login_window._error.property("status") == "error"
    assert not login_window._error.isHidden()
    assert login_window._login_button.isEnabled()
