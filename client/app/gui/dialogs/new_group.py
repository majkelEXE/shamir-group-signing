"""Dialog for proposing a new signing group."""

from collections.abc import Iterable

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget

from client.app.core.session import Session
from client.app.gui.dialogs.form_dialog import FormDialog
from client.app.gui.theme.colors import Color
from client.app.gui.theme.svg_icons import load_icon
from client.app.gui.widgets import Avatar, CardButton, make_label
from client.app.models import User

_MIN_THRESHOLD = 2


class _InviteeButton(CardButton):
    def __init__(self, user: User) -> None:
        super().__init__()
        self.user_id = user.id
        self.setProperty("variant", "invitee")
        self.setCheckable(True)
        self.setAutoDefault(False)
        self.setAccessibleName(user.username)
        avatar = Avatar(user.username, size=32, ring=Color.FIELD)
        avatar.set_online(user.online)
        self._check = QLabel()
        self._check.setObjectName("inviteeCheck")
        self._check.setFixedSize(26, 26)
        self._check.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 9, 14, 9)
        layout.setSpacing(14)
        for widget in (
            avatar,
            make_label(user.username, "field", wrap=False),
            make_label("online" if user.online else "offline", "muted", wrap=False),
            None,
            self._check,
        ):
            if widget is None:
                layout.addStretch()
                continue
            widget.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            layout.addWidget(widget)
        self.toggled.connect(self._show_check)

    def _show_check(self, checked: bool) -> None:
        if checked:
            self._check.setPixmap(load_icon("check", Color.SUCCESS).pixmap(QSize(20, 20)))
        else:
            self._check.clear()


class NewGroupDialog(FormDialog):
    def __init__(
        self, session: Session, users: Iterable[User], parent: QWidget | None = None
    ) -> None:
        super().__init__("Nowa grupa", "Wyślij zaproszenia", parent)
        self._threshold = _MIN_THRESHOLD

        self._name = QLineEdit()
        self._name.setPlaceholderText("np. Zarząd")
        self._name.setMaxLength(128)
        self._name.textChanged.connect(self._update_form)
        self.add_field("Nazwa", self._name)

        self._invitees = [_InviteeButton(user) for user in users if user.id != session.user_id]
        invitees = QWidget()
        invitees_layout = QVBoxLayout(invitees)
        invitees_layout.setContentsMargins(0, 0, 0, 0)
        invitees_layout.setSpacing(8)
        for button in self._invitees:
            button.toggled.connect(self._update_form)
            invitees_layout.addWidget(button)
        self.add_field("Kogo zapraszasz?", invitees)

        self._summary = make_label("", "muted")
        self._decrease = self._build_step_button("−", "Mniej osób", -1)
        self._increase = self._build_step_button("+", "Więcej osób", 1)
        self._threshold_label = QLabel()
        self._threshold_label.setProperty("role", "headline")
        self._threshold_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._threshold_label.setFixedWidth(52)
        text = QVBoxLayout()
        text.setSpacing(2)
        text.addWidget(make_label("Ile osób musi podpisać?", "field"))
        text.addWidget(self._summary)
        threshold = QHBoxLayout()
        threshold.setSpacing(4)
        threshold.addLayout(text, stretch=1)
        for widget in (self._decrease, self._threshold_label, self._increase):
            threshold.addWidget(widget)
        self.fields.addSpacing(12)
        self.fields.addLayout(threshold)
        self.fields.addSpacing(8)
        self.fields.addWidget(make_label(
            "Należysz do grupy automatycznie. Klucz powstanie, gdy wszyscy przyjmą "
            "zaproszenie i będą online.",
            "muted",
        ))
        self._update_form()

    def name(self) -> str:
        return self._name.text().strip()

    def threshold(self) -> int:
        return self._threshold

    def invitee_ids(self) -> list[int]:
        return [button.user_id for button in self._invitees if button.isChecked()]

    def _build_step_button(self, text: str, name: str, step: int) -> QPushButton:
        button = QPushButton(text)
        button.setProperty("variant", "step")
        button.setFixedSize(44, 44)
        button.setAutoDefault(False)
        button.setAccessibleName(name)
        button.clicked.connect(lambda: self._change_threshold(step))
        return button

    def _change_threshold(self, step: int) -> None:
        self._threshold += step
        self._update_form()

    def _update_form(self) -> None:
        members = len(self.invitee_ids()) + 1
        self._threshold = max(_MIN_THRESHOLD, min(self._threshold, members))
        self._threshold_label.setText(str(self._threshold))
        self._decrease.setEnabled(self._threshold > _MIN_THRESHOLD)
        self._increase.setEnabled(self._threshold < members)
        self._summary.setText(
            f"Podpis będzie wymagał {self._threshold} z {members} osób"
            if members > 1
            else "Najpierw zaproś co najmniej jedną osobę"
        )
        self.submit_button.setEnabled(bool(self.name()) and members > 1)
