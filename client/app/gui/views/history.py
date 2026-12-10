"""Sent and received signing requests with their results."""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QButtonGroup, QHBoxLayout, QPushButton, QVBoxLayout

from client.app.gui.views.request_row import RequestRow
from client.app.gui.widgets import Page, clear_layout, make_label
from client.app.models import SignRequestStatus, SignRequestSummary

_FILTERS = (
    ("Wszystkie", frozenset(SignRequestStatus)),
    ("Oczekujące", frozenset({SignRequestStatus.PENDING})),
    ("Podpisane", frozenset({SignRequestStatus.COMPLETED})),
    ("Bez podpisu", frozenset({
        SignRequestStatus.FAILED, SignRequestStatus.CANCELLED, SignRequestStatus.EXPIRED
    })),
)


class HistoryView(Page):
    request_opened = Signal(int)

    def __init__(self) -> None:
        super().__init__()
        self._requests: list[SignRequestSummary] = []
        self._filters = QButtonGroup(self)
        filters = QHBoxLayout()
        filters.setSpacing(8)
        for index, (text, _statuses) in enumerate(_FILTERS):
            button = QPushButton(text)
            button.setProperty("variant", "chip")
            button.setCheckable(True)
            self._filters.addButton(button, index)
            filters.addWidget(button)
        filters.addStretch()
        self._filters.button(0).setChecked(True)
        self._filters.idClicked.connect(self._show_requests)

        self._rows = QVBoxLayout()
        self._rows.setSpacing(8)
        self.body.addLayout(filters)
        self.body.addLayout(self._rows)

    def set_requests(self, requests: list[SignRequestSummary]) -> None:
        self._requests = sorted(requests, key=lambda request: request.created_at, reverse=True)
        self._show_requests()

    def _show_requests(self) -> None:
        clear_layout(self._rows)
        _text, statuses = _FILTERS[self._filters.checkedId()]
        requests = [request for request in self._requests if request.status in statuses]
        if not requests:
            self._rows.addWidget(make_label("Nie ma tu jeszcze żadnych próśb.", "muted"))
        for request in requests:
            row = RequestRow(request)
            row.clicked.connect(
                lambda _checked=False, request_id=request.id: self.request_opened.emit(request_id)
            )
            self._rows.addWidget(row)
