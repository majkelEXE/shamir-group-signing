"""Group proposals, invitations, key generation and their notifications."""

import itertools
import time

import pytest
from cryptography.hazmat.primitives.serialization import load_pem_public_key

from common.crypto.keys import int_to_private_key, validate_private_key
from common.crypto.serialization import deserialize_share
from common.crypto.sss import reconstruct_secret
from server.app.core.config import settings
from server.app.core.database import SessionLocal
from server.app.main import _fail_interrupted_key_generations
from server.app.services.notifications import hub
from server.app.services.share_store import store

_names = itertools.count(1)


@pytest.fixture(scope="module")
def ids(client, headers_for):
    users = client.get("/users", headers=headers_for("piotr")).json()
    return {user["username"]: user["id"] for user in users}


@pytest.fixture
def events(monkeypatch):
    sent = []

    async def record(user_ids, event):
        sent.append((event.type.value, sorted(user_ids), event.group_id))

    monkeypatch.setattr(hub, "notify", record)
    return sent


@pytest.fixture
def propose(client, headers_for, ids):
    def create(creator, invitees, threshold=2, name=None):
        body = {
            "name": name or f"Grupa {next(_names)}",
            "threshold": threshold,
            "invitee_ids": [ids[username] for username in invitees],
        }
        return client.post("/groups", headers=headers_for(creator), json=body)

    return create


def _group(client, headers_for, username, group_id):
    return client.get(f"/groups/{group_id}", headers=headers_for(username))


def test_users_lists_every_account(client, auth_header):
    users = client.get("/users", headers=auth_header).json()

    assert [user["username"] for user in users] == ["maciej", "mateusz", "michal", "piotr"]
    assert all(user["online"] is False for user in users)


def test_proposal_accepts_proposer_and_invites_the_others(propose, ids, events):
    response = propose("piotr", ["maciej", "michal"], threshold=3)

    assert response.status_code == 201
    group = response.json()
    assert group["status"] == "proposed"
    assert group["threshold"] == 3
    assert group["member_count"] == 3
    assert group["created_by"] == ids["piotr"]
    assert group["created_by_username"] == "piotr"
    assert group["my_invitation_status"] == "accepted"
    assert group["key_id"] is None
    assert {m["username"]: m["invitation_status"] for m in group["members"]} == {
        "maciej": "pending",
        "michal": "pending",
        "piotr": "accepted",
    }
    assert events == [
        ("group_invitation", sorted([ids["maciej"], ids["michal"]]), group["id"])
    ]


@pytest.mark.parametrize(
    ("invitees", "threshold"),
    [
        (["maciej"], 3),
        (["maciej", "maciej"], 2),
        (["piotr", "maciej"], 2),
    ],
    ids=["threshold above members", "duplicate invitee", "proposer invited"],
)
def test_proposal_rejects_invalid_members(propose, invitees, threshold):
    assert propose("piotr", invitees, threshold).status_code == 422


def test_proposal_rejects_unknown_invitee(client, auth_header):
    body = {"name": "Nieznani", "threshold": 2, "invitee_ids": [999999]}

    assert client.post("/groups", headers=auth_header, json=body).status_code == 422


def test_proposal_rejects_taken_name(propose):
    assert propose("piotr", ["maciej"], name="Zarząd").status_code == 201
    response = propose("mateusz", ["michal"], name="Zarząd")

    assert response.status_code == 409


def test_invitee_sees_pending_invitation(client, headers_for, propose):
    group_id = propose("piotr", ["maciej"]).json()["id"]

    groups = client.get("/groups", headers=headers_for("maciej")).json()
    invited = next(group for group in groups if group["id"] == group_id)

    assert invited["my_invitation_status"] == "pending"
    assert invited["created_by_username"] == "piotr"


def test_outsider_cannot_see_group(client, headers_for, propose):
    group_id = propose("piotr", ["maciej"]).json()["id"]

    assert _group(client, headers_for, "mateusz", group_id).status_code == 404
    assert _group(client, headers_for, "mateusz", 999999).status_code == 404
    groups = client.get("/groups", headers=headers_for("mateusz")).json()
    assert group_id not in [group["id"] for group in groups]


def test_group_is_ready_after_everyone_accepts(client, headers_for, propose, ids, events):
    group_id = propose("piotr", ["maciej", "michal"]).json()["id"]
    events.clear()

    accept = f"/groups/{group_id}/accept"
    assert client.post(accept, headers=headers_for("maciej")).status_code == 204
    assert _group(client, headers_for, "piotr", group_id).json()["status"] == "proposed"
    assert events == []

    assert client.post(accept, headers=headers_for("michal")).status_code == 204
    group = _group(client, headers_for, "piotr", group_id).json()
    assert group["status"] == "ready"
    assert all(m["invitation_status"] == "accepted" for m in group["members"])
    assert events == [("group_ready", [ids["piotr"]], group_id)]


