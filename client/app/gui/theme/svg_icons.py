"""Bundled SVG icons drawn in a chosen color."""

import re
from pathlib import Path

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

from client.app.gui.theme import icon_path
from client.app.gui.theme.colors import Color

_STROKE = re.compile(r'stroke="[^"]+"')
_PIXEL_RATIOS = (1, 2, 3)


def load_icon(
    name: str, color: Color, checked_color: Color | None = None, size: int = 20, gap: int = 0
) -> QIcon:
    """Return the icon, optionally in another color on a checked button.

    ``gap`` adds empty space on the right, because Qt has no setting for the
    distance between the icon and the text of a button.
    """
    source = Path(icon_path(name)).read_text(encoding="utf-8")
    icon = QIcon()
    for state, state_color in (
        (QIcon.State.Off, color),
        (QIcon.State.On, checked_color or color),
    ):
        svg = QByteArray(_STROKE.sub(f'stroke="{state_color}"', source).encode())
        for ratio in _PIXEL_RATIOS:
            pixmap = QPixmap((size + gap) * ratio, size * ratio)
            pixmap.fill(Qt.GlobalColor.transparent)
            painter = QPainter(pixmap)
            QSvgRenderer(svg).render(painter, QRectF(0, 0, size * ratio, size * ratio))
            painter.end()
            pixmap.setDevicePixelRatio(ratio)
            icon.addPixmap(pixmap, QIcon.Mode.Normal, state)
    return icon
