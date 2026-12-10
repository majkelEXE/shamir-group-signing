"""Signing requests as clickable cards and rows."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout

from client.app.gui.widgets import (
    CardButton,
    DocumentThumbnail,
    ElidedLabel,
    ShareMeter,
    ShareTile,
    Status,
    StatusLabel,
    StatusTag,
    format_datetime,
    make_label,
)
from client.app.models import SignRequestSummary

_MAX_TILES = 6


def _passive_label(text: str) -> QLabel:
    """Label that leaves clicks to the card."""
    label = make_label(text, "muted", wrap=False)
    label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
    return label


def _approval_tiles(request: SignRequestSummary) -> list[ShareTile]:
    """Only the initiator is known by name in a list of requests."""
    initiator = ShareTile(done=request.approvals > 0, username=request.initiator_username)
    others = [ShareTile(done=index < request.approvals) for index in range(1, request.threshold)]
    return [initiator, *others]


class RequestCard(CardButton):
    """Large card for a request that waits for a decision."""

    def __init__(self, request: SignRequestSummary, warning: str = "") -> None:
        super().__init__()
        self.setAccessibleName(request.doc_name)
        text = QVBoxLayout()
        text.setSpacing(6)
        text.addStretch()
        text.addWidget(ElidedLabel(request.doc_name, "title3"))
        text.addWidget(ElidedLabel(
            f"{request.initiator_username}, grupa {request.group_name}, "
            f"{format_datetime(request.created_at)}",
            "muted",
        ))
        if warning:
            label = StatusLabel()
            label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            label.show_message(warning, Status.ERROR)
            text.addWidget(label)
        text.addStretch()

        progress = QVBoxLayout()
        progress.setSpacing(8)
        progress.addStretch()
        if request.threshold <= _MAX_TILES:
            meter = ShareMeter()
            meter.set_tiles(_approval_tiles(request))
            progress.addWidget(meter, alignment=Qt.AlignmentFlag.AlignRight)
        progress.addWidget(
            _passive_label(f"{request.approvals} z {request.threshold} udziałów"),
            alignment=Qt.AlignmentFlag.AlignRight,
        )
        progress.addStretch()

        layout = QHBoxLayout(self)
        layout.setContentsMargins(20, 20, 24, 20)
        layout.setSpacing(22)
        layout.addWidget(DocumentThumbnail())
        layout.addLayout(text, stretch=1)
        layout.addLayout(progress)


class RequestRow(CardButton):
    """Compact row with the result of a request; inside a group its name is left out."""

    def __init__(self, request: SignRequestSummary, in_group: bool = False) -> None:
        super().__init__()
        self.setAccessibleName(request.doc_name)
        author = request.initiator_username
        approvals = f"{request.approvals} z {request.threshold}"
        place = approvals if in_group else f"grupa {request.group_name}"
        text = QVBoxLayout()
        text.setSpacing(2)
        text.addWidget(ElidedLabel(request.doc_name, "field"))
        text.addWidget(ElidedLabel(f"{author}, {place}", "muted"))

        status = StatusTag()
        status.show_request_status(request.status)
        status.setFixedWidth(118)
        created_at = _passive_label(format_datetime(request.created_at))
        created_at.setFixedWidth(136)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(20, 13, 16, 13)
        layout.setSpacing(16)
        layout.addLayout(text, stretch=1)
        layout.addWidget(status)
        if not in_group:
            count = _passive_label(f"{approvals} udziałów")
            count.setFixedWidth(116)
            layout.addWidget(count)
        layout.addWidget(created_at)