def test_one_decline_ends_the_proposal(client, headers_for, propose, ids, events):
    group_id = propose("piotr", ["maciej", "michal"]).json()["id"]
    events.clear()

    response = client.post(f"/groups/{group_id}/decline", headers=headers_for("maciej"))

    assert response.status_code == 204
    group = _group(client, headers_for, "michal", group_id).json()
    assert group["status"] == "declined"
    assert events == [("group_declined", sorted([ids["piotr"], ids["michal"]]), group_id)]
    late = client.post(f"/groups/{group_id}/accept", headers=headers_for("michal"))
    assert late.status_code == 409


@pytest.mark.parametrize("action", ["accept", "decline"])
def test_answered_invitation_cannot_be_answered_again(client, headers_for, propose, action):
    group_id = propose("piotr", ["maciej", "michal"]).json()["id"]
    client.post(f"/groups/{group_id}/accept", headers=headers_for("maciej"))

    for username in ("maciej", "piotr"):
        response = client.post(f"/groups/{group_id}/{action}", headers=headers_for(username))
        assert response.status_code == 409


@pytest.mark.parametrize("action", ["accept", "decline"])
def test_outsider_cannot_answer_invitation(client, headers_for, propose, action):
    group_id = propose("piotr", ["maciej"]).json()["id"]

    response = client.post(f"/groups/{group_id}/{action}", headers=headers_for("mateusz"))

    assert response.status_code == 404


def _make_ready_group(
    client, headers_for, propose, creator="piotr", invitees=("maciej", "michal"), threshold=2
):
    """Create a group and accept invitations for all invitees so it reaches status 'ready'."""
    group_id = propose(creator, list(invitees), threshold=threshold).json()["id"]
    for username in invitees:
        assert client.post(f"/groups/{group_id}/accept", headers=headers_for(username)).status_code == 204
    return group_id


def test_key_generation_full_flow_and_reconstructed_key_matches_public_key(
    client, headers_for, propose, ids, events, monkeypatch
):
    """Verify full key generation flow from ready to active and cryptographic key validity."""
    monkeypatch.setattr(hub, "is_online", lambda _user_id: True)
    group_id = _make_ready_group(client, headers_for, propose, invitees=("maciej", "michal"), threshold=2)
    events.clear()

    response = client.post(f"/groups/{group_id}/generate", headers=headers_for("piotr"))
    assert response.status_code == 202
    assert store.has_group(group_id) is True

    group = _group(client, headers_for, "piotr", group_id).json()
    assert group["status"] == "generating"
    assert group["public_key_pem"] is not None
    assert group["key_id"] is not None

    all_member_ids = sorted([ids["piotr"], ids["maciej"], ids["michal"]])
    assert events == [("share_ready", all_member_ids, group_id)]
    events.clear()

    shares = []
    for username in ("piotr", "maciej", "michal"):
        share_resp = client.get(f"/groups/{group_id}/my-share", headers=headers_for(username))
        assert share_resp.status_code == 200
        shares.append(deserialize_share(share_resp.content))

    reconstructed_scalar = reconstruct_secret(shares[:2])
    private_key = int_to_private_key(reconstructed_scalar)
    public_key = load_pem_public_key(group["public_key_pem"].encode())
    validate_private_key(private_key, public_key)

    for username in ("piotr", "maciej"):
        assert client.post(f"/groups/{group_id}/shares/ack", headers=headers_for(username)).status_code == 204
        assert client.get(f"/groups/{group_id}/my-share", headers=headers_for(username)).status_code == 409
        assert client.post(f"/groups/{group_id}/shares/ack", headers=headers_for(username)).status_code == 409

    assert _group(client, headers_for, "piotr", group_id).json()["status"] == "generating"
    assert events == []

    assert client.post(f"/groups/{group_id}/shares/ack", headers=headers_for("michal")).status_code == 204
    active_group = _group(client, headers_for, "piotr", group_id).json()
    assert active_group["status"] == "active"
    assert all(m["share_status"] == "saved" for m in active_group["members"])
    assert store.has_group(group_id) is False
    assert events == [("group_active", all_member_ids, group_id)]


