"""Invitation to a group with the buttons that answer it."""

from PySide6.QtWidgets import QHBoxLayout

from client.app.gui.theme.colors import Color
from client.app.gui.widgets import (
    Avatar,
    Button,
    ButtonVariant,
    Card,
    make_label,
    show_not_implemented,
)
from client.app.models import GroupDetail


class InvitationCard(Card):
    def __init__(self, group: GroupDetail) -> None:
        super().__init__()
        self.body.addWidget(make_label(group.name, "headline"))
        self.body.addWidget(make_label(
            f"Zaprasza: {group.created_by_username}. "
            f"Podpis będzie wymagał {group.threshold} z {group.member_count} osób.",
            "muted",
        ))
        avatars = QHBoxLayout()
        avatars.setSpacing(8)
        for member in group.members:
            avatar = Avatar(member.username, ring=Color.CARD)
            avatar.setToolTip(member.username)
            avatars.addWidget(avatar)
        avatars.addStretch()
        self.body.addLayout(avatars)

        self.accept_button = Button("Przyjmij zaproszenie", ButtonVariant.PRIMARY)
        self.decline_button = Button("Odrzuć", ButtonVariant.DANGER)
        buttons = QHBoxLayout()
        for button in (self.accept_button, self.decline_button):
            button.clicked.connect(lambda: show_not_implemented(self))
            buttons.addWidget(button)
        buttons.addStretch()
        self.body.addLayout(buttons)
