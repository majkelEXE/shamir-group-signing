"""Navigation and the actions offered in every state of a group or a signing request."""

import dataclasses as dc

import pytest
from PySide6.QtCore import QEvent
from PySide6.QtWidgets import QLabel, QPushButton

from client.app.core.session import Session
from client.app.gui.demo_data import build_demo_data
from client.app.gui.dialogs.approve_request import ApproveRequestDialog
from client.app.gui.dialogs.new_group import NewGroupDialog
from client.app.gui.dialogs.reject_request import RejectRequestDialog
from client.app.gui.dialogs.save_share import SaveShareDialog
from client.app.gui.shell.group_rail import initials
from client.app.gui.views.request_row import RequestCard
from client.app.gui.widgets.toast import Toast
from client.app.gui.windows.main_window import GroupPage, HomePage, MainWindow
from client.app.models import Decision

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
    """Map the buttons with a text to whether they can be used."""
    return {
        button.text(): button.isEnabled()
        for button in view.findChildren(QPushButton)
        if button.isVisible() and button.text()
    }


def _visible_texts(view):
    return [label.text() for label in view.findChildren(QLabel) if label.isVisible()]


@pytest.mark.parametrize(("page", "title"), [
    (HomePage.REQUESTS, "Prośby do mnie"),
    (HomePage.INVITATIONS, "Zaproszenia"),
    (HomePage.HISTORY, "Historia"),
    (HomePage.SHARES, "Moje udziały"),
    (HomePage.VERIFY, "Weryfikacja podpisu"),
])
def test_sidebar_opens_inbox_pages(window, page, title):
    window._sidebar._buttons[page].click()

    assert window._title.full_text() == title
    assert window._pages.currentWidget() is window._page_widgets[page]
    assert window._sidebar._buttons[page].isChecked()
    assert window._rail._home.button.isChecked()
    assert window._side_panel.isHidden()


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
     {"Nowy podpis": True, "Eksportuj klucz publiczny…": True}),
    ("Księgowość", ["Przegląd"], [], {"Przyjmij zaproszenie": True, "Odrzuć": True}),
    ("Dział IT", ["Przegląd"], [], {"Generuj klucz": False}),
    ("Audyt", ["Przegląd"], [], {"Zapisz mój udział": True}),
    ("Kadry", ["Przegląd"], [], {"Generuj klucz ponownie": True}),
])
def test_rail_opens_group(qt_app, window, data, name, pages, requests, buttons):
    window._rail._group_slots[_group_id(data, name)].button.click()
    qt_app.processEvents()

    assert window._sidebar._title.full_text() == name
    assert window._title.full_text() == "Przegląd"
    assert _sidebar_texts(window) == [*pages, *requests]
    assert _visible_buttons(window._group_overview) == buttons
    assert window._members.isVisible()


def test_key_waits_until_every_member_is_online(qt_app, window, data):
    window.open_group(_group_id(data, "Dział IT"))
    qt_app.processEvents()

    texts = _visible_texts(window._group_overview)
    assert "Wszyscy muszą być online. Brakuje: mateusz." in texts


def test_inbox_request_opens_inside_its_group(window, data):
    cards = [card for card in window._incoming_requests.findChildren(RequestCard)]
    assert [card.accessibleName() for card in cards] == ["umowa_najmu.txt", "faktura_2026_11.txt"]
    cards[0].click()

    request_id = _request_id(data, "umowa_najmu.txt")
    assert window._title.full_text() == "umowa_najmu.txt"
    assert window._sidebar._title.full_text() == "Zarząd"
    assert window._sidebar._buttons[request_id].isChecked()
    assert window._rail._group_slots[_group_id(data, "Zarząd")].button.isChecked()


@pytest.mark.parametrize(("doc_name", "buttons"), [
    ("umowa_najmu.txt", {"Zatwierdź": True, "Odrzuć": True}),
    ("faktura_2026_11.txt", {"Zatwierdź": False, "Odrzuć": True}),
    ("regulamin.txt", {"Anuluj prośbę": True}),
    ("protokol.txt", {"Zapisz podpis…": True}),
    ("oferta.txt", {"Zapisz podpis…": True}),
    ("aneks.txt", {}),
    ("zamowienie.txt", {}),
])
def test_request_offers_only_possible_actions(qt_app, window, data, doc_name, buttons):
    window.open_request(_request_id(data, doc_name))
    qt_app.processEvents()

    assert _visible_buttons(window._request_panel) == buttons


