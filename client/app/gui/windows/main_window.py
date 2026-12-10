"""Main window with side navigation between the application views."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QListWidget,
    QMainWindow,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from client.app.gui.demo_data import DemoData
from client.app.gui.tabs.history import HistoryTab
from client.app.gui.tabs.incoming_requests import IncomingRequestsTab
from client.app.gui.tabs.my_groups import MyGroupsTab
from client.app.gui.tabs.my_shares import MySharesTab
from client.app.gui.tabs.new_group import NewGroupTab
from client.app.gui.tabs.new_signature import NewSignatureTab
from client.app.gui.tabs.verify import VerifyTab
from client.app.gui.widgets import Avatar
from client.app.models import SignRequestStatus
from client.app.core.session import Session


class MainWindow(QMainWindow):
    """Navigation, the current view and the logged-in user's controls."""

    logout_requested = Signal()

    def __init__(self, session: Session) -> None:
        super().__init__()
        self.setWindowTitle("Grupowe podpisywanie dokumentów")
        self.resize(1180, 780)

        self._my_groups = MyGroupsTab(session)
        self._new_group = NewGroupTab(session)
        self._my_shares = MySharesTab()
        self._new_signature = NewSignatureTab()
        self._incoming_requests = IncomingRequestsTab()
        self._history = HistoryTab()
        tabs = (
            ("Moje grupy", self._my_groups),
            ("Nowa grupa", self._new_group),
            ("Moje udziały", self._my_shares),
            ("Nowy podpis", self._new_signature),
            ("Prośby do mnie", self._incoming_requests),
            ("Historia", self._history),
            ("Weryfikacja", VerifyTab()),
        )

        self._navigation = QListWidget()
        self._navigation.setFixedWidth(220)
        # Without the style sheet applied first, the items get too little height.
        self._navigation.ensurePolished()
        self._pages = QStackedWidget()
        for title, tab in tabs:
            self._navigation.addItem(title)
            self._pages.addWidget(tab)
        self._navigation.currentRowChanged.connect(self._pages.setCurrentIndex)
        self._navigation.setCurrentRow(0)

        user_label = QLabel(session.username)
        user_label.setTextFormat(Qt.TextFormat.PlainText)
        user_label.setProperty("role", "field")
        logout_button = QPushButton("Wyloguj")
        logout_button.clicked.connect(self.logout_requested.emit)

        header = QHBoxLayout()
        header.setSpacing(12)
        header.addWidget(Avatar(session.username))
        header.addWidget(user_label)
        header.addStretch()
        header.addWidget(logout_button)

        body = QHBoxLayout()
        body.setSpacing(16)
        body.addWidget(self._navigation)
        body.addWidget(self._pages, stretch=1)

        central = QWidget()
        layout = QVBoxLayout(central)
        layout.setContentsMargins(20, 16, 20, 20)
        layout.setSpacing(16)
        layout.addLayout(header)
        layout.addLayout(body, stretch=1)
        self.setCentralWidget(central)
        self._navigation.setFocus()

    def load_data(self, data: DemoData) -> None:
        """Fill every tab with groups, shares and signing requests."""
        self._my_groups.set_groups(data.groups)
        self._new_group.set_users(data.users)
        self._my_shares.set_shares(data.shares, data.groups)
        self._new_signature.set_data(data.shares, data.groups, data.my_requests)
        self._incoming_requests.set_requests([
            request
            for request in data.incoming_requests
            if request.status is SignRequestStatus.PENDING
        ])
        self._history.set_requests([*data.my_requests, *data.incoming_requests])

    def show_status(self, message: str) -> None:
        """Show a persistent message in the status bar."""
        self.statusBar().showMessage(message)
