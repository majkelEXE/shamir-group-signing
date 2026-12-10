"""Signing requests waiting for the logged-in user's decision."""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from client.app.gui.widgets import Table, format_datetime
from client.app.models import SignRequestSummary


class IncomingRequestsTab(QWidget):
    request_opened = Signal(int)

    def __init__(self) -> None:
        super().__init__()
        self._requests: list[SignRequestSummary] = []
        self._table = Table(["Dokument", "Grupa", "Inicjator", "Utworzono", "Zebrane udziały"])
        self._table.row_opened.connect(
            lambda row: self.request_opened.emit(self._requests[row].id)
        )

        hint = QLabel("Kliknij prośbę, żeby przeczytać dokument i podjąć decyzję.")
        hint.setWordWrap(True)
        layout = QVBoxLayout(self)
        layout.addWidget(hint)
        layout.addWidget(self._table, stretch=1)

    def set_requests(self, requests: list[SignRequestSummary]) -> None:
        self._requests = list(requests)
        self._table.set_rows([
            [
                request.doc_name,
                request.group_name,
                request.initiator_username,
                format_datetime(request.created_at),
                f"{request.approvals} z {request.threshold}",
            ]
            for request in self._requests
        ])
