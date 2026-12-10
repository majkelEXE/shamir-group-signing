"""Window for the server address and login credentials."""

import re

from PySide6.QtCore import Qt, Signal
from PySide6.QtSvgWidgets import QSvgWidget
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QLineEdit, QVBoxLayout, QWidget

from client.app.gui.theme import icon_path
from client.app.gui.widgets import Button, ButtonVariant, ShareCurve, Status, StatusLabel

_ADDRESS_PATTERN = re.compile(r"^[A-Za-z0-9.\-]+:(\d{1,5})$")


def is_valid_server_address(address: str) -> bool:
    """Accept host:port with a port between 1 and 65535."""
    match = _ADDRESS_PATTERN.match(address)
    return match is not None and 1 <= int(match.group(1)) <= 65535


def _label(text: str, role: str) -> QLabel:
    label = QLabel(text)
    label.setProperty("role", role)
    label.setWordWrap(True)
    return label


class LoginWindow(QWidget):
    """Collect the server address, username and password.

    The window only validates the input and emits ``submitted``; the caller
    performs the login and reports the result with ``show_error`` or ``close``.
    """

    submitted = Signal(str, str, str)

    def __init__(self, server_address: str | None = None) -> None:
        super().__init__()
        self.setWindowTitle("Logowanie")
        self.setMinimumSize(900, 620)
        self.resize(1080, 700)

        self._address = QLineEdit(server_address or "")
        self._address.setPlaceholderText("192.168.1.100:8000")
        self._username = QLineEdit()
        self._password = QLineEdit()
        self._password.setEchoMode(QLineEdit.EchoMode.Password)

        self._error = StatusLabel()
        self._error.hide()

        self._login_button = Button("Zaloguj", ButtonVariant.PRIMARY)
        self._login_button.clicked.connect(self._submit)
        for field in (self._address, self._username, self._password):
            field.returnPressed.connect(self._submit)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._build_art(), stretch=11)
        layout.addWidget(self._build_form(), stretch=10)

        (self._username if server_address else self._address).setFocus()

    @staticmethod
    def _build_art() -> QWidget:
        art = QFrame()
        art.setObjectName("loginArt")
        layout = QVBoxLayout(art)
        layout.setContentsMargins(48, 40, 48, 44)
        layout.setSpacing(10)
        layout.addWidget(ShareCurve(), stretch=1)
        layout.addWidget(_label("Jeden klucz,\nwielu właścicieli", "title"))
        layout.addWidget(_label(
            "Trzy punkty wystarczą, żeby odtworzyć krzywą, a z nią klucz. "
            "Dwa nie zdradzają niczego.",
            "lead",
        ))
        return art

    def _build_form(self) -> QWidget:
        form = QWidget()
        layout = QVBoxLayout(form)
        layout.setContentsMargins(64, 40, 64, 40)
        layout.setSpacing(8)
        layout.addStretch()
        layout.addWidget(_label("Zaloguj się", "title"))
        for text, field in (
            ("Adres serwera", self._address),
            ("Login", self._username),
            ("Hasło", self._password),
        ):
            layout.addSpacing(12)
            label = _label(text, "field")
            label.setBuddy(field)
            layout.addWidget(label)
            field.setMinimumHeight(48)
            layout.addWidget(field)
        layout.addSpacing(12)
        layout.addWidget(self._error)
        self._login_button.setMinimumHeight(50)
        layout.addWidget(self._login_button)

        lock = QSvgWidget(icon_path("lock"))
        lock.setFixedSize(20, 20)
        note = QHBoxLayout()
        note.setSpacing(12)
        note.addWidget(lock, alignment=Qt.AlignmentFlag.AlignTop)
        note.addWidget(
            _label("Aplikacja połączy się tylko z serwerem, którego certyfikat zna.", "muted"),
            stretch=1,
        )
        layout.addSpacing(12)
        layout.addLayout(note)
        layout.addStretch()
        return form

    def show_error(self, message: str) -> None:
        """Display an error and let the user try again."""
        self.set_busy(False)
        self._error.show_message(message, Status.ERROR)

    def reset(self) -> None:
        """Prepare the form for a new login, keeping the address and username."""
        self.set_busy(False)
        self._password.clear()
        self._error.hide()
        self._password.setFocus()

    def set_busy(self, busy: bool) -> None:
        """Block the form while a login request is running."""
        for widget in (self._address, self._username, self._password, self._login_button):
            widget.setEnabled(not busy)

    def _submit(self) -> None:
        address = self._address.text().strip()
        username = self._username.text().strip()
        password = self._password.text()

        if not is_valid_server_address(address):
            self.show_error("Podaj adres serwera w formacie host:port, np. 192.168.1.100:8000.")
            return
        if not username or not password:
            self.show_error("Podaj login i hasło.")
            return

        self._error.hide()
        self.set_busy(True)
        self.submitted.emit(address, username, password)
