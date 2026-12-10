"""One signing request: the document, the check of its hash and the decision."""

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

from client.app.core.session import Session
from client.app.gui.widgets import (
    SIGN_REQUEST_STATUS_LABELS,
    Button,
    ButtonVariant,
    Status,
    StatusLabel,
    group_hex,
    show_not_implemented,
)
from client.app.models import SignRequestDetail, SignRequestStatus


def document_preview(content: bytes) -> str:
    try:
        return content.decode("utf-8")
    except UnicodeDecodeError:
        return (
            "Podgląd jest dostępny tylko dla plików tekstowych. "
            f"Rozmiar dokumentu: {len(content)} B."
        )


class RequestDetailsTab(QWidget):
    def __init__(self, session: Session) -> None:
        super().__init__()
        self._session = session

        self._status = QLabel()
        self._approvals = QLabel()
        self._digest = QLabel()
        self._digest.setWordWrap(True)
        self._digest.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self._digest_check = StatusLabel()
        self._preview = QPlainTextEdit()
        self._preview.setReadOnly(True)

        self._approve = Button("Zatwierdź", ButtonVariant.PRIMARY)
        self._reject = Button("Odrzuć", ButtonVariant.DANGER)
        self._reason = QLineEdit()
        self._reason.setPlaceholderText("Powód odrzucenia (opcjonalnie)")
        self._reason.setMaxLength(500)
        self._cancel = Button("Anuluj prośbę", ButtonVariant.DANGER)
        self._save_signature = Button("Zapisz podpis…", ButtonVariant.PRIMARY)
        buttons = QHBoxLayout()
        for button in (self._approve, self._save_signature, self._cancel, self._reject):
            button.clicked.connect(lambda: show_not_implemented(self))
            buttons.addWidget(button)
        buttons.addWidget(self._reason, stretch=1)
        buttons.addStretch()

        info = QFormLayout()
        info.setHorizontalSpacing(24)
        info.setVerticalSpacing(10)
        info.addRow("Status", self._status)
        info.addRow("Zebrane udziały", self._approvals)
        info.addRow("SHA-256", self._digest)
        info.addRow("Kontrola skrótu", self._digest_check)

        details = QGroupBox("Dokument")
        details_layout = QVBoxLayout(details)
        details_layout.setSpacing(16)
        details_layout.addLayout(info)
        details_layout.addWidget(self._preview, stretch=1)
        details_layout.addLayout(buttons)

        layout = QVBoxLayout(self)
        layout.addWidget(details)

    def set_request(self, request: SignRequestDetail) -> None:
        self._status.setText(SIGN_REQUEST_STATUS_LABELS[request.status])
        self._approvals.setText(f"{request.approvals} z {request.threshold}")
        self._digest.setText(group_hex(request.doc_sha256))
        self._preview.setPlainText(document_preview(request.doc_content))
        self._reason.clear()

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

        is_pending = request.status is SignRequestStatus.PENDING
        is_mine = request.initiator_id == self._session.user_id
        self._approve.setEnabled(digest_matches)
        for widget in (self._approve, self._reject, self._reason):
            widget.setVisible(is_pending and not is_mine)
        self._cancel.setVisible(is_pending and is_mine)
        self._save_signature.setVisible(request.status is SignRequestStatus.COMPLETED)
