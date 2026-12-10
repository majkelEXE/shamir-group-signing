"""Sent and received signing requests with their results."""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QVBoxLayout, QWidget

from client.app.gui.widgets import SIGN_REQUEST_STATUS_LABELS, Table, format_datetime
from client.app.models import SignRequestSummary


class HistoryTab(QWidget):
    request_opened = Signal(int)

    def __init__(self) -> None:
        super().__init__()
        self._requests: list[SignRequestSummary] = []
        self._table = Table(
            ["Dokument", "Grupa", "Inicjator", "Status", "Zebrane udziały", "Utworzono"]
        )
        self._table.row_opened.connect(
            lambda row: self.request_opened.emit(self._requests[row].id)
        )
        layout = QVBoxLayout(self)
        layout.addWidget(self._table)

    def set_requests(self, requests: list[SignRequestSummary]) -> None:
        self._requests = sorted(requests, key=lambda request: request.created_at, reverse=True)
        self._table.set_rows([
            [
                request.doc_name,
                request.group_name,
                request.initiator_username,
                SIGN_REQUEST_STATUS_LABELS[request.status],
                f"{request.approvals} z {request.threshold}",
                format_datetime(request.created_at),
            ]
            for request in self._requests
        ])
