"""Groups the logged-in user has been invited to."""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from client.app.gui.widgets import Table
from client.app.models import GroupDetail


class InvitationsTab(QWidget):
    group_opened = Signal(int)

    def __init__(self) -> None:
        super().__init__()
        self._groups: list[GroupDetail] = []
        self._table = Table(["Grupa", "Zaprasza", "Próg"])
        self._table.row_opened.connect(lambda row: self.group_opened.emit(self._groups[row].id))

        hint = QLabel(
            "Kliknij zaproszenie, żeby zobaczyć członków grupy i odpowiedzieć. "
            "Klucz powstanie dopiero, gdy zaproszenie przyjmą wszyscy."
        )
        hint.setWordWrap(True)
        layout = QVBoxLayout(self)
        layout.addWidget(hint)
        layout.addWidget(self._table, stretch=1)

    def set_groups(self, groups: list[GroupDetail]) -> None:
        self._groups = list(groups)
        self._table.set_rows([
            [group.name, group.created_by_username, f"{group.threshold} z {group.member_count}"]
            for group in self._groups
        ])
