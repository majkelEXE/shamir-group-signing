"""Main window with the group rail, the sidebar, the current view and its side panel."""

from enum import StrEnum

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from client.app.core.session import Session
from client.app.gui.available_actions import can_answer_invitation, can_decide, needs_action
from client.app.gui.demo_data import DemoData
from client.app.gui.dialogs.approve_request import ApproveRequestDialog
from client.app.gui.dialogs.new_group import NewGroupDialog
from client.app.gui.dialogs.reject_request import RejectRequestDialog
from client.app.gui.dialogs.save_share import SaveShareDialog
from client.app.gui.shell.group_rail import BadgeKind, GroupRail, RailGroup
from client.app.gui.shell.member_panel import MemberPanel
from client.app.gui.shell.request_panel import RequestPanel
from client.app.gui.shell.sidebar import HEADER_HEIGHT, NavItem, NavSection, Sidebar
from client.app.gui.theme.colors import Color
from client.app.gui.views.group_overview import GroupOverviewView
from client.app.gui.views.history import HistoryView
from client.app.gui.views.incoming_requests import IncomingRequestsView
from client.app.gui.views.invitations import InvitationsView
from client.app.gui.views.my_shares import MySharesView
from client.app.gui.views.new_signature import NewSignatureView
from client.app.gui.views.request_details import RequestDetailsView
from client.app.gui.views.verify import VerifyView
from client.app.gui.widgets import ElidedLabel, format_datetime, show_not_implemented
from client.app.gui.widgets.labels import GROUP_STATUS_LABELS
from client.app.models import (
    GroupDetail,
    GroupStatus,
    LocalShare,
    SignRequestDetail,
    SignRequestStatus,
)

_SIDE_PANEL_WIDTH = 280


class HomePage(StrEnum):
    REQUESTS = "requests"
    INVITATIONS = "invitations"
    HISTORY = "history"
    SHARES = "shares"
    VERIFY = "verify"


class GroupPage(StrEnum):
    OVERVIEW = "overview"
    NEW_SIGNATURE = "new_signature"


_PAGE_TITLES = {
    HomePage.REQUESTS: "Prośby do mnie",
    HomePage.INVITATIONS: "Zaproszenia",
    HomePage.HISTORY: "Historia",
    HomePage.SHARES: "Moje udziały",
    HomePage.VERIFY: "Weryfikacja podpisu",
    GroupPage.OVERVIEW: "Przegląd",
    GroupPage.NEW_SIGNATURE: "Nowy podpis",
}
_REQUEST_ICONS = {
    SignRequestStatus.PENDING: ("file", Color.WARNING),
    SignRequestStatus.COMPLETED: ("check", Color.SUCCESS),
    SignRequestStatus.FAILED: ("cross", Color.TEXT_MUTED),
    SignRequestStatus.CANCELLED: ("cross", Color.TEXT_MUTED),
    SignRequestStatus.EXPIRED: ("cross", Color.TEXT_MUTED),
}