def test_generate_and_share_endpoints_enforce_permissions_and_status(
    client, headers_for, propose, ids, monkeypatch
):
    """Verify 403, 404 and 409 checks for permissions, group status and online presence."""
    proposed_id = propose("piotr", ["maciej"]).json()["id"]
    monkeypatch.setattr(hub, "is_online", lambda _user_id: True)
    assert client.post(f"/groups/{proposed_id}/generate", headers=headers_for("piotr")).status_code == 409

    group_id = _make_ready_group(client, headers_for, propose, invitees=("maciej",))

    assert client.post(f"/groups/{group_id}/generate", headers=headers_for("mateusz")).status_code == 404
    assert client.get(f"/groups/{group_id}/my-share", headers=headers_for("mateusz")).status_code == 404
    assert client.post(f"/groups/{group_id}/shares/ack", headers=headers_for("mateusz")).status_code == 404

    assert client.post(f"/groups/{group_id}/generate", headers=headers_for("maciej")).status_code == 403

    assert client.get(f"/groups/{group_id}/my-share", headers=headers_for("piotr")).status_code == 409
    assert client.post(f"/groups/{group_id}/shares/ack", headers=headers_for("piotr")).status_code == 409

    monkeypatch.setattr(hub, "is_online", lambda user_id: user_id == ids["piotr"])
    assert client.post(f"/groups/{group_id}/generate", headers=headers_for("piotr")).status_code == 409


def test_key_generation_timeout_marks_group_failed_and_allows_retry(
    client, headers_for, propose, ids, events, monkeypatch
):
    """Verify key generation fails on timeout and can be retried cleanly afterwards."""
    monkeypatch.setattr(hub, "is_online", lambda _user_id: True)
    monkeypatch.setattr(settings, "key_creation_timeout_seconds", 0.05)

    group_id = _make_ready_group(client, headers_for, propose, invitees=("maciej",))
    events.clear()

    assert client.post(f"/groups/{group_id}/generate", headers=headers_for("piotr")).status_code == 202
    first_key_id = _group(client, headers_for, "piotr", group_id).json()["key_id"]
    assert client.post(f"/groups/{group_id}/shares/ack", headers=headers_for("piotr")).status_code == 204
    events.clear()

    time.sleep(0.15)

    failed_group = _group(client, headers_for, "piotr", group_id).json()
    assert failed_group["status"] == "failed"
    assert store.has_group(group_id) is False
    assert events == [("group_failed", sorted([ids["piotr"], ids["maciej"]]), group_id)]

    monkeypatch.setattr(settings, "key_creation_timeout_seconds", 10)
    events.clear()
    assert client.post(f"/groups/{group_id}/generate", headers=headers_for("piotr")).status_code == 202
    retried_group = _group(client, headers_for, "piotr", group_id).json()
    assert retried_group["status"] == "generating"
    assert retried_group["key_id"] != first_key_id

    for username in ("piotr", "maciej"):
        assert client.get(f"/groups/{group_id}/my-share", headers=headers_for(username)).status_code == 200
        assert client.post(f"/groups/{group_id}/shares/ack", headers=headers_for(username)).status_code == 204

    assert _group(client, headers_for, "piotr", group_id).json()["status"] == "active"
    assert store.has_group(group_id) is False


def test_disconnect_during_key_generation_marks_group_failed(client, headers_for, propose, ids):
    """Verify disconnecting a member's WebSocket during key generation fails the group."""
    group_id = _make_ready_group(client, headers_for, propose, invitees=("maciej",))

    with client.websocket_connect("/ws", headers=headers_for("piotr")) as piotr_ws:
        for _ in range(100):
            if hub.is_online(ids["piotr"]):
                break
            time.sleep(0.01)

        with client.websocket_connect("/ws", headers=headers_for("maciej")) as maciej_ws:
            online_event = piotr_ws.receive_json()
            assert online_event["type"] == "user_online"

            assert client.post(f"/groups/{group_id}/generate", headers=headers_for("piotr")).status_code == 202
            assert piotr_ws.receive_json()["type"] == "share_ready"
            assert maciej_ws.receive_json()["type"] == "share_ready"
            assert store.has_group(group_id) is True

        received_types = [piotr_ws.receive_json()["type"], piotr_ws.receive_json()["type"]]
        assert "user_offline" in received_types
        assert "group_failed" in received_types

    assert _group(client, headers_for, "piotr", group_id).json()["status"] == "failed"
    assert store.has_group(group_id) is False


def test_startup_cleanup_marks_generating_groups_as_failed(client, headers_for, propose, monkeypatch):
    """Verify server startup cleanup marks interrupted 'generating' groups as 'failed'."""
    monkeypatch.setattr(hub, "is_online", lambda _user_id: True)
    group_id = _make_ready_group(client, headers_for, propose, invitees=("maciej",))

    assert client.post(f"/groups/{group_id}/generate", headers=headers_for("piotr")).status_code == 202
    assert _group(client, headers_for, "piotr", group_id).json()["status"] == "generating"

    store.discard_group(group_id)
    with SessionLocal() as db:
        _fail_interrupted_key_generations(db)

    assert _group(client, headers_for, "piotr", group_id).json()["status"] == "failed"
