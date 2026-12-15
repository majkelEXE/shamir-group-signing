"""State of the open signing request and the decision of the logged-in user."""

from hashlib import sha256

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QScrollArea, QVBoxLayout, QWidget

from client.app.gui.available_actions import can_decide
from client.app.gui.widgets import (
    Button,
    ButtonVariant,
    ShareMeter,
    ShareTile,
    Status,
    StatusLabel,
    StatusTag,
    group_hex,
    make_label,
)
from client.app.models import Decision, SignRequestDetail, SignRequestStatus


class RequestPanel(QFrame):
    approve_requested = Signal()
    reject_requested = Signal()
    cancel_requested = Signal()
    save_signature_requested = Signal()

    def __init__(self, user_id: int) -> None:
        super().__init__()
        self._user_id = user_id
        self.setObjectName("requestPanel")

        self._status = StatusTag()
        self._meter = ShareMeter(tile_size=56)
        self._approvals = make_label("", "muted")
        self._digest_check = StatusLabel()
        self._digest = make_label("", "mono")
        self._digest.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self._missing_share = StatusLabel()

        self._approve = Button("Zatwierdź", ButtonVariant.PRIMARY)
        self._reject = Button("Odrzuć", ButtonVariant.DANGER)
        self._cancel = Button("Anuluj prośbę", ButtonVariant.DANGER)
        self._save_signature = Button("Zapisz podpis…", ButtonVariant.PRIMARY)
        for button, signal in (
            (self._approve, self.approve_requested),
            (self._reject, self.reject_requested),
            (self._cancel, self.cancel_requested),
            (self._save_signature, self.save_signature_requested),
        ):
            button.clicked.connect(lambda _checked=False, signal=signal: signal.emit())

        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(20, 18, 20, 12)
        layout.setSpacing(8)
        for title, widgets in (
            ("Stan prośby", (self._status,)),
            ("Zebrane udziały", (self._meter, self._approvals)),
            ("Zgodność dokumentu", (self._digest_check, self._digest)),
        ):
            layout.addWidget(make_label(title, "section"))
            for widget in widgets:
                layout.addWidget(widget)
            layout.addSpacing(14)
        layout.addStretch()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(content)

        actions = QVBoxLayout()
        actions.setContentsMargins(20, 8, 20, 20)
        actions.setSpacing(8)
        for widget in (
            self._missing_share, self._approve, self._reject, self._cancel, self._save_signature
        ):
            actions.addWidget(widget)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(scroll, stretch=1)
        outer.addLayout(actions)

    def show_request(self, request: SignRequestDetail, has_share: bool) -> None:
        self._status.show_request_status(request.status)
        approved_by = [
            response.username
            for response in request.responses
            if response.decision is Decision.APPROVED
        ]
        missing = max(request.threshold - len(approved_by), 0)
        self._meter.set_tiles([
            *(ShareTile(done=True, username=username) for username in approved_by),
            *(ShareTile(done=False) for _ in range(missing)),
        ])
        self._approvals.setText(f"{request.approvals} z {request.threshold} potrzebnych")

        digest_matches = sha256(request.doc_content).hexdigest() == request.doc_sha256
        if digest_matches:
            self._digest_check.show_message("Skrót się zgadza", Status.SUCCESS)
            self._digest.setText(group_hex(request.doc_sha256))
        else:
            self._digest_check.show_message(
                "Skrót się nie zgadza. Dokument zmieniono lub uszkodzono, "
                "więc nie można go zatwierdzić.",
                Status.ERROR,
            )
        self._digest.setVisible(digest_matches)

        decides = can_decide(request, self._user_id)
        is_mine = request.initiator_id == self._user_id
        self._approve.setVisible(decides)
        self._approve.setEnabled(digest_matches and has_share)
        self._reject.setVisible(decides)
        self._cancel.setVisible(is_mine and request.status is SignRequestStatus.PENDING)
        self._save_signature.setVisible(request.status is SignRequestStatus.COMPLETED)
        self._missing_share.hide()
        if decides and not has_share:
            self._missing_share.show_message(
                "Na tym komputerze nie ma pliku Twojego udziału.", Status.WARNING
            )
