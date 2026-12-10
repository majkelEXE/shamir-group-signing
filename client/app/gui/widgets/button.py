"""Push button whose look depends on its role."""

from enum import StrEnum

from PySide6.QtWidgets import QPushButton, QWidget


class ButtonVariant(StrEnum):
    """Looks defined in theme.qss; a plain QPushButton is a secondary button."""

    PRIMARY = "primary"
    DANGER = "danger"


class Button(QPushButton):
    def __init__(
        self, text: str, variant: ButtonVariant, parent: QWidget | None = None
    ) -> None:
        super().__init__(text, parent)
        self.setProperty("variant", variant.value)
