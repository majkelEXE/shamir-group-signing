"""Starting a signing request and tracking the user's pending requests."""

from hashlib import sha256

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QVBoxLayout,
    QWidget,
)

from client.app.gui.widgets import (
    Button,
    ButtonVariant,
    FileField,
    Table,
    format_datetime,
    show_not_implemented,
)
from client.app.models import GroupDetail, LocalShare, SignRequestStatus, SignRequestSummary
from client.app.storage.documents import read_document


class NewSignatureTab(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self._pending: list[SignRequestSummary] = []

        self._share = QComboBox()
        self._share.currentIndexChanged.connect(self._update_form)
        self._document = FileField("Wybierz dokument do podpisu")
        self._document.path_changed.connect(self._show_digest)
        self._digest = QLabel("—")
        self._digest.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self._password = QLineEdit()
        self._password.setEchoMode(QLineEdit.EchoMode.Password)
        self._password.textChanged.connect(self._update_form)
        self._send = Button("Wyślij prośbę", ButtonVariant.PRIMARY)
        self._send.clicked.connect(lambda: show_not_implemented(self))

        form = QFormLayout()
        form.addRow("Udział", self._share)
        form.addRow("Dokument", self._document)
        form.addRow("SHA-256", self._digest)
        form.addRow("Hasło udziału", self._password)
        new_request = QGroupBox("Nowa prośba o podpis")
        new_request_layout = QVBoxLayout(new_request)
        new_request_layout.addLayout(form)
        new_request_layout.addWidget(self._send, alignment=Qt.AlignmentFlag.AlignLeft)

        self._requests = Table(["Dokument", "Grupa", "Zebrane udziały", "Utworzono"])
        self._requests.itemSelectionChanged.connect(self._update_form)
        self._cancel = Button("Anuluj prośbę", ButtonVariant.DANGER)
        self._cancel.clicked.connect(lambda: show_not_implemented(self))
        cancel_row = QHBoxLayout()
        cancel_row.addWidget(self._cancel)
        cancel_row.addStretch()
        pending = QGroupBox("Moje oczekujące prośby")
        pending_layout = QVBoxLayout(pending)
        pending_layout.addWidget(self._requests)
        pending_layout.addLayout(cancel_row)

        layout = QVBoxLayout(self)
        layout.addWidget(new_request)
        layout.addWidget(pending, stretch=1)
        self._update_form()

    def set_data(
        self,
        shares: list[LocalShare],
        groups: list[GroupDetail],
        my_requests: list[SignRequestSummary],
    ) -> None:
        group_names = {group.key_id: group.name for group in groups if group.key_id}
        self._share.clear()
        for share in shares:
            group_name = group_names.get(share.key_id, "nieznana grupa")
            self._share.addItem(f"{share.label} (grupa {group_name})", share)

        self._pending = [r for r in my_requests if r.status is SignRequestStatus.PENDING]
        self._requests.set_rows([
            [
                request.doc_name,
                request.group_name,
                f"{request.approvals} z {request.threshold}",
                format_datetime(request.created_at),
            ]
            for request in self._pending
        ])
        self._update_form()

    def _show_digest(self, path: str) -> None:
        try:
            self._digest.setText(sha256(read_document(path)).hexdigest())
        except OSError as error:
            self._digest.setText(f"Nie można odczytać pliku: {error.strerror}")
        self._update_form()

    def _update_form(self) -> None:
        self._send.setEnabled(
            self._share.currentIndex() >= 0
            and bool(self._document.path())
            and bool(self._password.text())
        )
        self._cancel.setEnabled(self._requests.selected_row() is not None)
