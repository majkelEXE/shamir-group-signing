"""Field for choosing a file from disk."""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QFileDialog, QHBoxLayout, QLineEdit, QPushButton, QWidget


class FileField(QWidget):
    """Read-only path with a button that opens a file dialog."""

    path_changed = Signal(str)

    def __init__(self, caption: str, file_filter: str = "") -> None:
        super().__init__()
        self._caption = caption
        self._filter = file_filter
        self._path = QLineEdit()
        self._path.setReadOnly(True)
        self._path.setPlaceholderText("Nie wybrano pliku")
        button = QPushButton("Wybierz…")
        button.clicked.connect(self._choose)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._path, stretch=1)
        layout.addWidget(button)

    def path(self) -> str:
        return self._path.text()

    def clear(self) -> None:
        self._path.clear()

    def _choose(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, self._caption, "", self._filter)
        if path:
            self._path.setText(path)
            self.path_changed.emit(path)
