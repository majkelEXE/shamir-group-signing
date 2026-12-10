"""Form for proposing a new signing group."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFormLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from client.app.gui.widgets import Button, ButtonVariant, show_not_implemented
from client.app.models import User
from client.app.core.session import Session


class NewGroupTab(QWidget):
    def __init__(self, session: Session) -> None:
        super().__init__()
        self._session = session

        self._name = QLineEdit()
        self._name.setPlaceholderText("np. Zarząd")
        self._name.textChanged.connect(self._update_form)
        self._invitees = QListWidget()
        self._invitees.itemChanged.connect(self._update_form)
        self._threshold = QSpinBox()
        # QSpinBox ignores the padding set in the style sheet.
        self._threshold.lineEdit().setTextMargins(12, 0, 0, 0)
        self._threshold.valueChanged.connect(self._update_form)
        self._summary = QLabel()
        self._summary.setWordWrap(True)

        self._submit = Button("Zaproponuj grupę", ButtonVariant.PRIMARY)
        self._submit.clicked.connect(lambda: show_not_implemented(self))

        hint = QLabel(
            "Jesteś członkiem grupy automatycznie. Klucz grupy powstanie, gdy wszyscy "
            "zaproszeni zaakceptują zaproszenie, a podczas jego tworzenia wszyscy "
            "członkowie muszą być online."
        )
        hint.setWordWrap(True)

        form = QFormLayout()
        form.addRow("Nazwa grupy", self._name)
        form.addRow("Zaproś użytkowników", self._invitees)
        form.addRow("Próg k", self._threshold)

        layout = QVBoxLayout(self)
        layout.addWidget(hint)
        layout.addLayout(form)
        layout.addWidget(self._summary)
        layout.addWidget(self._submit, alignment=Qt.AlignmentFlag.AlignLeft)
        layout.addStretch()
        self._update_form()

    def set_users(self, users: list[User]) -> None:
        self._invitees.clear()
        for user in users:
            if user.id == self._session.user_id:
                continue
            state = "online" if user.online else "offline"
            item = QListWidgetItem(f"{user.username} ({state})")
            item.setData(Qt.ItemDataRole.UserRole, user.id)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Unchecked)
            self._invitees.addItem(item)
        self._update_form()

    def selected_invitee_ids(self) -> list[int]:
        return [
            self._invitees.item(row).data(Qt.ItemDataRole.UserRole)
            for row in range(self._invitees.count())
            if self._invitees.item(row).checkState() == Qt.CheckState.Checked
        ]

    def _update_form(self) -> None:
        invited = len(self.selected_invitee_ids())
        members = invited + 1
        self._threshold.blockSignals(True)
        self._threshold.setRange(2, max(2, members))
        self._threshold.blockSignals(False)

        if invited:
            self._summary.setText(
                f"Liczba członków grupy: {members}. Do podpisu potrzeba "
                f"{self._threshold.value()} z {members} udziałów."
            )
        else:
            self._summary.setText("Zaproś co najmniej jedną osobę.")
        self._submit.setEnabled(bool(self._name.text().strip()) and invited > 0)
