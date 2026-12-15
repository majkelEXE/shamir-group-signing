"""Scrolling page with a column of limited width."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QScrollArea, QVBoxLayout, QWidget

from client.app.gui.widgets.styling import make_label

_COLUMN_WIDTH = 940


class Page(QScrollArea):
    """Subclasses add their widgets to ``body``."""

    def __init__(self) -> None:
        super().__init__()
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        column = QWidget()
        column.setMaximumWidth(_COLUMN_WIDTH)
        self.body = QVBoxLayout(column)
        self.body.setContentsMargins(0, 0, 0, 0)
        self.body.setSpacing(14)
        content = QWidget()
        layout = QHBoxLayout(content)
        layout.setContentsMargins(36, 30, 36, 36)
        layout.addWidget(column, stretch=1, alignment=Qt.AlignmentFlag.AlignTop)
        layout.addStretch()
        self.setWidget(content)

    def add_intro(self, headline: str, lead: str) -> None:
        self.body.addWidget(make_label(headline, "headline"))
        self.body.addWidget(make_label(lead, "lead"))
        self.body.addSpacing(10)
