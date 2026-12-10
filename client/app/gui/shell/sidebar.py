"""Navigation inside the inbox or the selected group."""

from collections.abc import Hashable
from dataclasses import dataclass

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QResizeEvent
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from client.app.gui.shell.user_panel import UserPanel
from client.app.gui.theme.colors import Color
from client.app.gui.theme.svg_icons import load_icon

HEADER_HEIGHT = 60
_ICON_SIZE = 20
_ICON_GAP = 10
_HORIZONTAL_PADDING = 12


@dataclass(frozen=True)
class NavItem:
    key: Hashable
    text: str
    icon: str
    icon_color: Color = Color.TEXT_MUTED
    count: int = 0


@dataclass(frozen=True)
class NavSection:
    items: tuple[NavItem, ...]
    title: str = ""


class _NavButton(QPushButton):
    """Entry that shortens its text to the available width."""

    def __init__(self, item: NavItem) -> None:
        super().__init__()
        self._full_text = item.text
        keeps_color = item.icon_color is not Color.TEXT_MUTED
        checked_color = item.icon_color if keeps_color else Color.TEXT
        self.setProperty("variant", "nav")
        self.setCheckable(True)
        self.setIcon(
            load_icon(item.icon, item.icon_color, checked_color, _ICON_SIZE, gap=_ICON_GAP)
        )
        self.setIconSize(QSize(_ICON_SIZE + _ICON_GAP, _ICON_SIZE))
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.setToolTip(item.text)
        self.setAccessibleName(item.text)

        self._badge_width = 0
        if item.count:
            badge = QLabel(str(item.count))
            badge.setObjectName("navBadge")
            badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
            badge.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            layout = QHBoxLayout(self)
            layout.setContentsMargins(0, 0, _HORIZONTAL_PADDING, 0)
            layout.addWidget(badge, alignment=Qt.AlignmentFlag.AlignRight)
            self._badge_width = badge.sizeHint().width() + 8

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        reserved = 2 * _HORIZONTAL_PADDING + _ICON_SIZE + _ICON_GAP + self._badge_width + 8
        self.setText(self.fontMetrics().elidedText(
            self._full_text, Qt.TextElideMode.ElideMiddle, self.width() - reserved
        ))


class Sidebar(QFrame):
    """Emits ``item_requested`` with the key of the clicked NavItem."""

    item_requested = Signal(object)
    logout_requested = Signal()

    def __init__(self, username: str) -> None:
        super().__init__()
        self.setObjectName("sidebar")
        self.setFixedWidth(264)
        self._sections: tuple[NavSection, ...] = ()
        self._buttons: dict[Hashable, _NavButton] = {}

        self._title = QLabel()
        self._title.setObjectName("sidebarTitle")
        self._title.setTextFormat(Qt.TextFormat.PlainText)
        self._title.setFixedHeight(HEADER_HEIGHT)

        content = QWidget()
        self._items_layout = QVBoxLayout(content)
        self._items_layout.setContentsMargins(10, 12, 10, 12)
        self._items_layout.setSpacing(3)
        self._items_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(content)

        self.user_panel = UserPanel(username)
        self.user_panel.logout_requested.connect(self.logout_requested.emit)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._title)
        layout.addWidget(scroll, stretch=1)
        layout.addWidget(self.user_panel)

    def show_sections(
        self, title: str, sections: tuple[NavSection, ...], selected: Hashable
    ) -> None:
        """Show the entries, rebuilding them only when they differ from the current ones."""
        self._title.setText(title)
        if sections != self._sections:
            self._rebuild(sections)
        for key, button in self._buttons.items():
            button.setChecked(key == selected)

    def _rebuild(self, sections: tuple[NavSection, ...]) -> None:
        while (child := self._items_layout.takeAt(0)) is not None:
            # deleteLater removes the widget only after control returns to the event loop.
            child.widget().hide()
            child.widget().deleteLater()
        self._sections = sections
        self._buttons = {}
        for section in sections:
            if section.title:
                label = QLabel(section.title)
                label.setProperty("role", "section")
                self._items_layout.addWidget(label)
            for item in section.items:
                button = _NavButton(item)
                button.clicked.connect(
                    lambda _checked=False, key=item.key: self.item_requested.emit(key)
                )
                self._items_layout.addWidget(button)
                self._buttons[item.key] = button
