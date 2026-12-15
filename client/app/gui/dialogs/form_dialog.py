"""Base of the dialogs: a headline, fields, an error message and two buttons."""

from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from client.app.gui.widgets import Button, ButtonVariant, Status, StatusLabel, make_label


class FormDialog(QDialog):
    """Closes as accepted only when ``validate`` returns no error."""

    def __init__(
        self,
        title: str,
        submit_text: str,
        parent: QWidget | None = None,
        variant: ButtonVariant = ButtonVariant.PRIMARY,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(520)
        self.fields = QVBoxLayout()
        self.fields.setSpacing(8)
        self._error = StatusLabel()
        self._error.hide()

        close = QPushButton("Wróć")
        close.setAutoDefault(False)
        close.clicked.connect(self.reject)
        self.submit_button = Button(submit_text, variant)
        self.submit_button.setDefault(True)
        self.submit_button.clicked.connect(self._submit)
        buttons = QHBoxLayout()
        buttons.addStretch()
        buttons.addWidget(close)
        buttons.addWidget(self.submit_button)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(30, 28, 30, 28)
        layout.setSpacing(18)
        layout.addWidget(make_label(title, "headline"))
        layout.addLayout(self.fields)
        layout.addWidget(self._error)
        layout.addLayout(buttons)

    def validate(self) -> str:
        """Return the error to show, or an empty string."""
        return ""

    def add_field(self, text: str, field: QWidget) -> None:
        if self.fields.count():
            self.fields.addSpacing(8)
        label = make_label(text, "field")
        label.setBuddy(field)
        self.fields.addWidget(label)
        self.fields.addWidget(field)

    def add_password_field(self, text: str) -> QLineEdit:
        field = QLineEdit()
        field.setEchoMode(QLineEdit.EchoMode.Password)
        field.textChanged.connect(self._error.hide)
        self.add_field(text, field)
        return field

    def _submit(self) -> None:
        if error := self.validate():
            self._error.show_message(error, Status.ERROR)
            self.adjustSize()
        else:
            self.accept()
