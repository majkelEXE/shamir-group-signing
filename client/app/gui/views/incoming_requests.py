"""Signing requests waiting for the logged-in user's decision."""

from hashlib import sha256

from PySide6.QtCore import Signal

from client.app.gui.views.request_row import RequestCard
from client.app.gui.widgets import Page, clear_layout
from client.app.models import SignRequestDetail


class IncomingRequestsView(Page):
    request_opened = Signal(int)

    def set_requests(self, requests: list[SignRequestDetail]) -> None:
        clear_layout(self.body)
        if not requests:
            self.add_intro("Wszystko załatwione", "Nowe prośby o podpis pojawią się tutaj.")
            return
        self.add_intro(
            "Czekają na Twoją decyzję",
            "Otwórz dokument, przeczytaj go i dodaj swój udział albo odrzuć prośbę.",
        )
        for request in requests:
            matches = sha256(request.doc_content).hexdigest() == request.doc_sha256
            card = RequestCard(request, "" if matches else "Skrót dokumentu się nie zgadza")
            card.clicked.connect(
                lambda _checked=False, request_id=request.id: self.request_opened.emit(request_id)
            )
            self.body.addWidget(card)
