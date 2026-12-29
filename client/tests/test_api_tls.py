"""Integration and unit tests for the HTTPS ApiClient and WSS NotificationClient."""

import base64
import hashlib
import json
import os
import socket
import threading
import time
from datetime import datetime, timezone

import pytest
import uvicorn

from client.app.api.rest import ApiClient, ApiError
from client.app.api.ws import NotificationClient
from client.app.core.session import Session
from client.app.gui.demo_data import build_demo_data
from client.app.models import (
    Decision,
    GroupStatus,
    Notification,
    NotificationType,
    SignRequestRole,
    SignRequestStatus,
)
from common.crypto.keys import SSS_FIELD, generate_key_pair, private_key_to_value, public_key_to_fingerprint
from common.crypto.sss import Share, split_secret
from server.generate_cert import CERT_FILENAME, KEY_FILENAME, generate


def _wait_until(qt_app, condition, timeout: float = 5.0) -> bool:
    """Pump Qt events until condition() returns True or the timeout expires."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        qt_app.processEvents()
        if condition():
            return True
        time.sleep(0.02)
    qt_app.processEvents()
    return bool(condition())


@pytest.fixture(scope="module")
def https_server(tmp_path_factory):
    """Run the FastAPI server with a generated TLS certificate in a background thread."""
    db_dir = tmp_path_factory.mktemp("client_api_db")
    os.environ.setdefault("SSS_DATABASE_PATH", str(db_dir / "test.db"))
    os.environ.setdefault("SSS_JWT_SECRET", "test-jwt-secret-of-at-least-32-characters")
    os.environ.setdefault("SSS_SEED_PASSWORD", "test-seed-password")

    from server.app.core.config import settings
    from server.app.main import app

    cert_dir = tmp_path_factory.mktemp("client_api_certs")
    generate(cert_dir, [])

    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]

    config = uvicorn.Config(
        app,
        host="127.0.0.1",
        port=port,
        ssl_certfile=cert_dir / CERT_FILENAME,
        ssl_keyfile=cert_dir / KEY_FILENAME,
        log_level="warning",
    )
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    deadline = time.monotonic() + 10.0
    while not server.started:
        if time.monotonic() > deadline:
            raise RuntimeError("HTTPS server did not start")
        time.sleep(0.05)

    yield f"127.0.0.1:{port}", cert_dir / CERT_FILENAME, settings.seed_password

    server.should_exit = True
    thread.join(timeout=10)


def test_api_client_connects_with_pinned_certificate_and_runs_group_and_share_flow(
    https_server, qt_app
):
    address, cert_path, seed_password = https_server

    piotr = ApiClient(address, certificate_path=cert_path)
    maciej = ApiClient(address, certificate_path=cert_path)

    piotr_token = piotr.login("piotr", seed_password)
    maciej_token = maciej.login("maciej", seed_password)
    assert piotr.access_token == piotr_token
    assert maciej.access_token == maciej_token

    me = piotr.me()
    assert me.username == "piotr"

    users = piotr.list_users()
    users_by_name = {}
    for user in users:
        users_by_name[user.username] = user
    assert "maciej" in users_by_name

    group = piotr.create_group("TLS Client Group", 2, [users_by_name["maciej"].id])
    assert group.name == "TLS Client Group"
    assert group.status is GroupStatus.PROPOSED

    listed = piotr.list_groups()
    assert any(item.id == group.id for item in listed)

    maciej.accept_invitation(group.id)
    assert piotr.get_group(group.id).status is GroupStatus.READY

    piotr_ws = NotificationClient(certificate_path=cert_path)
    maciej_ws = NotificationClient(certificate_path=cert_path)
    piotr_connected = []
    maciej_connected = []
    piotr_events: list[Notification] = []
    maciej_events: list[Notification] = []

    piotr_ws.connected.connect(lambda: piotr_connected.append(True))
    maciej_ws.connected.connect(lambda: maciej_connected.append(True))
    piotr_ws.notification_received.connect(piotr_events.append)
    maciej_ws.notification_received.connect(maciej_events.append)

    try:
        piotr_ws.open(address, piotr_token)
        maciej_ws.open(address, maciej_token)
        assert _wait_until(qt_app, lambda: len(piotr_connected) == 1 and len(maciej_connected) == 1)

        piotr.generate_key(group.id)

        assert _wait_until(
            qt_app,
            lambda: any(e.type is NotificationType.SHARE_READY and e.group_id == group.id for e in piotr_events)
            and any(e.type is NotificationType.SHARE_READY and e.group_id == group.id for e in maciej_events),
        )

        piotr_share = piotr.get_my_share(group.id)
        maciej_share = maciej.get_my_share(group.id)
        assert isinstance(piotr_share, Share)
        assert isinstance(maciej_share, Share)
        assert piotr_share.key_id == maciej_share.key_id
        assert piotr_share.x != maciej_share.x

        piotr.acknowledge_share(group.id)
        maciej.acknowledge_share(group.id)

        assert _wait_until(
            qt_app,
            lambda: any(e.type is NotificationType.GROUP_ACTIVE and e.group_id == group.id for e in piotr_events)
            and any(e.type is NotificationType.GROUP_ACTIVE and e.group_id == group.id for e in maciej_events),
        )
    finally:
        piotr_ws.close()
        maciej_ws.close()
        _wait_until(qt_app, lambda: False, timeout=0.1)

    active_group = piotr.get_group(group.id)
    assert active_group.status is GroupStatus.ACTIVE
    assert active_group.key_id == piotr_share.key_id
    assert piotr.list_sign_requests(SignRequestRole.INCOMING) == []


def test_api_client_rejects_wrong_or_missing_certificate(https_server, tmp_path):
    address, _cert_path, seed_password = https_server

    other_cert_dir = tmp_path / "other_certs"
    other_cert_dir.mkdir()
    generate(other_cert_dir, [])

    wrong_cert_client = ApiClient(address, certificate_path=other_cert_dir / CERT_FILENAME)
    with pytest.raises(ApiError) as wrong_exc:
        wrong_cert_client.login("piotr", seed_password)
    assert wrong_exc.value.status_code is None

    missing_cert_client = ApiClient(address, certificate_path=tmp_path / "does-not-exist.crt")
    with pytest.raises(ApiError) as missing_exc:
        missing_cert_client.login("piotr", seed_password)
    assert missing_exc.value.status_code is None


def test_api_client_maps_http_errors_to_api_error_with_status_code(https_server):
    address, cert_path, seed_password = https_server
    client = ApiClient(address, certificate_path=cert_path)

    with pytest.raises(ApiError) as bad_login:
        client.login("piotr", "wrong-password")
    assert bad_login.value.status_code == 401

    with pytest.raises(ApiError) as unauthenticated:
        client.me()
    assert unauthenticated.value.status_code == 401

    client.login("piotr", seed_password)
    with pytest.raises(ApiError) as missing_group:
        client.get_group(999999)
    assert missing_group.value.status_code == 404


def test_api_client_signing_request_serialization_and_parsing(monkeypatch):
    private_key, public_key = generate_key_pair()
    key_id = public_key_to_fingerprint(public_key)
    shares = split_secret(private_key_to_value(private_key), 2, 2, SSS_FIELD, key_id)

    document = b"Document bytes\x00\xff"
    signature_bytes = bytes.fromhex("3006020101020102")
    created_at = datetime(2026, 12, 30, 12, 0, tzinfo=timezone.utc).isoformat()
    recorded_calls = []

    def fake_request(method, path, body=None, authenticated=True):
        recorded_calls.append((method, path, body, authenticated))
        if method == "POST" and path == "/sign-requests":
            return json.dumps(
                {
                    "id": 7,
                    "group_id": body["group_id"],
                    "group_name": "Board",
                    "initiator_id": 1,
                    "initiator_username": "piotr",
                    "doc_name": body["doc_name"],
                    "doc_sha256": body["doc_sha256"],
                    "status": "pending",
                    "threshold": 2,
                    "approvals": 1,
                    "rejections": 0,
                    "my_decision": "approved",
                    "created_at": created_at,
                    "doc_content": body["doc_content"],
                    "responses": [
                        {
                            "user_id": 1,
                            "username": "piotr",
                            "decision": "approved",
                            "reason": None,
                            "created_at": created_at,
                        }
                    ],
                }
            ).encode("utf-8")
        if method == "GET" and path == "/sign-requests?role=mine":
            return json.dumps(
                [
                    {
                        "id": 7,
                        "group_id": 3,
                        "group_name": "Board",
                        "initiator_id": 1,
                        "initiator_username": "piotr",
                        "doc_name": "contract.pdf",
                        "doc_sha256": hashlib.sha256(document).hexdigest(),
                        "status": "pending",
                        "threshold": 2,
                        "approvals": 1,
                        "rejections": 0,
                        "my_decision": "approved",
                        "created_at": created_at,
                    }
                ]
            ).encode("utf-8")
        if method == "GET" and path == "/sign-requests/7/signature":
            return json.dumps(
                {
                    "request_id": 7,
                    "signature": base64.b64encode(signature_bytes).decode("ascii"),
                }
            ).encode("utf-8")
        return b""

    client = ApiClient("127.0.0.1:8000", access_token="fake-token")
    monkeypatch.setattr(client, "_request", fake_request)

    detail = client.create_sign_request(3, "contract.pdf", document, shares[0])
    assert detail.id == 7
    assert detail.status is SignRequestStatus.PENDING
    assert detail.my_decision is Decision.APPROVED
    assert detail.doc_content == document
    assert detail.doc_sha256 == hashlib.sha256(document).hexdigest()
    assert recorded_calls[0][2]["share"]["key_id"] == key_id

    summaries = client.list_sign_requests(SignRequestRole.MINE)
    assert len(summaries) == 1
    assert summaries[0].my_decision is Decision.APPROVED

    client.approve(7, shares[1])
    assert recorded_calls[2][0] == "POST"
    assert recorded_calls[2][1] == "/sign-requests/7/approve"
    assert recorded_calls[2][2]["share"]["x"] == format(shares[1].x, "x")

    client.reject(7, "Wrong amount")
    assert recorded_calls[3][1] == "/sign-requests/7/reject"
    assert recorded_calls[3][2] == {"reason": "Wrong amount"}

    client.cancel(7)
    assert recorded_calls[4][1] == "/sign-requests/7/cancel"

    downloaded = client.get_signature(7)
    assert downloaded == signature_bytes


def test_notification_client_receives_events_over_wss_with_pinned_certificate(
    https_server, qt_app
):
    address, cert_path, seed_password = https_server

    piotr = ApiClient(address, certificate_path=cert_path)
    maciej = ApiClient(address, certificate_path=cert_path)
    piotr.login("piotr", seed_password)
    maciej_token = maciej.login("maciej", seed_password)
    maciej_id = maciej.me().id

    ws_client = NotificationClient(certificate_path=cert_path)
    connected = []
    disconnected = []
    received: list[Notification] = []

    ws_client.connected.connect(lambda: connected.append(True))
    ws_client.disconnected.connect(lambda: disconnected.append(True))
    ws_client.notification_received.connect(received.append)

    ws_client.open(address, maciej_token)
    assert _wait_until(qt_app, lambda: len(connected) == 1)

    group = piotr.create_group("WSS Notify Group", 2, [maciej_id])
    assert _wait_until(
        qt_app,
        lambda: any(
            item.type is NotificationType.GROUP_INVITATION and item.group_id == group.id
            for item in received
        ),
    )

    ws_client.close()
    assert _wait_until(qt_app, lambda: len(disconnected) == 1)


def test_notification_client_rejects_wrong_certificate_and_invalid_token(
    https_server, qt_app, tmp_path
):
    address, cert_path, seed_password = https_server
    maciej = ApiClient(address, certificate_path=cert_path)
    maciej_token = maciej.login("maciej", seed_password)

    other_cert_dir = tmp_path / "other_ws_certs"
    other_cert_dir.mkdir()
    generate(other_cert_dir, [])

    wrong_cert_ws = NotificationClient(certificate_path=other_cert_dir / CERT_FILENAME)
    wrong_connected = []
    wrong_cert_ws.connected.connect(lambda: wrong_connected.append(True))
    wrong_cert_ws.open(address, maciej_token)
    _wait_until(qt_app, lambda: len(wrong_connected) > 0, timeout=0.5)
    assert wrong_connected == []
    wrong_cert_ws.close()

    bad_token_ws = NotificationClient(certificate_path=cert_path)
    bad_connected = []
    bad_disconnected = []
    bad_token_ws.connected.connect(lambda: bad_connected.append(True))
    bad_token_ws.disconnected.connect(lambda: bad_disconnected.append(True))
    bad_token_ws.open(address, "invalid.jwt.token")
    assert _wait_until(qt_app, lambda: len(bad_disconnected) == 1, timeout=2.0)
    assert bad_connected == []


def test_demo_data_builds_with_my_decision():
    data = build_demo_data(Session(user_id=99, username="piotr", access_token="demo"))
    assert len(data.incoming_requests) > 0
    assert len(data.my_requests) > 0
    for request in data.my_requests:
        assert request.my_decision is Decision.APPROVED
