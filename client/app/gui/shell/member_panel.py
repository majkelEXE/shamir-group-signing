"""Members of the selected group, divided into online and offline."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from client.app.gui.widgets import INVITATION_STATUS_LABELS, SHARE_STATUS_LABELS, Avatar
from client.app.models import GroupDetail, GroupMember, GroupStatus


def member_state(group: GroupDetail, member: GroupMember) -> str:
    """Describe the share once the key exists, and the invitation before that."""
    has_key = group.status in (GroupStatus.GENERATING, GroupStatus.ACTIVE)
    state = (
        SHARE_STATUS_LABELS[member.share_status] if has_key
        else INVITATION_STATUS_LABELS[member.invitation_status]
    )
    return f"{state}, założyciel" if member.user_id == group.created_by else state


class MemberPanel(QFrame):
    def __init__(self, user_id: int) -> None:
        super().__init__()
        self._user_id = user_id
        self.setObjectName("memberPanel")
        self.setFixedWidth(272)
        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._scroll)

    def show_group(self, group: GroupDetail, online_user_ids: set[int]) -> None:
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(12)
        for title, online in (("Online", True), ("Offline", False)):
            members = [m for m in group.members if (m.user_id in online_user_ids) is online]
            if not members:
                continue
            label = QLabel(f"{title}: {len(members)}")
            label.setProperty("role", "section")
            layout.addWidget(label)
            for member in members:
                layout.addLayout(self._build_member(group, member, online))
        layout.addStretch()
        self._scroll.setWidget(content)

    def _build_member(self, group: GroupDetail, member: GroupMember, online: bool) -> QHBoxLayout:
        is_me = member.user_id == self._user_id
        name = QLabel(f"{member.username} (Ty)" if is_me else member.username)
        name.setTextFormat(Qt.TextFormat.PlainText)
        name.setProperty("role", "field")
        state = QLabel(member_state(group, member))
        state.setProperty("role", "caption")

        text = QVBoxLayout()
        text.setSpacing(0)
        text.addWidget(name)
        text.addWidget(state)
        row = QHBoxLayout()
        row.setSpacing(12)
        avatar = Avatar(member.username)
        avatar.set_online(online)
        row.addWidget(avatar)
        row.addLayout(text, stretch=1)
        return row
