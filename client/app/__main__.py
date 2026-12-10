"""Desktop application entry point: python -m client.app."""

import sys

from PySide6.QtWidgets import QApplication

from client.app.gui.demo_data import build_demo_data
from client.app.gui.theme import apply_theme
from client.app.gui.windows.login_window import LoginWindow
from client.app.gui.windows.main_window import MainWindow
from client.app.core.session import Session
from client.app.core.settings import APPLICATION_NAME, ORGANIZATION_NAME, AppSettings


def _demo_session(username: str) -> Session:
    """Session used until logging in through the server is implemented."""
    return Session(user_id=0, username=username, access_token="")


def main() -> int:
    app = QApplication(sys.argv)
    app.setOrganizationName(ORGANIZATION_NAME)
    app.setApplicationName(APPLICATION_NAME)
    app.setApplicationDisplayName("Grupowe podpisywanie dokumentów")
    apply_theme(app)

    settings = AppSettings()
    login_window = LoginWindow(settings.server_address)
    main_window: MainWindow | None = None

    def handle_login(address: str, username: str, password: str) -> None:
        nonlocal main_window
        settings.server_address = address
        session = _demo_session(username)
        main_window = MainWindow(session)
        main_window.load_data(build_demo_data(session))
        main_window.logout_requested.connect(handle_logout)
        main_window.show_status("Tryb demonstracyjny: logowanie i dane nie pochodzą jeszcze z serwera.")
        main_window.show()
        login_window.hide()

    def handle_logout() -> None:
        nonlocal main_window
        login_window.reset()
        login_window.show()
        if main_window is not None:
            main_window.close()
            main_window.deleteLater()
            main_window = None

    login_window.submitted.connect(handle_login)
    login_window.show()

    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
