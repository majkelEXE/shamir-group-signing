"""Short message shown for a moment at the bottom of a window."""

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QLabel, QWidget

_VISIBLE_MS = 3500
_BOTTOM_MARGIN = 48


class Toast(QLabel):
    def __init__(self, window: QWidget, message: str) -> None:
        super().__init__(message, window)
        self.setObjectName("toast")
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.adjustSize()
        self.move(
            (window.width() - self.width()) // 2,
            window.height() - self.height() - _BOTTOM_MARGIN,
        )
        timer = QTimer(self)
        timer.setSingleShot(True)
        timer.timeout.connect(self.deleteLater)
        timer.start(_VISIBLE_MS)


def show_toast(widget: QWidget, message: str) -> None:
    """Replace the current message in the window that contains the widget."""
    window = widget.window()
    for previous in window.findChildren(Toast):
        previous.hide()
        previous.deleteLater()
    toast = Toast(window, message)
    toast.show()
    toast.raise_()


def show_not_implemented(widget: QWidget) -> None:
    show_toast(widget, "Jeszcze niezaimplementowane.")