class MainWindow(QMainWindow):
    """Open the inbox, a group or a signing request and keep the navigation in sync."""

    logout_requested = Signal()

    def __init__(self, session: Session) -> None:
        super().__init__()
        self.setWindowTitle("Grupowe podpisywanie dokumentów")
        self.setMinimumSize(1160, 700)
        self.resize(1280, 820)
        self._session = session
        self._data = DemoData((), (), (), (), ())
        self._group: GroupDetail | None = None
        self._request: SignRequestDetail | None = None

        self._rail = GroupRail()
        self._rail.home_requested.connect(lambda: self.open_home())
        self._rail.group_requested.connect(lambda group_id: self.open_group(group_id))
        self._rail.new_group_requested.connect(self._open_new_group_dialog)
        self._sidebar = Sidebar(session.username)
        self._sidebar.item_requested.connect(self._open_item)
        self._sidebar.logout_requested.connect(self.logout_requested.emit)

        self._members = MemberPanel(session.user_id)
        self._request_panel = RequestPanel(session.user_id)
        self._request_panel.approve_requested.connect(self._open_approve_dialog)
        self._request_panel.reject_requested.connect(self._open_reject_dialog)
        self._request_panel.cancel_requested.connect(lambda: show_not_implemented(self))
        self._request_panel.save_signature_requested.connect(lambda: show_not_implemented(self))
        self._side_panel = QStackedWidget()
        self._side_panel.setFixedWidth(_SIDE_PANEL_WIDTH)
        self._side_panel.addWidget(self._members)
        self._side_panel.addWidget(self._request_panel)

        self._incoming_requests = IncomingRequestsView()
        self._incoming_requests.request_opened.connect(self.open_request)
        self._invitations = InvitationsView()
        self._history = HistoryView()
        self._history.request_opened.connect(self.open_request)
        self._my_shares = MySharesView()
        self._my_shares.group_opened.connect(lambda group_id: self.open_group(group_id))
        self._verify = VerifyView()
        self._group_overview = GroupOverviewView(session)
        self._group_overview.request_opened.connect(self.open_request)
        self._group_overview.save_share_requested.connect(self._open_save_share_dialog)
        self._group_overview.new_signature_requested.connect(
            lambda: self.open_group(self._group.id, GroupPage.NEW_SIGNATURE)
        )
        self._new_signature = NewSignatureView()
        self._request_details = RequestDetailsView()
        self._page_widgets = {
            HomePage.REQUESTS: self._incoming_requests,
            HomePage.INVITATIONS: self._invitations,
            HomePage.HISTORY: self._history,
            HomePage.SHARES: self._my_shares,
            HomePage.VERIFY: self._verify,
            GroupPage.OVERVIEW: self._group_overview,
            GroupPage.NEW_SIGNATURE: self._new_signature,
        }
        self._pages = QStackedWidget()
        for widget in (*self._page_widgets.values(), self._request_details):
            self._pages.addWidget(widget)

        self._title = ElidedLabel(role="heading")
        self._subtitle = QLabel()
        self._subtitle.setTextFormat(Qt.TextFormat.PlainText)
        self._subtitle.setProperty("role", "muted")
        header = QFrame()
        header.setObjectName("pageHeader")
        header.setFixedHeight(HEADER_HEIGHT)
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(36, 0, 36, 0)
        header_layout.setSpacing(14)
        header_layout.addWidget(self._title)
        header_layout.addWidget(self._subtitle)
        header_layout.addStretch()

        center = QVBoxLayout()
        center.setSpacing(0)
        center.addWidget(header)
        center.addWidget(self._pages, stretch=1)
        central = QWidget()
        layout = QHBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._rail)
        layout.addWidget(self._sidebar)
        layout.addLayout(center, stretch=1)
        layout.addWidget(self._side_panel)
        self.setCentralWidget(central)
        self.open_home()

    def load_data(self, data: DemoData) -> None:
        """Show new groups, shares and signing requests, starting from the inbox."""
        self._data = data
        invitations = [group for group in data.groups if can_answer_invitation(group)]
        self._incoming_requests.set_requests(self._waiting_requests())
        self._invitations.set_groups(invitations)
        self._history.set_requests(self._requests())
        self._my_shares.set_shares(data.shares, data.groups)

        self._rail.set_groups([self._rail_group(group) for group in data.groups])
        self._rail.set_home_count(len(self._waiting_requests()) + len(invitations))
        self._sidebar.user_panel.set_online(self._session.user_id in self._online_user_ids())
        self.open_home()

    def show_status(self, message: str) -> None:
        """Show a persistent message in the status bar."""
        self.statusBar().showMessage(message)

    def open_home(self, page: HomePage = HomePage.REQUESTS) -> None:
        self._group = None
        self._request = None
        self._rail.select_home()
        self._sidebar.show_sections("Skrzynka", self._home_sections(), page)
        self._side_panel.hide()
        self._show_page(self._page_widgets[page], _PAGE_TITLES[page])

    def open_group(self, group_id: int, page: GroupPage = GroupPage.OVERVIEW) -> None:
        group = self._select_group(group_id, page)
        self._request = None
        subtitle = ""
        if page is GroupPage.OVERVIEW:
            subtitle = GROUP_STATUS_LABELS[group.status]
            self._group_overview.set_group(
                group, self._online_user_ids(), self._group_requests(group)
            )
        else:
            self._new_signature.set_group(group, self._share_of(group))
        self._side_panel.setCurrentWidget(self._members)
        self._show_page(self._page_widgets[page], _PAGE_TITLES[page], subtitle)

    def open_request(self, request_id: int) -> None:
        request = next(r for r in self._requests() if r.id == request_id)
        group = self._select_group(request.group_id, request_id)
        self._request = request
        self._request_details.set_request(request, group)
        self._request_panel.show_request(request, has_share=self._share_of(group) is not None)
        self._side_panel.setCurrentWidget(self._request_panel)
        self._show_page(
            self._request_details,
            request.doc_name,
            f"{request.initiator_username}, {format_datetime(request.created_at)}",
        )

    def _open_item(self, key: HomePage | GroupPage | int) -> None:
        if isinstance(key, HomePage):
            self.open_home(key)
        elif isinstance(key, GroupPage):
            self.open_group(self._group.id, key)
        else:
            self.open_request(key)

    def _open_dialog(self, dialog: QDialog) -> None:
        dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        dialog.accepted.connect(lambda: show_not_implemented(self))
        dialog.open()

    def _open_new_group_dialog(self) -> None:
        self._open_dialog(NewGroupDialog(self._session, self._data.users, self))

    def _open_save_share_dialog(self) -> None:
        self._open_dialog(SaveShareDialog(self._group, self))

    def _open_approve_dialog(self) -> None:
        share = self._share_of(self._group)
        self._open_dialog(ApproveRequestDialog(self._request, share, self))

    def _open_reject_dialog(self) -> None:
        self._open_dialog(RejectRequestDialog(self._request, self))

    def _show_page(self, widget: QWidget, title: str, subtitle: str = "") -> None:
        self._title.set_full_text(title)
        self._subtitle.setText(subtitle)
        self._pages.setCurrentWidget(widget)

    def _select_group(self, group_id: int, selected: GroupPage | int) -> GroupDetail:
        group = next(group for group in self._data.groups if group.id == group_id)
        self._group = group
        self._rail.select_group(group_id)
        self._sidebar.show_sections(group.name, self._group_sections(group), selected)
        self._members.show_group(group, self._online_user_ids())
        self._side_panel.show()
        return group

    def _share_of(self, group: GroupDetail) -> LocalShare | None:
        return next(
            (share for share in self._data.shares if share.key_id == group.key_id), None
        )

    def _group_requests(self, group: GroupDetail) -> list[SignRequestDetail]:
        """Requests of the group, starting from the newest."""
        return sorted(
            (request for request in self._requests() if request.group_id == group.id),
            key=lambda request: request.created_at,
            reverse=True,
        )

    def _requests(self) -> list[SignRequestDetail]:
        return [*self._data.my_requests, *self._data.incoming_requests]

    def _waiting_requests(self) -> list[SignRequestDetail]:
        return [
            request
            for request in self._requests()
            if can_decide(request, self._session.user_id)
        ]

    def _online_user_ids(self) -> set[int]:
        return {user.id for user in self._data.users if user.online}

    def _rail_group(self, group: GroupDetail) -> RailGroup:
        waiting = sum(request.group_id == group.id for request in self._waiting_requests())
        if waiting:
            badge, kind = str(waiting), BadgeKind.COUNT
        else:
            badge = "!" if needs_action(group, self._session.user_id) else ""
            kind = BadgeKind.ACTION
        return RailGroup(
            group.id, group.name, badge, kind, invited=group.status is GroupStatus.PROPOSED
        )

    def _home_sections(self) -> tuple[NavSection, ...]:
        invitations = sum(can_answer_invitation(group) for group in self._data.groups)

        def item(page: HomePage, icon: str, count: int = 0) -> NavItem:
            return NavItem(page, _PAGE_TITLES[page], icon, count=count)

        return (
            NavSection((
                item(HomePage.REQUESTS, "inbox", len(self._waiting_requests())),
                item(HomePage.INVITATIONS, "mail", invitations),
                item(HomePage.HISTORY, "clock"),
            )),
            NavSection(
                (item(HomePage.SHARES, "key"), item(HomePage.VERIFY, "shield")),
                title="Na tym komputerze",
            ),
        )

    def _group_sections(self, group: GroupDetail) -> tuple[NavSection, ...]:
        pages = [NavItem(GroupPage.OVERVIEW, _PAGE_TITLES[GroupPage.OVERVIEW], "grid")]
        if group.status is GroupStatus.ACTIVE:
            page = GroupPage.NEW_SIGNATURE
            pages.append(NavItem(page, _PAGE_TITLES[page], "pen"))
        sections = [NavSection(tuple(pages))]

        waiting_ids = {request.id for request in self._waiting_requests()}
        if requests := self._group_requests(group):
            sections.append(NavSection(
                tuple(
                    NavItem(
                        request.id,
                        request.doc_name,
                        *_REQUEST_ICONS[request.status],
                        count=int(request.id in waiting_ids),
                    )
                    for request in requests
                ),
                title="Prośby o podpis",
            ))
        return tuple(sections)
