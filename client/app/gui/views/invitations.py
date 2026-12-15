"""Groups the logged-in user has been invited to."""

from client.app.gui.views.invitation_card import InvitationCard
from client.app.gui.widgets import Page, clear_layout
from client.app.models import GroupDetail


class InvitationsView(Page):
    def set_groups(self, groups: list[GroupDetail]) -> None:
        clear_layout(self.body)
        self.add_intro(
            "Zaproszenia do grup" if groups else "Brak nowych zaproszeń",
            "Klucz grupy powstanie dopiero, gdy zaproszenie przyjmą wszyscy.",
        )
        for group in groups:
            self.body.addWidget(InvitationCard(group))
