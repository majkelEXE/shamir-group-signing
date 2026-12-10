"""Encrypted share files stored on this computer."""

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from client.app.gui.theme.colors import Color
from client.app.gui.theme.svg_icons import load_icon
from client.app.gui.widgets import (
    Card,
    ElidedLabel,
    Page,
    clear_layout,
    make_label,
    short_hex,
    show_not_implemented,
)
from client.app.models import GroupDetail, LocalShare


class MySharesView(Page):
    group_opened = Signal(int)

    def set_shares(self, shares: list[LocalShare], groups: list[GroupDetail]) -> None:
        clear_layout(self.body)
        self.add_intro(
            "Udziały na tym komputerze",
            "Każdy plik jest zaszyfrowany osobnym hasłem. "
            "Utraconego pliku ani hasła nie da się odzyskać.",
        )
        groups_by_key = {group.key_id: group for group in groups if group.key_id}
        for share in shares:
            self.body.addWidget(self._build_card(share, groups_by_key.get(share.key_id)))

        add = QPushButton("Dodaj plik udziału…")
        add.clicked.connect(lambda: show_not_implemented(self))
        self.body.addWidget(add, alignment=Qt.AlignmentFlag.AlignLeft)

    def _build_card(self, share: LocalShare, group: GroupDetail | None) -> Card:
        icon = QLabel()
        icon.setPixmap(load_icon("key", Color.WARNING, size=26).pixmap(QSize(26, 26)))
        text = QVBoxLayout()
        text.setSpacing(4)
        text.addWidget(ElidedLabel(share.label, "title3"))
        text.addWidget(make_label(f"Grupa {group.name}" if group else "Nieznana grupa", "muted"))
        text.addWidget(ElidedLabel(str(share.path), "muted"))
        text.addWidget(make_label(f"Klucz {short_hex(share.key_id)}", "mono"))

        row = QHBoxLayout()
        row.setSpacing(20)
        row.addWidget(icon)
        row.addLayout(text, stretch=1)
        if group:
            show_group = QPushButton("Pokaż grupę")
            show_group.clicked.connect(
                lambda _checked=False, group_id=group.id: self.group_opened.emit(group_id)
            )
            row.addWidget(show_group)
        card = Card()
        card.body.addLayout(row)
        return card
