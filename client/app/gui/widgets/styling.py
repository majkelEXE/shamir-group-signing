"""Helpers for widgets styled through dynamic properties and for rebuilt layouts."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QLayout, QWidget


def set_style_property(widget: QWidget, name: str, value: str | bool) -> None:
    """Set a property used in theme.qss; Qt does not apply its selectors again by itself."""
    widget.setProperty(name, value)
    widget.style().unpolish(widget)
    widget.style().polish(widget)


def make_label(text: str, role: str = "", wrap: bool = True) -> QLabel:
    """Plain-text label with a text role defined in theme.qss."""
    label = QLabel(text)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(wrap)
    if role:
        label.setProperty("role", role)
    return label


def clear_layout(layout: QLayout) -> None:
    """Remove every item; widgets are hidden first, because deletion waits for the event loop."""
    while (item := layout.takeAt(0)) is not None:
        if item.widget() is not None:
            item.widget().hide()
            item.widget().deleteLater()
        elif item.layout() is not None:
            clear_layout(item.layout())
