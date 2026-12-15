"""Row of tiles that shows which shares have been collected or saved."""

import math
from collections.abc import Sequence
from dataclasses import dataclass

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

from client.app.gui.theme.colors import Color, avatar_color

SMALL_TILE = 34
_FEW_TILES = 6


@dataclass(frozen=True)
class ShareTile:
    """``username`` is empty when only the number of shares is known."""

    done: bool
    username: str = ""


class ShareMeter(QWidget):
    """Tiles get smaller above ``_FEW_TILES`` and continue in the next rows when needed."""

    def __init__(self, tile_size: int = SMALL_TILE) -> None:
        super().__init__()
        self._preferred_size = tile_size
        self._tiles: tuple[ShareTile, ...] = ()
        policy = QSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def set_tiles(self, tiles: Sequence[ShareTile]) -> None:
        self._tiles = tuple(tiles)
        done = sum(tile.done for tile in self._tiles)
        self.setAccessibleName(f"Udziały: {done} z {len(self._tiles)}")
        self.updateGeometry()
        self.update()

    def tiles(self) -> tuple[ShareTile, ...]:
        return self._tiles

    def sizeHint(self) -> QSize:
        size, gap = self._tile_metrics()
        return QSize(max(len(self._tiles) * (size + gap) - gap, 0), size)

    def minimumSizeHint(self) -> QSize:
        size, _gap = self._tile_metrics()
        return QSize(size, size)

    def heightForWidth(self, width: int) -> int:
        size, gap = self._tile_metrics()
        rows = math.ceil(len(self._tiles) / self._columns(width))
        return max(rows * (size + gap) - gap, size)

    def _tile_metrics(self) -> tuple[int, int]:
        """Return the tile size and the gap between tiles."""
        few = len(self._tiles) <= _FEW_TILES
        size = self._preferred_size if few else min(self._preferred_size, SMALL_TILE)
        return size, round(size * 0.17)

    def _columns(self, width: int) -> int:
        size, gap = self._tile_metrics()
        return max((width + gap) // (size + gap), 1)

    def paintEvent(self, event: QPaintEvent) -> None:
        size, gap = self._tile_metrics()
        columns = self._columns(self.width())
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        font = QFont(painter.font())
        font.setPixelSize(round(size * 0.42))
        font.setWeight(QFont.Weight.ExtraBold)
        painter.setFont(font)
        for index, tile in enumerate(self._tiles):
            row, column = divmod(index, columns)
            area = QRectF(column * (size + gap), row * (size + gap), size, size)
            self._paint_tile(painter, area, tile)

    @staticmethod
    def _paint_tile(painter: QPainter, area: QRectF, tile: ShareTile) -> None:
        radius = area.width() * 0.28
        letter = tile.username[:1].upper()
        if tile.done:
            color = avatar_color(tile.username) if tile.username else Color.SUCCESS
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(color))
            painter.drawRoundedRect(area, radius, radius)
            painter.setPen(QColor(Color.RAIL))
        else:
            painter.setPen(QPen(QColor(Color.TEXT_MUTED), 2, Qt.PenStyle.DashLine))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(area.adjusted(1, 1, -1, -1), radius, radius)

        if tile.done and not letter:
            pen = QPen(QColor(Color.RAIL), area.width() * 0.09)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            painter.drawPolyline([
                area.topLeft() + QPointF(area.width() * x, area.height() * y)
                for x, y in ((0.3, 0.52), (0.45, 0.67), (0.72, 0.35))
            ])
        else:
            painter.drawText(area, Qt.AlignmentFlag.AlignCenter, letter or "?")
