"""Navigation between the inbox, groups and signing requests with the demo data."""

import pytest
from PySide6.QtCore import QEvent, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QLabel, QPushButton

from client.app.core.session import Session
from client.app.gui.demo_data import build_demo_data
from client.app.gui.dialogs.new_group import NewGroupDialog
from client.app.gui.shell.group_rail import initials
from client.app.gui.windows.main_window import GroupPage, HomePage, MainWindow

SESSION = Session(user_id=0, username="michal", access_token="")


@pytest.fixture
def data():
    return build_demo_data(SESSION)


@pytest.fixture
def window(qt_app, data):
    main_window = MainWindow(SESSION)
    main_window.load_data(data)
    main_window.show()
    qt_app.processEvents()
    yield main_window
    main_window.close()
    main_window.deleteLater()
    qt_app.sendPostedEvents(main_window, QEvent.Type.DeferredDelete)


def _group_id(data, name):
    return next(group.id for group in data.groups if group.name == name)


def _request_id(data, doc_name):
    requests = (*data.my_requests, *data.incoming_requests)
    return next(request.id for request in requests if request.doc_name == doc_name)


def _sidebar_texts(window):
    """Entries the user sees, from top to bottom."""
    entries = [
        button
        for button in window._sidebar.findChildren(QPushButton)
        if button.isVisible() and button.property("variant") == "nav"
    ]
    return [button.toolTip() for button in sorted(entries, key=lambda button: button.y())]


def _visible_buttons(view):
    return {button.text() for button in view._buttons if button.isVisible()}


@pytest.mark.parametrize(("page", "title"), [
    (HomePage.REQUESTS, "Prośby do mnie"),
    (HomePage.INVITATIONS, "Zaproszenia"),
    (HomePage.HISTORY, "Historia"),
    (HomePage.SHARES, "Moje udziały"),
    (HomePage.VERIFY, "Weryfikacja podpisu"),
])
def test_sidebar_opens_inbox_pages(window, page, title):
    window._sidebar._buttons[page].click()

    assert window._title.text() == title
    assert window._pages.currentWidget() is window._page_widgets[page]
    assert window._sidebar._buttons[page].isChecked()
    assert window._rail._home.button.isChecked()
    assert window._members.isHidden()


def test_rail_marks_groups_that_wait_for_the_user(window, data):
    badges = {
        group.name: window._rail._group_slots[group.id].badge_text() for group in data.groups
    }

    assert badges == {
        "Zarząd": "1",
        "Projekt kryptografia": "1",
        "Księgowość": "!",
        "Dział IT": "!",
        "Audyt": "!",
        "Kadry": "!",
    }
    assert window._rail._home.badge_text() == "3"


@pytest.mark.parametrize(("name", "pages", "requests", "buttons"), [
    ("Zarząd", ["Przegląd", "Nowy podpis"], ["aneks.txt", "protokol.txt", "umowa_najmu.txt"],
     {"Eksportuj klucz publiczny…"}),
    ("Księgowość", ["Przegląd"], [], {"Przyjmij zaproszenie", "Odrzuć"}),
    ("Dział IT", ["Przegląd"], [], {"Generuj klucz"}),
    ("Audyt", ["Przegląd"], [], {"Zapisz mój udział…"}),
    ("Kadry", ["Przegląd"], [], {"Generuj klucz ponownie"}),
])
def test_rail_opens_group(qt_app, window, data, name, pages, requests, buttons):
    window._rail._group_slots[_group_id(data, name)].button.click()
    qt_app.processEvents()

    assert window._sidebar._title.text() == name
    assert window._title.text() == "Przegląd"
    assert _sidebar_texts(window) == [*pages, *requests]
    assert _visible_buttons(window._group_overview) == buttons
    assert window._members.isVisible()


def test_inbox_request_opens_inside_its_group(window, data):
    window._incoming_requests._table.row_opened.emit(0)

    request_id = _request_id(data, "umowa_najmu.txt")
    assert window._title.text() == "umowa_najmu.txt"
    assert window._sidebar._title.text() == "Zarząd"
    assert window._sidebar._buttons[request_id].isChecked()
    assert window._rail._group_slots[_group_id(data, "Zarząd")].button.isChecked()


