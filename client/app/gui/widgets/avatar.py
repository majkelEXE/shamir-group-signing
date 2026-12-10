"""Round avatar with the first letter of a username and an optional online state."""

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPaintEvent
from PySide6.QtWidgets import QWidget

from client.app.gui.theme.colors import Color, avatar_color

_DOT_RADIUS = 5.5
_RING = 3
_DOT_OVERHANG = 2
_OFFLINE_OPACITY = 0.65


def paint_avatar(painter: QPainter, area: QRectF, username: str) -> None:
    """Draw the avatar inside the given square."""
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(avatar_color(username)))
    painter.drawEllipse(area)

    font = QFont(painter.font())
    font.setPixelSize(round(area.height() * 0.42))
    font.setWeight(QFont.Weight.ExtraBold)
    painter.setFont(font)
    painter.setPen(QColor(Color.RAIL))
    painter.drawText(area, Qt.AlignmentFlag.AlignCenter, username[:1].upper())


class Avatar(QWidget):
    """``ring`` is the background color that separates the state dot from the avatar."""

    def __init__(self, username: str, size: int = 40, ring: Color = Color.PANEL) -> None:
        super().__init__()
        self._username = username
        self._size = size
        self._ring = ring
        self._online: bool | None = None
        self.setFixedSize(size + _DOT_OVERHANG, size + _DOT_OVERHANG)
        self.setAccessibleName(username)

    def set_online(self, online: bool) -> None:
        self._online = online
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setOpacity(_OFFLINE_OPACITY if self._online is False else 1)
        paint_avatar(painter, QRectF(0, 0, self._size, self._size), self._username)
        if self._online is None:
            return

        painter.setOpacity(1)
        corner = QPointF(self.width() - _DOT_RADIUS - _RING, self.height() - _DOT_RADIUS - _RING)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(self._ring))
        painter.drawEllipse(corner, _DOT_RADIUS + _RING, _DOT_RADIUS + _RING)
        painter.setBrush(QColor(Color.SUCCESS if self._online else Color.TEXT_MUTED))
        painter.drawEllipse(corner, _DOT_RADIUS, _DOT_RADIUS)
