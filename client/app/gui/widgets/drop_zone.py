"""Area for choosing a file by dropping it or opening a file dialog."""

from pathlib import Path

from PySide6.QtCore import QMimeData, QSize, Qt, Signal
from PySide6.QtGui import QDragEnterEvent, QDragLeaveEvent, QDropEvent
from PySide6.QtWidgets import QFileDialog, QLabel, QVBoxLayout

from client.app.gui.theme.colors import Color
from client.app.gui.theme.svg_icons import load_icon
from client.app.gui.widgets.card import CardButton, ElidedLabel
from client.app.gui.widgets.styling import set_style_property

_ICON_SIZE = 28


def _dropped_file(data: QMimeData) -> str:
    """Return the path when exactly one local file is being dragged."""
    urls = data.urls()
    if len(urls) != 1 or not urls[0].isLocalFile():
        return ""
    path = urls[0].toLocalFile()
    return path if Path(path).is_file() else ""


class DropZone(CardButton):
    path_changed = Signal(str)

    def __init__(self, title: str, prompt: str, file_filter: str = "", height: int = 140) -> None:
        super().__init__()
        self._title = title
        self._prompt = prompt
        self._filter = file_filter
        self._path = ""
        self.setProperty("variant", "drop")
        self.setAcceptDrops(True)
        self.setMinimumHeight(height)

        self._icon = QLabel()
        self._icon.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        name = ElidedLabel(title, "field")
        self._caption = ElidedLabel(role="muted")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(6)
        layout.addStretch()
        layout.addWidget(self._icon, alignment=Qt.AlignmentFlag.AlignHCenter)
        layout.addSpacing(4)
        for label in (name, self._caption):
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            layout.addWidget(label)
        layout.addStretch()

        self.clicked.connect(self._choose)
        self._show_path()

    def path(self) -> str:
        return self._path

    def set_path(self, path: str) -> None:
        self._path = path
        self._show_path()
        self.path_changed.emit(path)

    def clear(self) -> None:
        self._path = ""
        self._show_path()

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if _dropped_file(event.mimeData()):
            set_style_property(self, "dragging", True)
            event.acceptProposedAction()

    def dragLeaveEvent(self, event: QDragLeaveEvent) -> None:
        set_style_property(self, "dragging", False)

    def dropEvent(self, event: QDropEvent) -> None:
        set_style_property(self, "dragging", False)
        if path := _dropped_file(event.mimeData()):
            event.acceptProposedAction()
            self.set_path(path)

    def _choose(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, self._title, "", self._filter)
        if path:
            self.set_path(path)

    def _show_path(self) -> None:
        name, color = ("file", Color.TEXT) if self._path else ("upload", Color.TEXT_MUTED)
        icon = load_icon(name, color, size=_ICON_SIZE)
        self._icon.setPixmap(icon.pixmap(QSize(_ICON_SIZE, _ICON_SIZE)))
        self._caption.set_full_text(Path(self._path).name if self._path else self._prompt)
        self.setToolTip(self._path)
        self.setAccessibleName(f"{self._title}: {self._caption.full_text()}")
        set_style_property(self, "filled", bool(self._path))