@pytest.mark.parametrize(("doc_name", "visible", "can_approve"), [
    ("umowa_najmu.txt", {"_approve", "_reject", "_reason"}, True),
    ("faktura_2026_11.txt", {"_approve", "_reject", "_reason"}, False),
    ("regulamin.txt", {"_cancel"}, None),
    ("protokol.txt", {"_save_signature"}, None),
    ("aneks.txt", set(), None),
])
def test_request_offers_only_possible_actions(window, data, doc_name, visible, can_approve):
    window.open_request(_request_id(data, doc_name))

    view = window._request_details
    actions = ("_approve", "_reject", "_reason", "_cancel", "_save_signature")
    assert {name for name in actions if getattr(view, name).isVisible()} == visible
    if can_approve is not None:
        assert view._approve.isEnabled() is can_approve


def test_new_signature_uses_the_share_of_the_group_and_forgets_the_password(
    window, data, tmp_path
):
    document = tmp_path / "umowa.txt"
    document.write_text("umowa")
    window.open_group(_group_id(data, "Zarząd"), GroupPage.NEW_SIGNATURE)
    form = window._new_signature
    assert form._share.text() == "Komputer domowy"
    assert not form._send.isEnabled()

    form._document._path.setText(str(document))
    form._document.path_changed.emit(str(document))
    form._password.setText("haslo123")
    assert form._send.isEnabled()

    window.open_group(_group_id(data, "Projekt kryptografia"), GroupPage.NEW_SIGNATURE)
    assert form._share.text() == "Laptop"
    assert form._password.text() == form._document.path() == ""
    assert not form._send.isEnabled()


def test_member_panel_divides_members_by_presence(window, data):
    window.open_group(_group_id(data, "Projekt kryptografia"))

    texts = [label.text() for label in window._members.findChildren(QLabel)]
    assert "Online: 3" in texts
    assert "Offline: 1" in texts
    assert "michal (Ty)" in texts
    assert "Udział zapisany, założyciel" in texts


def test_new_group_dialog_limits_the_threshold_to_members(qt_app, data):
    dialog = NewGroupDialog(SESSION, data.users)
    invitees = dialog._invitees
    assert [invitees.item(row).text() for row in range(invitees.count())] == [
        "maciej (online)", "piotr (online)", "mateusz (offline)"
    ]
    assert not dialog._submit.isEnabled()

    dialog.show()
    QTest.keyClick(dialog._name, Qt.Key.Key_Return)
    assert dialog.isVisible()

    dialog._name.setText("Rada")
    for row in range(2):
        invitees.item(row).setCheckState(Qt.CheckState.Checked)

    assert dialog._submit.isEnabled()
    assert (dialog._threshold.minimum(), dialog._threshold.maximum()) == (2, 3)
    assert dialog.selected_invitee_ids() == [1, 2]
    dialog.deleteLater()


def test_rail_opens_new_group_dialog_and_sidebar_logs_out(window):
    window._rail.new_group_requested.emit()
    dialog = window.findChild(NewGroupDialog)
    assert dialog.isVisible()
    dialog.reject()

    logged_out = []
    window.logout_requested.connect(lambda: logged_out.append(True))
    window._sidebar.user_panel.logout_requested.emit()
    assert logged_out == [True]


@pytest.mark.parametrize(("name", "expected"), [
    ("Zarząd", "Za"), ("Projekt kryptografia", "PK"), ("dział IT", "DI"), ("x", "X"),
])
def test_group_initials(name, expected):
    assert initials(name) == expected


def test_reloading_data_replaces_the_groups_on_the_rail(qt_app, window, data):
    window.load_data(data)
    qt_app.processEvents()

    buttons = [
        button.toolTip()
        for button in window._rail.findChildren(QPushButton)
        if button.isVisible()
    ]
    assert sorted(buttons) == sorted(
        ["Skrzynka", "Nowa grupa", *(group.name for group in data.groups)]
    )
