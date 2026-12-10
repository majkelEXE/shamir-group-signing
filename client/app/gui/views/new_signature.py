"""Asking the selected group to sign a document."""

from hashlib import sha256

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLineEdit

from client.app.gui.widgets import (
    Button,
    ButtonVariant,
    Card,
    DropZone,
    Page,
    Status,
    StatusLabel,
    group_hex,
    make_label,
    show_not_implemented,
)
from client.app.models import GroupDetail, LocalShare
from client.app.storage.documents import read_document


class NewSignatureView(Page):
    def __init__(self) -> None:
        super().__init__()
        self._has_share = False
        self._has_document = False

        self._lead = make_label("", "lead")
        self._document = DropZone(
            "Dokument", "Przeciągnij plik tutaj albo kliknij, żeby go wybrać", height=180
        )
        self._document.path_changed.connect(self._show_digest)
        self._digest = make_label("", "mono")
        self._digest.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self._error = StatusLabel()

        self._share = StatusLabel()
        share = Card()
        share.body.setContentsMargins(20, 16, 20, 18)
        share.body.setSpacing(4)
        share.body.addWidget(make_label("Twój udział", "field"))
        share.body.addWidget(self._share)

        self._password = QLineEdit()
        self._password.setEchoMode(QLineEdit.EchoMode.Password)
        self._password.setPlaceholderText("Hasło ustawione przy zapisie udziału")
        self._password.textChanged.connect(self._update_form)
        self._password.returnPressed.connect(lambda: self._send.click())
        password_label = make_label("Hasło udziału", "field")
        password_label.setBuddy(self._password)
        self._send = Button("Wyślij prośbę", ButtonVariant.PRIMARY)
        self._send.clicked.connect(lambda: show_not_implemented(self))

        self.body.addWidget(make_label("Poproś grupę o podpis", "headline"))
        self.body.addWidget(self._lead)
        self.body.addSpacing(10)
        for widget in (self._document, self._digest, self._error, share):
            self.body.addWidget(widget)
        self.body.addSpacing(4)
        self.body.addWidget(password_label)
        self.body.addWidget(self._password)
        self.body.addSpacing(4)
        self.body.addWidget(self._send, alignment=Qt.AlignmentFlag.AlignLeft)

    def set_group(self, group: GroupDetail, share: LocalShare | None) -> None:
        """Start an empty form using the local share that belongs to the group's key."""
        self._has_share = share is not None
        self._has_document = False
        if share:
            self._share.show_message(
                f"{share.label}, dopasowany po identyfikatorze klucza", Status.NEUTRAL
            )
        else:
            self._share.show_message(
                "Na tym komputerze nie ma pliku udziału tej grupy.", Status.ERROR
            )
        self._lead.setText(
            "Twój udział od razu liczy się do progu. "
            f"Potrzebne zatwierdzenia: {group.threshold - 1}."
        )
        self._document.clear()
        self._digest.hide()
        self._error.hide()
        self._password.clear()
        self._update_form()

    def _show_digest(self, path: str) -> None:
        try:
            digest = sha256(read_document(path)).hexdigest()
        except OSError as error:
            self._has_document = False
            self._error.show_message(
                f"Nie można odczytać pliku: {error.strerror}", Status.ERROR
            )
        else:
            self._has_document = True
            self._digest.setText(f"SHA-256 {group_hex(digest)}")
            self._error.hide()
        self._digest.setVisible(self._has_document)
        self._update_form()

    def _update_form(self) -> None:
        self._send.setEnabled(
            self._has_share and self._has_document and bool(self._password.text())
        )
