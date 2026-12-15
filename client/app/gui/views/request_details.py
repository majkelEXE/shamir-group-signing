"""Document of a signing request and the decisions made so far."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout

from client.app.gui.widgets import (
    Avatar,
    DocumentPreview,
    Page,
    clear_layout,
    format_datetime,
    make_label,
)
from client.app.models import (
    Decision,
    GroupDetail,
    SignRequestDetail,
    SignRequestStatus,
    SignResponse,
)


def _response_text(request: SignRequestDetail, response: SignResponse) -> str:
    if response.decision is Decision.REJECTED:
        return f"Prośba odrzucona. {response.reason or 'Bez podanego powodu.'}"
    if response.user_id == request.initiator_id:
        return "Prośba wysłana, udział dodany."
    return "Dokument zatwierdzony, udział dodany."


def _outcome(request: SignRequestDetail, group: GroupDetail) -> str:
    if request.status is SignRequestStatus.COMPLETED:
        return "Zebrano próg. Serwer złożył klucz i podpisał dokument."
    if request.status is SignRequestStatus.CANCELLED:
        return "Prośba została anulowana."
    if request.status is SignRequestStatus.EXPIRED:
        return "Minął czas na zebranie udziałów."
    if request.status is SignRequestStatus.FAILED:
        unreachable = group.member_count - request.rejections < request.threshold
        return (
            "Progu nie da się już osiągnąć." if unreachable else "Nie udało się złożyć podpisu."
        )
    answered = {response.user_id for response in request.responses}
    waiting = [member.username for member in group.members if member.user_id not in answered]
    return f"Bez odpowiedzi: {', '.join(waiting)}" if waiting else ""


class RequestDetailsView(Page):
    def __init__(self) -> None:
        super().__init__()
        self._preview = DocumentPreview()
        self._responses = QVBoxLayout()
        self._responses.setSpacing(16)
        preview_row = QHBoxLayout()
        preview_row.addStretch()
        preview_row.addWidget(self._preview, stretch=100)
        preview_row.addStretch()
        self.body.addLayout(preview_row)
        self.body.addSpacing(12)
        self.body.addWidget(make_label("Przebieg", "title3"))
        self.body.addLayout(self._responses)

    def set_request(self, request: SignRequestDetail, group: GroupDetail) -> None:
        self._preview.show_document(request.doc_content)
        clear_layout(self._responses)
        for response in sorted(request.responses, key=lambda response: response.created_at):
            self._responses.addLayout(self._build_response(request, response))
        if outcome := _outcome(request, group):
            self._responses.addWidget(make_label(outcome, "muted"))
        self.verticalScrollBar().setValue(0)

    @staticmethod
    def _build_response(request: SignRequestDetail, response: SignResponse) -> QHBoxLayout:
        header = QHBoxLayout()
        header.setSpacing(10)
        header.addWidget(make_label(response.username, "field", wrap=False))
        header.addWidget(make_label(format_datetime(response.created_at), "caption", wrap=False))
        header.addStretch()
        text = QVBoxLayout()
        text.setSpacing(2)
        text.addLayout(header)
        text.addWidget(make_label(_response_text(request, response)))
        row = QHBoxLayout()
        row.setSpacing(14)
        row.addWidget(Avatar(response.username), alignment=Qt.AlignmentFlag.AlignTop)
        row.addLayout(text, stretch=1)
        return row
