"""Column of round buttons: the inbox, every group and a new group."""

from dataclasses import dataclass
from enum import StrEnum

from PySide6.QtCore import QEvent, QObject, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPaintEvent
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from client.app.gui.theme.colors import Color
from client.app.gui.theme.svg_icons import load_icon

RAIL_WIDTH = 76
_BUTTON_SIZE = 50
_SLOT_HEIGHT = 58


class BadgeKind(StrEnum):
    """Looks defined in theme.qss."""

    COUNT = "count"
    ACTION = "action"


@dataclass(frozen=True)
class RailGroup:
    id: int
    name: str
    badge: str = ""
    badge_kind: BadgeKind = BadgeKind.COUNT
    invited: bool = False


def initials(name: str) -> str:
    words = name.split()
    if len(words) > 1:
        return (words[0][0] + words[1][0]).upper()
    return name.strip()[:2].capitalize()


class _Slot(QWidget):
    """Round button with a badge and a marker on the left edge of the window."""

    def __init__(self, name: str, text: str = "") -> None:
        super().__init__()
        self.setFixedSize(RAIL_WIDTH, _SLOT_HEIGHT)
        self.button = QPushButton(text, self)
        self.button.setProperty("variant", "rail")
        self.button.setFixedSize(_BUTTON_SIZE, _BUTTON_SIZE)
        self.button.move((RAIL_WIDTH - _BUTTON_SIZE) // 2, (_SLOT_HEIGHT - _BUTTON_SIZE) // 2)
        self.button.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.button.setToolTip(name)
        self.button.setAccessibleName(name)
        self.button.toggled.connect(self.update)
        self.button.installEventFilter(self)
        self._badge = QLabel(self)
        self._badge.setObjectName("railBadge")
        self._badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._badge.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._badge.hide()

    def set_badge(self, text: str, kind: BadgeKind) -> None:
        self._badge.setText(text)
        self._badge.setProperty("kind", kind.value)
        self._badge.ensurePolished()
        self._badge.adjustSize()
        self._badge.move(RAIL_WIDTH - self._badge.width() - 5, _SLOT_HEIGHT - self._badge.height())
        self._badge.setVisible(bool(text))
        self.update()

    def badge_text(self) -> str:
        return self._badge.text()

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if event.type() in (QEvent.Type.Enter, QEvent.Type.Leave):
            self.update()
        return super().eventFilter(watched, event)

    def paintEvent(self, event: QPaintEvent) -> None:
        if self.button.isChecked():
            height = 38
        elif self.button.isCheckable() and self.button.underMouse():
            height = 20
        elif self._badge.text():
            height = 8
        else:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(Color.TEXT))
        painter.drawRoundedRect(QRectF(-4, (self.height() - height) / 2, 8, height), 4, 4)


class GroupRail(QFrame):
    home_requested = Signal()
    group_requested = Signal(int)
    new_group_requested = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("rail")
        self.setFixedWidth(RAIL_WIDTH)
        self._selection = QButtonGroup(self)
        self._group_slots: dict[int, _Slot] = {}

        self._home = _Slot("Skrzynka")
        self._home.button.setIcon(load_icon("inbox", Color.TEXT, Color.PANEL, size=22))
        self._home.button.setIconSize(QSize(22, 22))
        self._home.button.setCheckable(True)
        self._home.button.clicked.connect(self.home_requested.emit)
        self._selection.addButton(self._home.button)

        separator = QFrame()
        separator.setObjectName("railSeparator")
        separator.setFixedSize(34, 2)

        new_group = _Slot("Nowa grupa")
        new_group.button.setIcon(load_icon("plus", Color.SUCCESS, size=22))
        new_group.button.setIconSize(QSize(22, 22))
        new_group.button.clicked.connect(self.new_group_requested.emit)

        self._groups_layout = QVBoxLayout()
        self._groups_layout.setSpacing(2)
        content = QWidget()
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(0, 8, 0, 8)
        content_layout.setSpacing(2)
        content_layout.addWidget(self._home)
        content_layout.addSpacing(4)
        content_layout.addWidget(separator, alignment=Qt.AlignmentFlag.AlignHCenter)
        content_layout.addSpacing(4)
        content_layout.addLayout(self._groups_layout)
        content_layout.addWidget(new_group)
        content_layout.addStretch()

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(content)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(scroll)

    def set_home_count(self, count: int) -> None:
        self._home.set_badge(str(count) if count else "", BadgeKind.COUNT)

    def set_groups(self, groups: list[RailGroup]) -> None:
        for slot in self._group_slots.values():
            self._selection.removeButton(slot.button)
            self._groups_layout.removeWidget(slot)
            slot.hide()
            slot.deleteLater()
        self._group_slots = {}

        for group in groups:
            slot = _Slot(group.name, initials(group.name))
            slot.button.setCheckable(True)
            slot.button.setProperty("invited", group.invited)
            slot.set_badge(group.badge, group.badge_kind)
            slot.button.clicked.connect(
                lambda _checked=False, group_id=group.id: self.group_requested.emit(group_id)
            )
            self._selection.addButton(slot.button)
            self._groups_layout.addWidget(slot)
            self._group_slots[group.id] = slot

    def select_home(self) -> None:
        self._home.button.setChecked(True)

    def select_group(self, group_id: int) -> None:
        self._group_slots[group_id].button.setChecked(True)
