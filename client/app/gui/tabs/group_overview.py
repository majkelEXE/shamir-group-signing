"""Selected group: its key, the invitation and the steps of creating the key."""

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

from client.app.core.session import Session
from client.app.gui.group_actions import (
    can_answer_invitation,
    can_generate_key,
    can_save_share,
)
from client.app.gui.widgets import (
    GROUP_STATUS_LABELS,
    Button,
    ButtonVariant,
    group_hex,
    show_not_implemented,
)
from client.app.models import GroupDetail, GroupStatus, ShareStatus


class GroupOverviewTab(QWidget):
    def __init__(self, session: Session) -> None:
        super().__init__()
        self._session = session

        self._status = QLabel()
        self._founder = QLabel()
        self._founder.setTextFormat(Qt.TextFormat.PlainText)
        self._threshold = QLabel()
        self._key_id = QLabel()
        self._key_id.setWordWrap(True)
        self._key_id.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self._progress = QLabel()

        self._accept = Button("Przyjmij zaproszenie", ButtonVariant.PRIMARY)
        self._decline = Button("Odrzuć", ButtonVariant.DANGER)
        self._generate = Button("Generuj klucz", ButtonVariant.PRIMARY)
        self._save_share = Button("Zapisz mój udział…", ButtonVariant.PRIMARY)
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
        info.setHorizontalSpacing(24)
        info.setVerticalSpacing(12)
        info.addRow("Status", self._status)
        info.addRow("Założyciel", self._founder)
        info.addRow("Próg", self._threshold)
        info.addRow("Zapisane udziały", self._progress)
        info.addRow("Identyfikator klucza", self._key_id)

        details = QGroupBox("Grupa")
        details_layout = QVBoxLayout(details)
        details_layout.setSpacing(20)
        details_layout.addLayout(info)
        details_layout.addLayout(buttons)

        layout = QVBoxLayout(self)
        layout.addWidget(details)
        layout.addStretch()

    def set_group(self, group: GroupDetail) -> None:
        is_founder = group.created_by == self._session.user_id
        saved = sum(member.share_status is ShareStatus.SAVED for member in group.members)
        self._status.setText(GROUP_STATUS_LABELS[group.status])
        self._founder.setText(
            f"{group.created_by_username} (Ty)" if is_founder else group.created_by_username
        )
        self._threshold.setText(f"Podpis wymaga {group.threshold} z {group.member_count} osób")
        self._progress.setText(f"{saved} z {group.member_count}")
        self._key_id.setText(
            group_hex(group.key_id) if group.key_id else "Klucz nie został jeszcze utworzony"
        )

        can_answer = can_answer_invitation(group)
        self._accept.setVisible(can_answer)
        self._decline.setVisible(can_answer)
        self._generate.setVisible(can_generate_key(group, self._session.user_id))
        self._generate.setText(
            "Generuj klucz ponownie" if group.status is GroupStatus.FAILED else "Generuj klucz"
        )
        self._save_share.setVisible(can_save_share(group))
        self._export.setVisible(group.status is GroupStatus.ACTIVE)
