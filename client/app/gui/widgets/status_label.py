"""Texts colored by their meaning."""

from enum import StrEnum

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel

from client.app.gui.widgets.labels import SIGN_REQUEST_STATUS_LABELS
from client.app.gui.widgets.styling import set_style_property
from client.app.models import SignRequestStatus


class Status(StrEnum):
    SUCCESS = "success"
    WARNING = "warning"
    ERROR = "error"
    NEUTRAL = "neutral"


SIGN_REQUEST_STATUS_COLORS = {
    SignRequestStatus.PENDING: Status.WARNING,
    SignRequestStatus.COMPLETED: Status.SUCCESS,
    SignRequestStatus.FAILED: Status.ERROR,
    SignRequestStatus.CANCELLED: Status.NEUTRAL,
    SignRequestStatus.EXPIRED: Status.NEUTRAL,
}


class StatusLabel(QLabel):
    """Message that can change together with its color."""

    def __init__(self) -> None:
        super().__init__()
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setWordWrap(True)

    def show_message(self, text: str, status: Status) -> None:
        self.setText(text)
        set_style_property(self, "status", status.value)
        self.show()


class StatusTag(StatusLabel):
    """One-line state of a signing request."""

    def __init__(self) -> None:
        super().__init__()
        self.setWordWrap(False)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def show_request_status(self, status: SignRequestStatus) -> None:
        self.show_message(
            f"●  {SIGN_REQUEST_STATUS_LABELS[status]}", SIGN_REQUEST_STATUS_COLORS[status]
        )
