"""Label and password of the encrypted file with the user's new share."""

from PySide6.QtWidgets import QLineEdit, QWidget

from client.app.gui.dialogs.form_dialog import FormDialog
from client.app.gui.widgets import make_label
from client.app.models import GroupSummary
from common.crypto.share_encryption import (
    MAX_LABEL_LENGTH,
    MIN_PASSWORD_LENGTH,
    validate_password,
)


class SaveShareDialog(FormDialog):
    def __init__(self, group: GroupSummary, parent: QWidget | None = None) -> None:
        super().__init__("Zapisz swój udział", "Zapisz udział", parent)
        self.fields.addWidget(make_label(
            f"Ustaw nowe hasło tylko dla grupy {group.name}. Utraconego hasła nie da się odzyskać.",
            "muted",
        ))
        self._label = QLineEdit(group.name[:MAX_LABEL_LENGTH])
        self._label.setMaxLength(MAX_LABEL_LENGTH)
        self.add_field("Nazwa udziału", self._label)
        self._password = self.add_password_field(
            f"Hasło (co najmniej {MIN_PASSWORD_LENGTH} znaków)"
        )
        self._repeated = self.add_password_field("Powtórz hasło")
        self._password.setFocus()

    def label(self) -> str:
        return self._label.text().strip()

    def password(self) -> str:
        return self._password.text()

    def validate(self) -> str:
        if not self.label():
            return "Podaj nazwę udziału."
        try:
            validate_password(self.password())
        except ValueError:
            return f"Hasło musi mieć co najmniej {MIN_PASSWORD_LENGTH} znaków."
        if self.password() != self._repeated.text():
            return "Hasła się różnią."
        return ""
