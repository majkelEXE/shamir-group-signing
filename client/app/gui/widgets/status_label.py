"""Message colored by its meaning."""

from enum import StrEnum

from PySide6.QtWidgets import QLabel


class Status(StrEnum):
    SUCCESS = "success"
    ERROR = "error"


class StatusLabel(QLabel):
    def __init__(self) -> None:
        super().__init__()
        self.setWordWrap(True)

    def show_message(self, text: str, status: Status) -> None:
        self.setText(text)
        self.setProperty("status", status.value)
        # Qt does not apply property selectors again after the property changes.
        self.style().unpolish(self)
        self.style().polish(self)
        self.show()
