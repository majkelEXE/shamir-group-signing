"""Main window with the group rail, the sidebar, the current view and group members."""

from enum import StrEnum

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from client.app.core.session import Session
from client.app.gui.demo_data import DemoData
from client.app.gui.dialogs.new_group import NewGroupDialog
from client.app.gui.group_actions import can_answer_invitation, needs_action
from client.app.gui.shell.group_rail import BadgeKind, GroupRail, RailGroup
from client.app.gui.shell.member_panel import MemberPanel
from client.app.gui.shell.sidebar import HEADER_HEIGHT, NavItem, NavSection, Sidebar
from client.app.gui.tabs.group_overview import GroupOverviewTab
from client.app.gui.tabs.history import HistoryTab
from client.app.gui.tabs.incoming_requests import IncomingRequestsTab
from client.app.gui.tabs.invitations import InvitationsTab
from client.app.gui.tabs.my_shares import MySharesTab
from client.app.gui.tabs.new_signature import NewSignatureTab
from client.app.gui.tabs.request_details import RequestDetailsTab
from client.app.gui.tabs.verify import VerifyTab
from client.app.gui.theme.colors import Color
from client.app.gui.widgets import format_datetime
from client.app.models import GroupDetail, GroupStatus, SignRequestDetail, SignRequestStatus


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
        self.setMinimumSize(1100, 700)
        self.resize(1280, 820)
        self._session = session
        self._data = DemoData((), (), (), (), ())
        self._group: GroupDetail | None = None

        self._rail = GroupRail()
        self._rail.home_requested.connect(lambda: self.open_home())
        self._rail.group_requested.connect(lambda group_id: self.open_group(group_id))
        self._rail.new_group_requested.connect(self._open_new_group_dialog)
        self._sidebar = Sidebar(session.username)
        self._sidebar.item_requested.connect(self._open_item)
        self._sidebar.logout_requested.connect(self.logout_requested.emit)
        self._members = MemberPanel(session.user_id)

        self._incoming_requests = IncomingRequestsTab()
        self._incoming_requests.request_opened.connect(self.open_request)
        self._invitations = InvitationsTab()
        self._invitations.group_opened.connect(lambda group_id: self.open_group(group_id))
        self._history = HistoryTab()
        self._history.request_opened.connect(self.open_request)
        self._my_shares = MySharesTab()
        self._verify = VerifyTab()
        self._group_overview = GroupOverviewTab(session)
        self._new_signature = NewSignatureTab()
        self._request_details = RequestDetailsTab(session)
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
            widget.layout().setContentsMargins(28, 24, 28, 28)
            widget.layout().setSpacing(16)
            self._pages.addWidget(widget)

        self._title = QLabel()
        self._title.setTextFormat(Qt.TextFormat.PlainText)
        self._title.setProperty("role", "heading")
        self._subtitle = QLabel()
        self._subtitle.setTextFormat(Qt.TextFormat.PlainText)
        self._subtitle.setProperty("role", "muted")
        header = QFrame()
        header.setObjectName("pageHeader")
        header.setFixedHeight(HEADER_HEIGHT)
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(28, 0, 28, 0)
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
        layout.addWidget(self._members)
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
        self._rail.select_home()
        self._sidebar.show_sections("Skrzynka", self._home_sections(), page)
        self._members.hide()
        self._show_page(self._page_widgets[page], _PAGE_TITLES[page])

    def open_group(self, group_id: int, page: GroupPage = GroupPage.OVERVIEW) -> None:
        group = self._select_group(group_id, page)
        if page is GroupPage.OVERVIEW:
            self._group_overview.set_group(group)
        else:
            share = next((s for s in self._data.shares if s.key_id == group.key_id), None)
            self._new_signature.set_group(group, share)
        self._show_page(self._page_widgets[page], _PAGE_TITLES[page])

    def open_request(self, request_id: int) -> None:
        request = next(r for r in self._requests() if r.id == request_id)
        self._select_group(request.group_id, request_id)
        self._request_details.set_request(request)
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

    def _open_new_group_dialog(self) -> None:
        dialog = NewGroupDialog(self._session, self._data.users, self)
        dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        dialog.open()

    def _show_page(self, widget: QWidget, title: str, subtitle: str = "") -> None:
        self._title.setText(title)
        self._subtitle.setText(subtitle)
        self._pages.setCurrentWidget(widget)

    def _select_group(self, group_id: int, selected: GroupPage | int) -> GroupDetail:
        group = next(group for group in self._data.groups if group.id == group_id)
        self._group = group
        self._rail.select_group(group_id)
        self._sidebar.show_sections(group.name, self._group_sections(group), selected)
        self._members.show_group(group, self._online_user_ids())
        self._members.show()
        return group

    def _requests(self) -> list[SignRequestDetail]:
        return [*self._data.my_requests, *self._data.incoming_requests]

    def _waiting_requests(self) -> list[SignRequestDetail]:
        return [
            request
            for request in self._data.incoming_requests
            if request.status is SignRequestStatus.PENDING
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
        requests = sorted(
            (request for request in self._requests() if request.group_id == group.id),
            key=lambda request: request.created_at,
            reverse=True,
        )
        if requests:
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
