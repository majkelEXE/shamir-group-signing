"""Startup, seed data and responses of every planned endpoint."""

from datetime import UTC, datetime, timedelta

import jwt
import pytest
from sqlalchemy import inspect, select
from starlette.websockets import WebSocketDisconnect

from server.app.core.config import settings
from server.app.core.database import SessionLocal, engine
from server.app.models import User
from server.app.core.seed import SEED_USERNAMES
from server.app.services.notifications import hub

PROTECTED_ENDPOINTS = [
    ("GET", "/me"),
    ("GET", "/users"),
    ("POST", "/groups"),
    ("GET", "/groups"),
    ("GET", "/groups/1"),
    ("POST", "/groups/1/accept"),
    ("POST", "/groups/1/decline"),
    ("POST", "/groups/1/generate"),
    ("GET", "/groups/1/my-share"),
    ("POST", "/groups/1/shares/ack"),
    ("POST", "/sign-requests"),
    ("GET", "/sign-requests?role=incoming"),
    ("GET", "/sign-requests/1"),
    ("POST", "/sign-requests/1/approve"),
    ("POST", "/sign-requests/1/reject"),
    ("POST", "/sign-requests/1/cancel"),
    ("GET", "/sign-requests/1/signature"),
]

IMPLEMENTED_ENDPOINTS = {
    ("GET", "/me"),
    ("GET", "/users"),
    ("POST", "/groups"),
    ("GET", "/groups"),
    ("GET", "/groups/1"),
    ("POST", "/groups/1/accept"),
    ("POST", "/groups/1/decline"),
    ("POST", "/groups/1/generate"),
    ("GET", "/groups/1/my-share"),
    ("POST", "/groups/1/shares/ack"),
    ("GET", "/sign-requests?role=incoming"),
    ("GET", "/sign-requests/1"),
    ("POST", "/sign-requests/1/reject"),
    ("POST", "/sign-requests/1/cancel"),
    ("GET", "/sign-requests/1/signature"),
}

PLACEHOLDER_ENDPOINTS = [
    endpoint for endpoint in PROTECTED_ENDPOINTS if endpoint not in IMPLEMENTED_ENDPOINTS
]

SHARE = {
    "format": "sss-share",
    "version": 1,
    "curve": "secp256r1",
    "x": "1",
    "y": "8",
    "threshold": 2,
    "field": "ffffffff00000000ffffffffffffffffbce6faada7179e84f3b9cac2fc632551",
    "key_id": "0" * 64,
}

REQUEST_BODIES = {
    ("POST", "/sign-requests"): {
        "group_id": 1,
        "doc_name": "umowa.txt",
        "doc_sha256": "0" * 64,
        "doc_content": "dW1vd2E=",
        "share": SHARE,
    },
    ("POST", "/sign-requests/1/approve"): {"share": SHARE},
}


def _template(path: str) -> str:
    path = path.split("?")[0]
    return path.replace("/groups/1", "/groups/{group_id}").replace(
        "/sign-requests/1", "/sign-requests/{request_id}"
    )


def test_health(client):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_tables_are_created(client):
    assert set(inspect(engine).get_table_names()) == {
        "users",
        "groups",
        "group_members",
        "sign_requests",
        "sign_responses",
    }


def test_predefined_accounts_are_seeded(client):
    with SessionLocal() as db:
        usernames = db.scalars(select(User.username)).all()

    assert sorted(usernames) == sorted(SEED_USERNAMES)


def test_api_matches_the_planned_endpoints(client):
    paths = client.get("/openapi.json").json()["paths"]
    actual = {
        (method.upper(), path)
        for path, operations in paths.items()
        for method in operations
        if path != "/health"
    }
    planned = {(method, _template(path)) for method, path in PROTECTED_ENDPOINTS}
    planned.add(("POST", "/auth/login"))

    assert actual == planned


@pytest.mark.parametrize(("method", "path"), PROTECTED_ENDPOINTS)
def test_protected_endpoint_requires_token(client, method, path):
    assert client.request(method, path).status_code == 401


@pytest.mark.parametrize(("method", "path"), PLACEHOLDER_ENDPOINTS)
def test_endpoint_is_a_placeholder(client, auth_header, method, path):
    body = REQUEST_BODIES.get((method, path))
    response = client.request(method, path, headers=auth_header, json=body)

    assert response.status_code == 501


@pytest.mark.parametrize(
    "change",
    [
        {"curve": "secp384r1"}, {"curve": "secp521r1"}, {"curve": "secp256k1"},
        {"x": "1" * 65}, {"y": "1" * 65}, {"field": "f" * 65},
    ],
)
def test_share_outside_p256_is_rejected(client, auth_header, change):
    response = client.post(
        "/sign-requests/1/approve", headers=auth_header, json={"share": SHARE | change}
    )

    assert response.status_code == 422


def test_websocket_rejects_missing_or_expired_token(client):
    with pytest.raises(WebSocketDisconnect) as missing:
        with client.websocket_connect("/ws"):
            pass
    assert missing.value.code == 1008

    now = datetime.now(UTC)
    expired_token = jwt.encode(
        {"sub": "1", "iat": now - timedelta(minutes=10), "exp": now - timedelta(minutes=1)},
        settings.jwt_secret,
        algorithm=settings.jwt_algorithm,
    )
    with pytest.raises(WebSocketDisconnect) as expired:
        with client.websocket_connect("/ws", headers={"Authorization": f"Bearer {expired_token}"}):
            pass
    assert expired.value.code == 1008


def test_websocket_presence_and_event_delivery(client, headers_for):
    users = {u["username"]: u["id"] for u in client.get("/users", headers=headers_for("piotr")).json()}
    maciej_id = users["maciej"]

    assert hub.is_online(maciej_id) is False

    with client.websocket_connect("/ws", headers=headers_for("maciej")) as websocket:
        assert hub.is_online(maciej_id) is True

        response = client.post(
            "/groups",
            headers=headers_for("piotr"),
            json={"name": "Grupa WS Test", "threshold": 2, "invitee_ids": [maciej_id]},
        )
        assert response.status_code == 201
        group_id = response.json()["id"]

        event = websocket.receive_json()
        assert event["type"] == "group_invitation"
        assert event["group_id"] == group_id

    assert hub.is_online(maciej_id) is False
