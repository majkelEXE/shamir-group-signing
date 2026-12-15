"""Document shown as a sheet of paper, and its miniature for lists."""

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPaintEvent
from PySide6.QtWidgets import QFrame, QPlainTextEdit, QWidget

from client.app.gui.theme.colors import Color

_MIN_HEIGHT = 380
_MAX_HEIGHT = 620
_PADDING = 48


def document_text(content: bytes) -> str:
    try:
        return content.decode("utf-8")
    except UnicodeDecodeError:
        return (
            "Podgląd jest dostępny tylko dla plików tekstowych. "
            f"Rozmiar dokumentu: {len(content)} B."
        )


class DocumentPreview(QPlainTextEdit):
    """Grows with the document up to a limit and scrolls the rest."""

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("documentPreview")
        self.setReadOnly(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setMaximumWidth(620)
        self.document().setDocumentMargin(_PADDING)

    def show_document(self, content: bytes) -> None:
        self.setPlainText(document_text(content))
        text_height = self.document().blockCount() * self.fontMetrics().lineSpacing()
        self.setFixedHeight(max(_MIN_HEIGHT, min(text_height + 2 * _PADDING, _MAX_HEIGHT)))


class DocumentThumbnail(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.setFixedSize(84, 104)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(Color.TEXT))
        painter.drawRoundedRect(QRectF(self.rect()), 8, 8)
        painter.setBrush(QColor(Color.BUTTON))
        painter.drawRoundedRect(QRectF(10, 13, 44, 7), 3, 3)
        painter.setOpacity(0.45)
        for row, width in enumerate((64, 52, 64, 64, 52, 30)):
            painter.drawRoundedRect(QRectF(10, 31 + row * 11, width, 4), 2, 2)
