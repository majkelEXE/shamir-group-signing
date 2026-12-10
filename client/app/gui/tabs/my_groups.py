"""Groups of the logged-in user: invitations, key creation and public key export."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from client.app.gui.widgets import (
    GROUP_STATUS_LABELS,
    INVITATION_STATUS_LABELS,
    SHARE_STATUS_LABELS,
    Button,
    ButtonVariant,
    Table,
    show_not_implemented,
)
from client.app.models import GroupDetail, GroupStatus, InvitationStatus, ShareStatus
from client.app.core.session import Session


class MyGroupsTab(QWidget):
    def __init__(self, session: Session) -> None:
        super().__init__()
        self._session = session
        self._groups: list[GroupDetail] = []

        self._table = Table(["Nazwa", "Założyciel", "Próg", "Status", "Moje zaproszenie"])
        self._table.itemSelectionChanged.connect(self._show_selected)

        self._key_id = QLabel()
        self._key_id.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self._progress = QLabel()
        self._members = Table(["Członek", "Zaproszenie", "Udział"])

        self._accept = Button("Akceptuj", ButtonVariant.PRIMARY)
        self._decline = Button("Odrzuć", ButtonVariant.DANGER)
        self._generate = Button("Generuj klucz", ButtonVariant.PRIMARY)
        self._save_share = Button("Zapisz udział…", ButtonVariant.PRIMARY)
        self._export = QPushButton("Eksportuj klucz publiczny…")
        self._buttons = (
            self._accept, self._decline, self._generate, self._save_share, self._export
        )
        buttons = QHBoxLayout()
        for button in self._buttons:
            button.clicked.connect(lambda: show_not_implemented(self))
            buttons.addWidget(button)
        buttons.addStretch()

        info = QFormLayout()
        info.addRow("Identyfikator klucza", self._key_id)
        info.addRow("Zapisane udziały", self._progress)

        self._details = QGroupBox("Szczegóły grupy")
        details_layout = QVBoxLayout(self._details)
        details_layout.addLayout(info)
        details_layout.addWidget(self._members)
        details_layout.addLayout(buttons)

        layout = QVBoxLayout(self)
        layout.addWidget(self._table, stretch=1)
        layout.addWidget(self._details, stretch=1)
        self._show_selected()

    def set_groups(self, groups: list[GroupDetail]) -> None:
        self._groups = list(groups)
        self._table.set_rows([
            [
                group.name,
                self._username_label(group.created_by, group.created_by_username),
                f"{group.threshold} z {group.member_count}",
                GROUP_STATUS_LABELS[group.status],
                INVITATION_STATUS_LABELS[group.my_invitation_status],
            ]
            for group in self._groups
        ])
        self._show_selected()

    def _username_label(self, user_id: int, username: str) -> str:
        return f"{username} (Ty)" if user_id == self._session.user_id else username

    def _show_selected(self) -> None:
        row = self._table.selected_row()
        group = self._groups[row] if row is not None else None
        self._details.setEnabled(group is not None)
        if group is None:
            self._details.setTitle("Szczegóły grupy")
            self._key_id.clear()
            self._progress.clear()
            self._members.set_rows([])
            for button in self._buttons:
                button.setEnabled(False)
            return

        self._details.setTitle(f"Szczegóły grupy „{group.name}”")
        self._key_id.setText(group.key_id or "klucz nie został jeszcze utworzony")
        saved = sum(member.share_status is ShareStatus.SAVED for member in group.members)
        self._progress.setText(f"{saved} z {group.member_count}")
        self._members.set_rows([
            [
                self._username_label(member.user_id, member.username),
                INVITATION_STATUS_LABELS[member.invitation_status],
                SHARE_STATUS_LABELS[member.share_status],
            ]
            for member in group.members
        ])

        invited = (
            group.status is GroupStatus.PROPOSED
            and group.my_invitation_status is InvitationStatus.PENDING
        )
        is_founder = group.created_by == self._session.user_id
        self._accept.setEnabled(invited)
        self._decline.setEnabled(invited)
        self._generate.setEnabled(
            is_founder and group.status in (GroupStatus.READY, GroupStatus.FAILED)
        )
        self._generate.setText(
            "Generuj klucz ponownie" if group.status is GroupStatus.FAILED else "Generuj klucz"
        )
        self._save_share.setEnabled(
            group.status is GroupStatus.GENERATING
            and group.my_share_status is ShareStatus.AWAITING
        )
        self._export.setEnabled(group.status is GroupStatus.ACTIVE)
