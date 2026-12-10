"""Application theme: colors, fonts, icons and the Qt style sheet."""

from pathlib import Path
from string import Template

from PySide6.QtGui import QColor, QFont, QFontDatabase, QPalette
from PySide6.QtWidgets import QApplication

from client.app.gui.theme.colors import Color

FONT_FAMILY = "Figtree"
FONT_SIZE_PX = 15

_THEME_DIR = Path(__file__).resolve().parent


def icon_path(name: str) -> str:
    """Return the path of a bundled SVG icon."""
    return (_THEME_DIR / "icons" / f"{name}.svg").as_posix()


def build_style_sheet() -> str:
    """Return theme.qss with the colors and the icon directory filled in."""
    template = Template((_THEME_DIR / "theme.qss").read_text(encoding="utf-8"))
    values = {color.name.lower(): color.value for color in Color}
    return template.substitute(values, icons=(_THEME_DIR / "icons").as_posix())


def _build_palette() -> QPalette:
    """Colors of the elements drawn by Qt itself, which the style sheet does not reach."""
    roles = {
        QPalette.ColorRole.Window: Color.BACKGROUND,
        QPalette.ColorRole.WindowText: Color.TEXT,
        QPalette.ColorRole.Base: Color.FIELD,
        QPalette.ColorRole.AlternateBase: Color.CARD,
        QPalette.ColorRole.Text: Color.TEXT,
        QPalette.ColorRole.PlaceholderText: Color.TEXT_MUTED,
        QPalette.ColorRole.Button: Color.BUTTON,
        QPalette.ColorRole.ButtonText: Color.TEXT_STRONG,
        QPalette.ColorRole.ToolTipBase: Color.RAIL,
        QPalette.ColorRole.ToolTipText: Color.TEXT,
        QPalette.ColorRole.Highlight: Color.BUTTON,
        QPalette.ColorRole.HighlightedText: Color.TEXT_STRONG,
        QPalette.ColorRole.Link: Color.TEXT,
    }
    palette = QPalette()
    for role, color in roles.items():
        palette.setColor(role, QColor(color))
    return palette


def apply_theme(app: QApplication) -> None:
    """Load the bundled font and style every window of the application."""
    for path in sorted((_THEME_DIR / "fonts").glob("*.ttf")):
        QFontDatabase.addApplicationFont(str(path))
    font = QFont(FONT_FAMILY)
    font.setPixelSize(FONT_SIZE_PX)

    app.setStyle("Fusion")
    app.setFont(font)
    app.setPalette(_build_palette())
    app.setStyleSheet(build_style_sheet())
