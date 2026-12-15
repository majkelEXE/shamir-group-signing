"""Logged-in user and the logout button at the bottom of the sidebar."""

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from client.app.gui.theme.colors import Color
from client.app.gui.theme.svg_icons import load_icon
from client.app.gui.widgets import Avatar


class UserPanel(QFrame):
    logout_requested = Signal()

    def __init__(self, username: str) -> None:
        super().__init__()
        self.setObjectName("userPanel")
        self._avatar = Avatar(username, ring=Color.FIELD)
        name = QLabel(username)
        name.setTextFormat(Qt.TextFormat.PlainText)
        name.setProperty("role", "field")
        self._state = QLabel()
        self._state.setProperty("role", "caption")

        logout = QPushButton()
        logout.setProperty("variant", "icon")
        logout.setIcon(load_icon("log-out", Color.TEXT_MUTED))
        logout.setIconSize(QSize(20, 20))
        logout.setFixedSize(38, 38)
        logout.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        logout.setToolTip("Wyloguj")
        logout.setAccessibleName("Wyloguj")
        logout.clicked.connect(self.logout_requested.emit)

        text = QVBoxLayout()
        text.setSpacing(0)
        text.addWidget(name)
        text.addWidget(self._state)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 10)
        layout.setSpacing(12)
        layout.addWidget(self._avatar)
        layout.addLayout(text, stretch=1)
        layout.addWidget(logout)

    def set_online(self, online: bool) -> None:
        self._avatar.set_online(online)
        self._state.setText("Online" if online else "Offline")
