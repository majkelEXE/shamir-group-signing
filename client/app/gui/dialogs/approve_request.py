"""Password of the share used to approve a signing request."""

from PySide6.QtWidgets import QWidget

from client.app.gui.dialogs.form_dialog import FormDialog
from client.app.gui.widgets import make_label
from client.app.models import LocalShare, SignRequestSummary


class ApproveRequestDialog(FormDialog):
    def __init__(
        self, request: SignRequestSummary, share: LocalShare, parent: QWidget | None = None
    ) -> None:
        super().__init__("Zatwierdź swoim udziałem", "Zatwierdź", parent)
        self.fields.addWidget(make_label(
            f"{request.doc_name}, grupa {request.group_name}. Udział trafi do serwera "
            "i zniknie z jego pamięci po złożeniu podpisu.",
            "muted",
        ))
        self._password = self.add_password_field(f"Hasło udziału „{share.label}”")
        self._password.setFocus()

    def password(self) -> str:
        return self._password.text()

    def validate(self) -> str:
        return "" if self.password() else "Podaj hasło udziału."
