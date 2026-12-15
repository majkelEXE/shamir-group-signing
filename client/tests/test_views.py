"""Signature verification, choosing files, history filters and the share meter."""

import pytest
from PySide6.QtCore import QMimeData, QPointF, Qt, QUrl
from PySide6.QtGui import QDropEvent

from client.app.core.session import Session
from client.app.gui.demo_data import build_demo_data
from client.app.gui.views.history import HistoryView
from client.app.gui.views.request_row import RequestRow
from client.app.gui.views.verify import VerifyView, check_signature
from client.app.gui.widgets import DropZone, ShareMeter, ShareTile, Status
from client.app.storage.keys import export_public_key
from common.crypto.keys import generate_key_pair
from common.crypto.signatures import sign


@pytest.fixture
def signed_files(tmp_path, key_pair):
    """Paths of a document, its signature and the matching public key."""
    private_key, public_key = key_pair
    document, signature, key = (
        tmp_path / name for name in ("umowa.txt", "umowa.txt.sig", "grupa.pem")
    )
    document.write_bytes(b"umowa")
    signature.write_bytes(sign(private_key, b"umowa"))
    export_public_key(key, public_key)
    return document, signature, key


def _check(files):
    return check_signature(*(str(path) for path in files))


def test_valid_signature(signed_files):
    assert _check(signed_files).status is Status.SUCCESS


def test_changed_document_malformed_signature_and_other_key_are_invalid(signed_files, tmp_path):
    document, signature, key = signed_files
    changed = tmp_path / "zmieniona.txt"
    changed.write_bytes(b"umowA")
    malformed = tmp_path / "uszkodzony.sig"
    malformed.write_bytes(b"not DER")
    other_key = tmp_path / "inna.pem"
    export_public_key(other_key, generate_key_pair()[1])

    for files in ((changed, signature, key), (document, malformed, key),
                  (document, signature, other_key)):
        verdict = _check(files)
        assert verdict.status is Status.ERROR
        assert verdict.headline == "Podpis jest niepoprawny"


def test_wrong_key_file_and_missing_file_are_explained(signed_files, tmp_path):
    document, signature, key = signed_files

    assert _check((document, signature, document)).headline == "To nie jest klucz publiczny grupy"
    missing = _check((tmp_path / "brak.txt", signature, key))
    assert missing.headline == "Nie można odczytać pliku"
    assert "brak.txt" in missing.explanation


def test_result_disappears_after_choosing_another_file(qt_app, signed_files):
    view = VerifyView()
    for zone, path in zip(view._files, signed_files):
        assert not view._verify.isEnabled()
        zone.set_path(str(path))
    view._verify.click()
    assert view._result.headline.text() == "Podpis jest poprawny"
    assert not view._result.isHidden()

    view._document.set_path(str(signed_files[1]))
    assert view._result.isHidden()


def _drop(zone, paths):
    data = QMimeData()
    data.setUrls([QUrl.fromLocalFile(str(path)) for path in paths])
    zone.dropEvent(QDropEvent(
        QPointF(5, 5), Qt.DropAction.CopyAction, data,
        Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
    ))


def test_drop_zone_accepts_exactly_one_file(qt_app, signed_files, tmp_path):
    zone = DropZone("Dokument", "Wybierz")
    chosen = []
    zone.path_changed.connect(chosen.append)

    _drop(zone, signed_files)
    _drop(zone, [tmp_path])
    assert chosen == []

    _drop(zone, signed_files[:1])
    assert chosen == [str(signed_files[0])]
    assert zone.path() == str(signed_files[0])
    assert zone._caption.full_text() == "umowa.txt"


@pytest.mark.parametrize(("index", "documents"), [
    (1, ["regulamin.txt", "faktura_2026_11.txt", "umowa_najmu.txt"]),
    (2, ["oferta.txt", "protokol.txt"]),
    (3, ["zamowienie.txt", "aneks.txt"]),
])
def test_history_filters(qt_app, index, documents):
    data = build_demo_data(Session(user_id=0, username="michal", access_token=""))
    view = HistoryView()
    view.set_requests([*data.my_requests, *data.incoming_requests])
    view.show()
    view._filters.button(index).click()
    qt_app.processEvents()

    rows = [row for row in view.findChildren(RequestRow) if row.isVisible()]
    assert [row.accessibleName() for row in sorted(rows, key=lambda row: row.y())] == documents
    view.close()


def test_share_meter_moves_tiles_to_next_rows(qt_app):
    meter = ShareMeter(tile_size=58)
    meter.set_tiles([ShareTile(done=True, username="maciej"), ShareTile(done=False)])
    assert meter.heightForWidth(400) == 58
    assert meter.accessibleName() == "Udziały: 1 z 2"

    meter.set_tiles([ShareTile(done=False)] * 22)
    assert meter.heightForWidth(400) > 2 * 34
