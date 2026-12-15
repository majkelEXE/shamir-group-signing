"""Validation of the dialogs for groups, share passwords and rejections."""

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QDialog

from client.app.core.session import Session
from client.app.gui.demo_data import build_demo_data
from client.app.gui.dialogs.approve_request import ApproveRequestDialog
from client.app.gui.dialogs.new_group import NewGroupDialog
from client.app.gui.dialogs.reject_request import RejectRequestDialog
from client.app.gui.dialogs.save_share import SaveShareDialog

SESSION = Session(user_id=0, username="michal", access_token="")


@pytest.fixture
def data(qt_app):
    return build_demo_data(SESSION)


def _is_accepted(dialog):
    return dialog.result() == QDialog.DialogCode.Accepted


def test_approval_needs_a_password(data):
    dialog = ApproveRequestDialog(data.incoming_requests[0], data.shares[0])
    dialog.submit_button.click()
    assert dialog._error.text() == "Podaj hasło udziału."
    assert not _is_accepted(dialog)

    dialog._password.setText("haslo")
    assert dialog._error.isHidden()
    dialog.submit_button.click()
    assert _is_accepted(dialog)
    assert dialog.password() == "haslo"


@pytest.mark.parametrize(("text", "reason"), [("  Zła kwota \n", "Zła kwota"), ("  ", None)])
def test_rejection_reason_is_optional(data, text, reason):
    dialog = RejectRequestDialog(data.incoming_requests[0])
    dialog._reason.setPlainText(text)
    dialog.submit_button.click()

    assert _is_accepted(dialog)
    assert dialog.reason() == reason


def test_rejection_reason_has_a_limit(data):
    dialog = RejectRequestDialog(data.incoming_requests[0])
    dialog._reason.setPlainText("x" * 501)
    dialog.submit_button.click()

    assert not _is_accepted(dialog)
    assert "500" in dialog._error.text()


@pytest.mark.parametrize(("label", "password", "repeated", "error"), [
    ("Laptop", "krótkie", "krótkie", "Hasło musi mieć co najmniej 8 znaków."),
    ("Laptop", "długie hasło", "inne hasło", "Hasła się różnią."),
    (" ", "długie hasło", "długie hasło", "Podaj nazwę udziału."),
    ("Laptop", "długie hasło", "długie hasło", ""),
])
def test_share_password_is_checked(data, label, password, repeated, error):
    dialog = SaveShareDialog(data.groups[4])
    dialog._label.setText(label)
    dialog._password.setText(password)
    dialog._repeated.setText(repeated)
    dialog.submit_button.click()

    assert _is_accepted(dialog) is (error == "")
    assert dialog._error.text() == error


def test_new_group_limits_the_threshold_to_members(data):
    dialog = NewGroupDialog(SESSION, data.users)
    assert [button.accessibleName() for button in dialog._invitees] == [
        "maciej", "piotr", "mateusz"
    ]
    assert not dialog.submit_button.isEnabled()
    assert not dialog._increase.isEnabled()

    dialog._name.setText(" Rada ")
    for button in dialog._invitees[:2]:
        button.click()
    dialog._increase.click()
    assert dialog.submit_button.isEnabled()
    assert (dialog.name(), dialog.threshold(), dialog.invitee_ids()) == ("Rada", 3, [1, 2])
    assert not dialog._increase.isEnabled()

    dialog._invitees[0].click()
    assert (dialog.threshold(), dialog.invitee_ids()) == (2, [2])


def test_enter_in_an_incomplete_form_keeps_the_dialog_open(data):
    dialog = NewGroupDialog(SESSION, data.users)
    dialog.show()
    QTest.keyClick(dialog._name, Qt.Key.Key_Return)

    assert dialog.isVisible()
    assert dialog.invitee_ids() == []
    dialog.close()
