"""Offline verification of a detached signature with a group public key."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFormLayout, QLabel, QVBoxLayout, QWidget

from client.app.gui.widgets import Button, ButtonVariant, FileField, show_not_implemented


class VerifyTab(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self._document = FileField("Wybierz dokument")
        self._signature = FileField("Wybierz podpis", "Podpis (*.sig);;Wszystkie pliki (*)")
        self._public_key = FileField(
            "Wybierz klucz publiczny grupy", "Klucz publiczny (*.pem);;Wszystkie pliki (*)"
        )
        for field in (self._document, self._signature, self._public_key):
            field.path_changed.connect(self._update_form)

        hint = QLabel(
            "Weryfikacja działa lokalnie. Nie wymaga połączenia z serwerem, konta ani udziałów."
        )
        hint.setWordWrap(True)
        self._verify = Button("Sprawdź podpis", ButtonVariant.PRIMARY)
        self._verify.clicked.connect(lambda: show_not_implemented(self))

        form = QFormLayout()
        form.addRow("Dokument", self._document)
        form.addRow("Podpis (.sig)", self._signature)
        form.addRow("Klucz publiczny (.pem)", self._public_key)

        layout = QVBoxLayout(self)
        layout.addWidget(hint)
        layout.addLayout(form)
        layout.addWidget(self._verify, alignment=Qt.AlignmentFlag.AlignLeft)
        layout.addStretch()
        self._update_form()

    def _update_form(self) -> None:
        self._verify.setEnabled(
            all(field.path() for field in (self._document, self._signature, self._public_key))
        )