def test_answered_request_no_longer_waits_for_the_user(qt_app, window, data):
    request = data.incoming_requests[0]
    mine = dc.replace(data.my_requests[0].responses[0], decision=Decision.APPROVED)
    answered = dc.replace(request, threshold=3, responses=(*request.responses, mine))
    window.load_data(dc.replace(data, incoming_requests=(answered, *data.incoming_requests[1:])))

    window.open_request(request.id)
    qt_app.processEvents()

    assert _visible_buttons(window._request_panel) == {}
    assert window._rail._group_slots[request.group_id].badge_text() == ""


def test_request_cannot_be_approved_without_a_local_share(qt_app, window, data):
    window.load_data(dc.replace(data, shares=()))
    window.open_request(_request_id(data, "umowa_najmu.txt"))
    qt_app.processEvents()

    assert _visible_buttons(window._request_panel) == {"Zatwierdź": False, "Odrzuć": True}
    assert "Na tym komputerze nie ma pliku Twojego udziału." in _visible_texts(
        window._request_panel
    )


@pytest.mark.parametrize(("doc_name", "expected"), [
    ("umowa_najmu.txt", ["Prośba wysłana, udział dodany.", "Bez odpowiedzi: michal, piotr"]),
    ("oferta.txt", ["Dokument zatwierdzony, udział dodany.",
                    "Zebrano próg. Serwer złożył klucz i podpisał dokument."]),
    ("zamowienie.txt", ["Prośba odrzucona. Zła specyfikacja",
                        "Prośba odrzucona. Bez podanego powodu.",
                        "Progu nie da się już osiągnąć."]),
    ("aneks.txt", ["Prośba została anulowana."]),
])
def test_request_shows_document_and_course_of_decisions(
    qt_app, window, data, doc_name, expected
):
    window.open_request(_request_id(data, doc_name))
    qt_app.processEvents()

    view = window._request_details
    assert view._preview.toPlainText()
    assert set(expected) <= set(_visible_texts(view))


def test_new_signature_uses_the_share_of_the_group_and_forgets_the_password(
    window, data, tmp_path
):
    document = tmp_path / "umowa.txt"
    document.write_text("umowa")
    window.open_group(_group_id(data, "Zarząd"), GroupPage.NEW_SIGNATURE)
    form = window._new_signature
    assert form._share.text().startswith("Komputer domowy")
    assert not form._send.isEnabled()

    form._document.set_path(str(document))
    form._password.setText("haslo123")
    assert form._send.isEnabled()
    form._document.set_path(str(tmp_path / "missing.txt"))
    assert not form._send.isEnabled()

    window.open_group(_group_id(data, "Projekt kryptografia"), GroupPage.NEW_SIGNATURE)
    assert form._share.text().startswith("Laptop")
    assert form._password.text() == form._document.path() == ""
    assert not form._send.isEnabled()


def test_member_panel_divides_members_by_presence(window, data):
    window.open_group(_group_id(data, "Projekt kryptografia"))

    texts = [label.accessibleName() or label.text()
             for label in window._members.findChildren(QLabel)]
    assert "Online: 3" in texts
    assert "Offline: 1" in texts
    assert "michal (Ty)" in texts
    assert "Udział zapisany, założyciel" in texts


@pytest.mark.parametrize(("place", "button", "dialog_class"), [
    (("request", "umowa_najmu.txt"), "Zatwierdź", ApproveRequestDialog),
    (("request", "umowa_najmu.txt"), "Odrzuć", RejectRequestDialog),
    (("group", "Audyt"), "Zapisz mój udział", SaveShareDialog),
])
def test_actions_open_dialogs(qt_app, window, data, place, button, dialog_class):
    kind, name = place
    if kind == "request":
        window.open_request(_request_id(data, name))
    else:
        window.open_group(_group_id(data, name))
    qt_app.processEvents()
    next(b for b in window.findChildren(QPushButton)
         if b.isVisible() and b.text() == button).click()

    dialog = window.findChild(dialog_class)
    assert dialog.isVisible()
    dialog.accept()
    assert [toast.text() for toast in window.findChildren(Toast)] == [
        "Jeszcze niezaimplementowane."
    ]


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
