"""Drawing of Shamir Secret Sharing shown next to the login form."""

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPaintEvent, QPen
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QSizePolicy, QWidget

from client.app.gui.theme import icon_path
from client.app.gui.theme.colors import Color
from client.app.gui.widgets.avatar import paint_avatar

_CANVAS = QSize(600, 400)
_CURVE_END = 4.65
_SHARES = ((1.0, "maciej"), (2.6, "piotr"), (4.3, "michal"))
_MARKER_RADIUS = 20
_GAP = 6


def _curve_point(x: float) -> QPointF:
    """Point of a degree 2 polynomial, so three shares determine it."""
    value = 0.62 * (x - 2.2) ** 2 + 0.9
    return QPointF(70 + x * 98, 360 - value * 76)


class ShareCurve(QWidget):
    """A polynomial through three shares that meets the axis at the group key."""

    def __init__(self) -> None:
        super().__init__()
        self._key_icon = QSvgRenderer(icon_path("key"), self)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMinimumSize(_CANVAS / 2)

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        scale = min(self.width() / _CANVAS.width(), self.height() / _CANVAS.height())
        painter.translate(
            (self.width() - _CANVAS.width() * scale) / 2,
            (self.height() - _CANVAS.height() * scale) / 2,
        )
        painter.scale(scale, scale)

        self._paint_curve(painter)
        for x, username in _SHARES:
            self._paint_share(painter, _curve_point(x), username, label_on_left=x > 4)
        self._paint_key(painter, _curve_point(0))

    def _paint_curve(self, painter: QPainter) -> None:
        pen = QPen(QColor(Color.BUTTON), 3)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        origin = QPointF(_curve_point(0).x(), 360)
        painter.drawLine(QPointF(origin.x(), 18), origin)
        painter.drawLine(origin, QPointF(585, 360))

        steps = 90
        path = QPainterPath(_curve_point(0))
        for step in range(1, steps + 1):
            path.lineTo(_curve_point(_CURVE_END * step / steps))
        pen.setColor(QColor(Color.TEXT))
        pen.setWidth(6)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(path)

    def _paint_share(
        self, painter: QPainter, center: QPointF, username: str, label_on_left: bool
    ) -> None:
        self._paint_gap(painter, center)
        paint_avatar(painter, self._square(center, _MARKER_RADIUS), username)

        self._set_font(painter, 16, QFont.Weight.Normal)
        painter.setPen(QColor(Color.TEXT_MUTED))
        if label_on_left:
            area = QRectF(center.x() - 136, center.y() - 12, 100, 24)
            painter.drawText(area, Qt.AlignmentFlag.AlignRight, "udział")
        else:
            area = QRectF(center.x() - 50, center.y() + 32, 100, 24)
            painter.drawText(area, Qt.AlignmentFlag.AlignHCenter, "udział")

    def _paint_key(self, painter: QPainter, center: QPointF) -> None:
        self._paint_gap(painter, center)
        painter.setBrush(QColor(Color.WARNING))
        painter.drawRoundedRect(self._square(center, _MARKER_RADIUS), 11, 11)
        self._key_icon.render(painter, self._square(center, 11))

        self._set_font(painter, 18, QFont.Weight.ExtraBold)
        painter.setPen(QColor(Color.WARNING))
        area = QRectF(center.x() + 36, center.y() - 14, 200, 28)
        painter.drawText(area, Qt.AlignmentFlag.AlignVCenter, "klucz grupy")

    @staticmethod
    def _square(center: QPointF, radius: float) -> QRectF:
        return QRectF(center.x() - radius, center.y() - radius, 2 * radius, 2 * radius)

    def _paint_gap(self, painter: QPainter, center: QPointF) -> None:
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(Color.PANEL))
        painter.drawEllipse(self._square(center, _MARKER_RADIUS + _GAP))

    @staticmethod
    def _set_font(painter: QPainter, pixel_size: int, weight: QFont.Weight) -> None:
        font = QFont(painter.font())
        font.setPixelSize(pixel_size)
        font.setWeight(weight)
        painter.setFont(font)
