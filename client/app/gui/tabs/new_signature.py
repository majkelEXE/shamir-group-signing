"""Asking the selected group to sign a document."""

from hashlib import sha256

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFormLayout, QGroupBox, QLabel, QLineEdit, QVBoxLayout, QWidget

from client.app.gui.widgets import (
    Button,
    ButtonVariant,
    FileField,
    group_hex,
    show_not_implemented,
)
from client.app.models import GroupDetail, LocalShare
from client.app.storage.documents import read_document


class NewSignatureTab(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self._has_share = False

        self._hint = QLabel()
        self._hint.setWordWrap(True)
        self._share = QLabel()
        self._share.setTextFormat(Qt.TextFormat.PlainText)
        self._document = FileField("Wybierz dokument do podpisu")
        self._document.path_changed.connect(self._show_digest)
        self._digest = QLabel()
        self._digest.setWordWrap(True)
        self._digest.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self._password = QLineEdit()
        self._password.setEchoMode(QLineEdit.EchoMode.Password)
        self._password.textChanged.connect(self._update_form)
        self._send = Button("Wyślij prośbę", ButtonVariant.PRIMARY)
        self._send.clicked.connect(lambda: show_not_implemented(self))

        form = QFormLayout()
        form.setHorizontalSpacing(24)
        form.setVerticalSpacing(12)
        form.addRow("Dokument", self._document)
        form.addRow("SHA-256", self._digest)
        form.addRow("Udział", self._share)
        form.addRow("Hasło udziału", self._password)
        new_request = QGroupBox("Nowa prośba o podpis")
        new_request_layout = QVBoxLayout(new_request)
        new_request_layout.setSpacing(16)
        new_request_layout.addLayout(form)
        new_request_layout.addWidget(self._send, alignment=Qt.AlignmentFlag.AlignLeft)

        layout = QVBoxLayout(self)
        layout.addWidget(self._hint)
        layout.addWidget(new_request)
        layout.addStretch()

    def set_group(self, group: GroupDetail, share: LocalShare | None) -> None:
        """Start an empty form using the local share that belongs to the group's key."""
        self._has_share = share is not None
        self._share.setText(
            share.label if share else "Na tym komputerze nie ma pliku udziału tej grupy."
        )
        self._hint.setText(
            f"Twój udział od razu liczy się do progu. Potrzebne zatwierdzenia: {group.threshold - 1}."
        )
        self._document.clear()
        self._digest.setText("—")
        self._password.clear()
        self._update_form()

    def _show_digest(self, path: str) -> None:
        try:
            self._digest.setText(group_hex(sha256(read_document(path)).hexdigest()))
        except OSError as error:
            self._digest.setText(f"Nie można odczytać pliku: {error.strerror}")
        self._update_form()

    def _update_form(self) -> None:
        self._send.setEnabled(
            self._has_share and bool(self._document.path()) and bool(self._password.text())
        )
