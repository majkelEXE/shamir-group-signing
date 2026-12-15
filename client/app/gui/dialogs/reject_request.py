"""Optional reason for rejecting a signing request."""

from PySide6.QtWidgets import QPlainTextEdit, QWidget

from client.app.gui.dialogs.form_dialog import FormDialog
from client.app.gui.widgets import ButtonVariant, make_label
from client.app.models import SignRequestSummary

MAX_REASON_LENGTH = 500


class RejectRequestDialog(FormDialog):
    def __init__(self, request: SignRequestSummary, parent: QWidget | None = None) -> None:
        super().__init__("Odrzuć prośbę", "Odrzuć prośbę", parent, ButtonVariant.DANGER)
        self.fields.addWidget(make_label(f"{request.doc_name}, grupa {request.group_name}", "muted"))
        self._reason = QPlainTextEdit()
        self._reason.setTabChangesFocus(True)
        self._reason.setFixedHeight(110)
        self.add_field("Powód (opcjonalnie, zobaczy go cała grupa)", self._reason)
        self._reason.setFocus()

    def reason(self) -> str | None:
        return self._reason.toPlainText().strip() or None

    def validate(self) -> str:
        if len(self.reason() or "") > MAX_REASON_LENGTH:
            return f"Powód może mieć najwyżej {MAX_REASON_LENGTH} znaków."
        return ""
