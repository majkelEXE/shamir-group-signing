"""Selected group at its current stage: from the invitation to signing."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QVBoxLayout

from client.app.core.session import Session
from client.app.gui.available_actions import (
    can_answer_invitation,
    can_generate_key,
    can_save_share,
)
from client.app.gui.views.invitation_card import InvitationCard
from client.app.gui.views.request_row import RequestRow
from client.app.gui.widgets import (
    Button,
    ButtonVariant,
    Card,
    Page,
    ShareMeter,
    ShareTile,
    Status,
    StatusLabel,
    clear_layout,
    group_hex,
    make_label,
    show_not_implemented,
)
from client.app.models import (
    GroupDetail,
    GroupStatus,
    InvitationStatus,
    ShareStatus,
    SignRequestSummary,
)

_RECENT_REQUESTS = 3


def _names(group: GroupDetail, user_ids: set[int]) -> str:
    return ", ".join(m.username for m in group.members if m.user_id in user_ids)


class GroupOverviewView(Page):
    new_signature_requested = Signal()
    save_share_requested = Signal()
    request_opened = Signal(int)

    def __init__(self, session: Session) -> None:
        super().__init__()
        self._session = session

    def set_group(
        self,
        group: GroupDetail,
        online_user_ids: set[int],
        requests: list[SignRequestSummary],
    ) -> None:
        """Show the group; ``requests`` are sorted from the newest."""
        clear_layout(self.body)
        if can_answer_invitation(group):
            self.body.addWidget(InvitationCard(group))
        elif group.status is GroupStatus.PROPOSED:
            self._show_waiting_for_answers(group)
        elif group.status is GroupStatus.DECLINED:
            self._add_card(
                "Propozycja odrzucona",
                "Jedna osoba odrzuciła zaproszenie, więc grupa nie powstanie.",
            )
        elif group.status is GroupStatus.GENERATING:
            self._show_key_creation(group)
        elif group.status is GroupStatus.ACTIVE:
            self._show_active(group)
            self._show_recent_requests(requests)
        else:
            self._show_ready(group, online_user_ids)

    def _add_card(self, headline: str, explanation: str) -> Card:
        card = Card()
        card.body.addWidget(make_label(headline, "headline"))
        card.body.addWidget(make_label(explanation, "muted"))
        self.body.addWidget(card)
        return card

    @staticmethod
    def _add_meter(card: Card, group: GroupDetail) -> None:
        meter = ShareMeter(tile_size=58)
        meter.set_tiles([
            ShareTile(done=member.share_status is ShareStatus.SAVED, username=member.username)
            for member in group.members
        ])
        card.body.addWidget(meter)

    @staticmethod
    def _add_buttons(card: Card, *buttons: QPushButton) -> None:
        row = QHBoxLayout()
        for button in buttons:
            row.addWidget(button)
        row.addStretch()
        card.body.addLayout(row)

    @staticmethod
    def _add_status(card: Card, text: str, status: Status) -> None:
        label = StatusLabel()
        card.body.addWidget(label)
        label.show_message(text, status)

    def _show_waiting_for_answers(self, group: GroupDetail) -> None:
        waiting = {
            member.user_id
            for member in group.members
            if member.invitation_status is InvitationStatus.PENDING
        }
        self._add_card(
            "Czekamy na odpowiedzi",
            f"Zaproszenia nie przyjęły jeszcze: {_names(group, waiting)}. "
            "Potem założyciel grupy wygeneruje klucz.",
        )

    def _show_ready(self, group: GroupDetail, online_user_ids: set[int]) -> None:
        failed = group.status is GroupStatus.FAILED
        card = self._add_card(
            "Klucz nie powstał" if failed else "Wszyscy przyjęli zaproszenie",
            "Nie wszyscy zapisali swój udział na czas. Ponowna próba utworzy nowy klucz."
            if failed
            else "Po wygenerowaniu klucza każda osoba zapisze swój udział na własnym komputerze.",
        )
        self._add_meter(card, group)
        if not can_generate_key(group, self._session.user_id):
            self._add_status(
                card, f"Klucz generuje założyciel: {group.created_by_username}.", Status.NEUTRAL
            )
            return

        offline = {member.user_id for member in group.members} - online_user_ids
        if offline:
            self._add_status(
                card,
                f"Wszyscy muszą być online. Brakuje: {_names(group, offline)}.",
                Status.WARNING,
            )
        else:
            self._add_status(card, "Wszyscy są online.", Status.SUCCESS)
        generate = Button(
            "Generuj klucz ponownie" if failed else "Generuj klucz", ButtonVariant.PRIMARY
        )
        generate.setEnabled(not offline)
        generate.clicked.connect(lambda: show_not_implemented(self))
        self._add_buttons(card, generate)

    def _show_key_creation(self, group: GroupDetail) -> None:
        saved = sum(member.share_status is ShareStatus.SAVED for member in group.members)
        card = self._add_card(
            "Powstaje klucz grupy",
            f"Udział zapisało {saved} z {group.member_count} osób. Jeśli ktoś nie zdąży "
            "albo się rozłączy, trzeba będzie zacząć od nowa.",
        )
        self._add_meter(card, group)
        if can_save_share(group):
            save = Button("Zapisz mój udział", ButtonVariant.PRIMARY)
            save.clicked.connect(self.save_share_requested.emit)
            self._add_buttons(card, save)
        else:
            self._add_status(
                card, "Twój udział jest zapisany. Czekamy na pozostałych.", Status.SUCCESS
            )

    def _show_active(self, group: GroupDetail) -> None:
        card = self._add_card(
            f"Podpis wymaga {group.threshold} z {group.member_count} osób",
            "Każdy członek ma jeden udział klucza prywatnego. Serwer złoży klucz na chwilę, "
            f"gdy zbierze {group.threshold} z nich.",
        )
        self._add_meter(card, group)
        if group.key_id:
            key_id = make_label(group_hex(group.key_id), "mono")
            key_id.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            fingerprint = QVBoxLayout()
            fingerprint.setSpacing(4)
            fingerprint.addWidget(make_label("Odcisk klucza publicznego", "muted"))
            fingerprint.addWidget(key_id)
            card.body.addLayout(fingerprint)
        new_signature = Button("Nowy podpis", ButtonVariant.PRIMARY)
        new_signature.clicked.connect(self.new_signature_requested.emit)
        export = QPushButton("Eksportuj klucz publiczny…")
        export.clicked.connect(lambda: show_not_implemented(self))
        self._add_buttons(card, new_signature, export)

    def _show_recent_requests(self, requests: list[SignRequestSummary]) -> None:
        if not requests:
            return
        self.body.addSpacing(14)
        self.body.addWidget(make_label("Ostatnie prośby", "title3"))
        for request in requests[:_RECENT_REQUESTS]:
            row = RequestRow(request, in_group=True)
            row.clicked.connect(
                lambda _checked=False, request_id=request.id: self.request_opened.emit(request_id)
            )
            self.body.addWidget(row)
