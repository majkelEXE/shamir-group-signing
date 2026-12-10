"""Signing requests waiting for the logged-in user's decision."""

from hashlib import sha256

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QVBoxLayout,
    QWidget,
)

from client.app.gui.widgets import (
    Button,
    ButtonVariant,
    Status,
    StatusLabel,
    Table,
    format_datetime,
    show_not_implemented,
)
from client.app.models import SignRequestDetail


def document_preview(content: bytes) -> str:
    try:
        return content.decode("utf-8")
    except UnicodeDecodeError:
        return (
            "Podgląd jest dostępny tylko dla plików tekstowych. "
            f"Rozmiar dokumentu: {len(content)} B."
        )


class IncomingRequestsTab(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self._requests: list[SignRequestDetail] = []

        self._table = Table(["Dokument", "Grupa", "Inicjator", "Utworzono", "Zebrane udziały"])
        self._table.itemSelectionChanged.connect(self._show_selected)

        self._digest = QLabel()
        self._digest.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self._digest_check = StatusLabel()
        self._preview = QPlainTextEdit()
        self._preview.setReadOnly(True)
        self._reason = QLineEdit()
        self._reason.setPlaceholderText("Powód odrzucenia (opcjonalnie)")
        self._reason.setMaxLength(500)

        self._approve = Button("Zatwierdź", ButtonVariant.PRIMARY)
        self._reject = Button("Odrzuć", ButtonVariant.DANGER)
        buttons = QHBoxLayout()
        for button in (self._approve, self._reject):
            button.clicked.connect(lambda: show_not_implemented(self))
            buttons.addWidget(button)
        buttons.addWidget(self._reason, stretch=1)

        info = QFormLayout()
        info.addRow("SHA-256", self._digest)
        info.addRow("Kontrola skrótu", self._digest_check)

        self._details = QGroupBox("Szczegóły prośby")
        details_layout = QVBoxLayout(self._details)
        details_layout.addLayout(info)
        details_layout.addWidget(self._preview, stretch=1)
        details_layout.addLayout(buttons)

        layout = QVBoxLayout(self)
        layout.addWidget(self._table, stretch=1)
        layout.addWidget(self._details, stretch=2)
        self._show_selected()

    def set_requests(self, requests: list[SignRequestDetail]) -> None:
        self._requests = list(requests)
        self._table.set_rows([
            [
                request.doc_name,
                request.group_name,
                request.initiator_username,
                format_datetime(request.created_at),
                f"{request.approvals} z {request.threshold}",
            ]
            for request in self._requests
        ])
        self._show_selected()

    def _show_selected(self) -> None:
        row = self._table.selected_row()
        request = self._requests[row] if row is not None else None
        self._details.setEnabled(request is not None)
        self._reason.clear()
        if request is None:
            self._details.setTitle("Szczegóły prośby")
            for label in (self._digest, self._digest_check):
                label.clear()
            self._preview.clear()
            return

        self._details.setTitle(f"Prośba „{request.doc_name}” od {request.initiator_username}")
        self._digest.setText(request.doc_sha256)
        self._preview.setPlainText(document_preview(request.doc_content))

        digest_matches = sha256(request.doc_content).hexdigest() == request.doc_sha256
        if digest_matches:
            self._digest_check.show_message(
                "Skrót pobranego dokumentu jest zgodny.", Status.SUCCESS
            )
        else:
            self._digest_check.show_message(
                "Skrót pobranego dokumentu się nie zgadza. Dokument został zmieniony "
                "lub uszkodzony, więc nie można go zatwierdzić.",
                Status.ERROR,
            )
        self._approve.setEnabled(digest_matches)
