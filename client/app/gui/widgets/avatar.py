"""Round avatar with the first letter of a username."""

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPaintEvent
from PySide6.QtWidgets import QWidget

from client.app.gui.theme.colors import Color, avatar_color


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
    def __init__(self, username: str, size: int = 40) -> None:
        super().__init__()
        self._username = username
        self.setFixedSize(size, size)
        self.setAccessibleName(username)

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        paint_avatar(painter, QRectF(self.rect()), self._username)
