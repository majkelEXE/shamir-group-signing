"""Creating, reading, approving, rejecting and cancelling signing requests and signatures."""

import base64
import hashlib
import itertools

from cryptography.hazmat.primitives.serialization import load_pem_public_key
import pytest
from sqlalchemy import select

from common.crypto.signatures import verify
from server.app.core.database import SessionLocal
from server.app.main import _fail_interrupted_sign_requests
from server.app.models import (
    Decision,
    Group,
    GroupMember,
    GroupStatus,
    InvitationStatus,
    ShareStatus,
    SignRequest,
    SignRequestStatus,
    SignResponse,
    User,
)
from server.app.services.notifications import hub
from server.app.services.share_store import store

_names = itertools.count(1)
SIGNATURE = bytes.fromhex("3006020101020102")


@pytest.fixture(scope="module")
def ids(client):
    with SessionLocal() as db:
        return {user.username: user.id for user in db.scalars(select(User))}


@pytest.fixture
def events(monkeypatch):
    sent = []

    async def record(user_ids, event):
        sent.append((event.type.value, sorted(user_ids), event.request_id))

    monkeypatch.setattr(hub, "notify", record)
    return sent


@pytest.fixture
def make_request(ids):
    def create(
        initiator,
        others,
        threshold=2,
        status=SignRequestStatus.PENDING,
        signature=None,
        content=b"Umowa najmu\n",
    ):
        with SessionLocal() as db:
            group = Group(
                name=f"Podpisy {next(_names)}",
                threshold=threshold,
                status=GroupStatus.ACTIVE,
                created_by=ids[initiator],
                key_id="0" * 64,
            )
            group.members = [
                GroupMember(
                    user_id=ids[username],
                    invitation_status=InvitationStatus.ACCEPTED,
                    share_x=format(index, "x"),
                    share_status=ShareStatus.SAVED,
                )
                for index, username in enumerate([initiator, *others], start=1)
            ]
            request = SignRequest(
                group=group,
                initiator_id=ids[initiator],
                doc_name="umowa.txt",
                doc_sha256=hashlib.sha256(content).hexdigest(),
                doc_content=content,
                status=status,
                signature=signature,
            )
            request.responses = [
                SignResponse(user_id=ids[initiator], decision=Decision.APPROVED)
            ]
            db.add(request)
            db.commit()
            return request.id

    return create


def _listed(client, headers, role):
    response = client.get(f"/sign-requests?role={role}", headers=headers)
    assert response.status_code == 200
    return {request["id"]: request for request in response.json()}


def test_requests_are_listed_by_role(client, headers_for, make_request, ids):
    request_id = make_request("piotr", ["maciej", "michal"])

    mine = _listed(client, headers_for("piotr"), "mine")
    incoming = _listed(client, headers_for("maciej"), "incoming")

    assert request_id in mine
    assert request_id not in _listed(client, headers_for("piotr"), "incoming")
    assert request_id not in _listed(client, headers_for("maciej"), "mine")
    assert request_id not in _listed(client, headers_for("mateusz"), "incoming")
    summary = incoming[request_id]
    assert summary["initiator_id"] == ids["piotr"]
    assert summary["initiator_username"] == "piotr"
    assert summary["threshold"] == 2
    assert summary["approvals"] == 1
    assert summary["rejections"] == 0
    assert summary["my_decision"] is None
    assert mine[request_id]["my_decision"] == "approved"


def test_role_is_required(client, auth_header):
    assert client.get("/sign-requests", headers=auth_header).status_code == 422


def test_detail_contains_document_and_responses(client, headers_for, make_request):
    content = bytes(range(256))
    request_id = make_request("piotr", ["maciej"], content=content)

    response = client.get(f"/sign-requests/{request_id}", headers=headers_for("maciej"))

    assert response.status_code == 200
    detail = response.json()
    assert base64.b64decode(detail["doc_content"]) == content
    assert detail["doc_sha256"] == hashlib.sha256(content).hexdigest()
    assert [(r["username"], r["decision"]) for r in detail["responses"]] == [
        ("piotr", "approved")
    ]


def test_outsider_cannot_read_request(client, headers_for, make_request):
    request_id = make_request("piotr", ["maciej"])

    for path in (f"/sign-requests/{request_id}", f"/sign-requests/{request_id}/signature"):
        assert client.get(path, headers=headers_for("mateusz")).status_code == 404
    assert client.get("/sign-requests/999999", headers=headers_for("piotr")).status_code == 404


def test_rejection_is_recorded_and_reported_to_initiator(
    client, headers_for, make_request, ids, events
):
    request_id = make_request("piotr", ["maciej", "michal"], threshold=2)

    response = client.post(
        f"/sign-requests/{request_id}/reject",
        headers=headers_for("maciej"),
        json={"reason": "Zła kwota"},
    )

    assert response.status_code == 204
    detail = client.get(f"/sign-requests/{request_id}", headers=headers_for("maciej")).json()
    assert detail["status"] == "pending"
    assert detail["rejections"] == 1
    assert detail["my_decision"] == "rejected"
    rejection = next(r for r in detail["responses"] if r["username"] == "maciej")
    assert rejection["reason"] == "Zła kwota"
    assert events == [("sign_request_rejected", [ids["piotr"]], request_id)]


def test_request_fails_when_threshold_becomes_unreachable(client, headers_for, make_request):
    request_id = make_request("piotr", ["maciej", "michal"], threshold=3)

    reject = f"/sign-requests/{request_id}/reject"
    response = client.post(reject, headers=headers_for("michal"), json={})

    assert response.status_code == 204
    detail = client.get(f"/sign-requests/{request_id}", headers=headers_for("piotr")).json()
    assert detail["status"] == "failed"
    late = client.post(reject, headers=headers_for("maciej"), json={})
    assert late.status_code == 409


def test_rejection_requires_a_pending_request_and_one_answer(client, headers_for, make_request):
    request_id = make_request("piotr", ["maciej", "michal", "mateusz"], threshold=2)
    reject = f"/sign-requests/{request_id}/reject"

    assert client.post(reject, headers=headers_for("maciej"), json={}).status_code == 204
    assert client.post(reject, headers=headers_for("maciej"), json={}).status_code == 409
    assert client.post(reject, headers=headers_for("piotr"), json={}).status_code == 409

    done = make_request("piotr", ["maciej"], status=SignRequestStatus.COMPLETED)
    response = client.post(f"/sign-requests/{done}/reject", headers=headers_for("maciej"), json={})
    assert response.status_code == 409


def test_reason_is_limited(client, headers_for, make_request):
    request_id = make_request("piotr", ["maciej"])

    response = client.post(
        f"/sign-requests/{request_id}/reject",
        headers=headers_for("maciej"),
        json={"reason": "x" * 501},
    )

    assert response.status_code == 422


def test_initiator_cancels_and_members_are_notified(
    client, headers_for, make_request, ids, events
):
    request_id = make_request("piotr", ["maciej", "michal"])
    cancel = f"/sign-requests/{request_id}/cancel"

    assert client.post(cancel, headers=headers_for("maciej")).status_code == 403
    assert client.post(cancel, headers=headers_for("piotr")).status_code == 204

    detail = client.get(f"/sign-requests/{request_id}", headers=headers_for("maciej")).json()
    assert detail["status"] == "cancelled"
    assert events == [
        ("sign_request_cancelled", sorted([ids["maciej"], ids["michal"]]), request_id)
    ]
    assert client.post(cancel, headers=headers_for("piotr")).status_code == 409
    reject = f"/sign-requests/{request_id}/reject"
    assert client.post(reject, headers=headers_for("maciej"), json={}).status_code == 409


def test_signature_of_completed_request(client, headers_for, make_request):
    request_id = make_request(
        "piotr", ["maciej"], status=SignRequestStatus.COMPLETED, signature=SIGNATURE
    )

    response = client.get(f"/sign-requests/{request_id}/signature", headers=headers_for("maciej"))

    assert response.status_code == 200
    assert response.json()["request_id"] == request_id
    assert base64.b64decode(response.json()["signature"]) == SIGNATURE


def test_signature_of_unsigned_request(client, headers_for, make_request):
    request_id = make_request("piotr", ["maciej"])

    response = client.get(f"/sign-requests/{request_id}/signature", headers=headers_for("piotr"))

    assert response.status_code == 409


def _make_active_group(
    client,
    headers_for,
    ids,
    monkeypatch,
    creator="piotr",
    invitees=("maciej",),
    threshold=2,
):
    """Create a group, generate its key via M.2 endpoints and return (group_id, pem, shares)."""
    monkeypatch.setattr(hub, "is_online", lambda _user_id: True)

    invitee_ids = []
    for username in invitees:
        invitee_ids.append(ids[username])

    created = client.post(
        "/groups",
        headers=headers_for(creator),
        json={
            "name": f"Signing Group {next(_names)}",
            "threshold": threshold,
            "invitee_ids": invitee_ids,
        },
    )
    assert created.status_code == 201
    group_id = created.json()["id"]

    for username in invitees:
        accepted = client.post(f"/groups/{group_id}/accept", headers=headers_for(username))
        assert accepted.status_code == 204

    generated = client.post(f"/groups/{group_id}/generate", headers=headers_for(creator))
    assert generated.status_code == 202

    shares = {}
    all_members = [creator, *invitees]
    for username in all_members:
        share_response = client.get(f"/groups/{group_id}/my-share", headers=headers_for(username))
        assert share_response.status_code == 200
        shares[username] = share_response.json()

        ack_response = client.post(f"/groups/{group_id}/shares/ack", headers=headers_for(username))
        assert ack_response.status_code == 204

    group_detail = client.get(f"/groups/{group_id}", headers=headers_for(creator)).json()
    assert group_detail["status"] == "active"
    return group_id, group_detail["public_key_pem"], shares


def _request_payload(group_id, content, share, doc_name="umowa.pdf", doc_sha256=None):
    digest = doc_sha256
    if digest is None:
        digest = hashlib.sha256(content).hexdigest()
    return {
        "group_id": group_id,
        "doc_name": doc_name,
        "doc_sha256": digest,
        "doc_content": base64.b64encode(content).decode("ascii"),
        "share": share,
    }


def test_full_signing_flow_creates_verifiable_signature(
    client, headers_for, ids, events, monkeypatch
):
    group_id, public_key_pem, shares = _make_active_group(
        client,
        headers_for,
        ids,
        monkeypatch,
        creator="piotr",
        invitees=("maciej", "michal"),
        threshold=3,
    )
    events.clear()

    content = b"Final signed document payload\x00\xff"
    created = client.post(
        "/sign-requests",
        headers=headers_for("piotr"),
        json=_request_payload(group_id, content, shares["piotr"]),
    )
    assert created.status_code == 201
    detail = created.json()
    request_id = detail["id"]
    assert detail["status"] == "pending"
    assert detail["approvals"] == 1
    assert detail["my_decision"] == "approved"
    assert base64.b64decode(detail["doc_content"]) == content
    assert len(store.get_request_shares(request_id)) == 1
    assert events == [
        ("sign_request_new", sorted([ids["maciej"], ids["michal"]]), request_id)
    ]

    events.clear()
    first_approve = client.post(
        f"/sign-requests/{request_id}/approve",
        headers=headers_for("maciej"),
        json={"share": shares["maciej"]},
    )
    assert first_approve.status_code == 204
    after_second = client.get(f"/sign-requests/{request_id}", headers=headers_for("piotr")).json()
    assert after_second["status"] == "pending"
    assert after_second["approvals"] == 2
    assert len(store.get_request_shares(request_id)) == 2
    assert events == [("sign_request_approval", [ids["piotr"]], request_id)]

    events.clear()
    final_approve = client.post(
        f"/sign-requests/{request_id}/approve",
        headers=headers_for("michal"),
        json={"share": shares["michal"]},
    )
    assert final_approve.status_code == 204
    after_third = client.get(f"/sign-requests/{request_id}", headers=headers_for("piotr")).json()
    assert after_third["status"] == "completed"
    assert after_third["approvals"] == 3
    assert store.get_request_shares(request_id) == []
    assert events == [
        ("sign_request_approval", [ids["piotr"]], request_id),
        (
            "sign_request_completed",
            sorted([ids["piotr"], ids["maciej"], ids["michal"]]),
            request_id,
        ),
    ]

    sig_response = client.get(
        f"/sign-requests/{request_id}/signature", headers=headers_for("maciej")
    )
    assert sig_response.status_code == 200
    signature = base64.b64decode(sig_response.json()["signature"])
    public_key = load_pem_public_key(public_key_pem.encode())
    assert verify(public_key, content, signature) is True
    assert verify(public_key, content + b"!", signature) is False


def test_create_sign_request_validation_and_permissions(client, headers_for, ids, monkeypatch):
    group_id, _pem, shares = _make_active_group(
        client, headers_for, ids, monkeypatch, creator="piotr", invitees=("maciej",), threshold=2
    )
    other_group_id, _other_pem, other_shares = _make_active_group(
        client, headers_for, ids, monkeypatch, creator="piotr", invitees=("michal",), threshold=2
    )
    assert other_group_id != group_id

    not_active = client.post(
        "/groups",
        headers=headers_for("piotr"),
        json={"name": f"Inactive Group {next(_names)}", "threshold": 2, "invitee_ids": [ids["maciej"]]},
    ).json()["id"]

    content = b"Contract content"
    # Outsider cannot create a request for the group.
    assert (
        client.post(
            "/sign-requests",
            headers=headers_for("mateusz"),
            json=_request_payload(group_id, content, shares["piotr"]),
        ).status_code
        == 404
    )
    # Inactive group is rejected with 409.
    assert (
        client.post(
            "/sign-requests",
            headers=headers_for("piotr"),
            json=_request_payload(not_active, content, shares["piotr"]),
        ).status_code
        == 409
    )
    # Modified document hash is rejected with 422.
    assert (
        client.post(
            "/sign-requests",
            headers=headers_for("piotr"),
            json=_request_payload(group_id, content, shares["piotr"], doc_sha256="0" * 64),
        ).status_code
        == 422
    )
    # Another member's share is rejected with 422.
    assert (
        client.post(
            "/sign-requests",
            headers=headers_for("piotr"),
            json=_request_payload(group_id, content, shares["maciej"]),
        ).status_code
        == 422
    )
    # Share from another group is rejected with 422.
    assert (
        client.post(
            "/sign-requests",
            headers=headers_for("piotr"),
            json=_request_payload(group_id, content, other_shares["piotr"]),
        ).status_code
        == 422
    )


def test_approve_validation_and_duplicate_checks(client, headers_for, ids, monkeypatch):
    group_id, _pem, shares = _make_active_group(
        client,
        headers_for,
        ids,
        monkeypatch,
        creator="piotr",
        invitees=("maciej", "michal"),
        threshold=3,
    )
    _other_id, _other_pem, other_shares = _make_active_group(
        client, headers_for, ids, monkeypatch, creator="piotr", invitees=("maciej",), threshold=2
    )

    created = client.post(
        "/sign-requests",
        headers=headers_for("piotr"),
        json=_request_payload(group_id, b"Check approvals", shares["piotr"]),
    )
    assert created.status_code == 201
    request_id = created.json()["id"]

    # Initiator already approved on creation.
    assert (
        client.post(
            f"/sign-requests/{request_id}/approve",
            headers=headers_for("piotr"),
            json={"share": shares["piotr"]},
        ).status_code
        == 409
    )
    # Outsider receives 404.
    assert (
        client.post(
            f"/sign-requests/{request_id}/approve",
            headers=headers_for("mateusz"),
            json={"share": shares["maciej"]},
        ).status_code
        == 404
    )
    # Submitting another member's share or another group's share returns 422.
    assert (
        client.post(
            f"/sign-requests/{request_id}/approve",
            headers=headers_for("maciej"),
            json={"share": shares["piotr"]},
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"/sign-requests/{request_id}/approve",
            headers=headers_for("maciej"),
            json={"share": other_shares["maciej"]},
        ).status_code
        == 422
    )

    # First approval succeeds; second approval by the same user returns 409.
    assert (
        client.post(
            f"/sign-requests/{request_id}/approve",
            headers=headers_for("maciej"),
            json={"share": shares["maciej"]},
        ).status_code
        == 204
    )
    assert (
        client.post(
            f"/sign-requests/{request_id}/approve",
            headers=headers_for("maciej"),
            json={"share": shares["maciej"]},
        ).status_code
        == 409
    )

    # Completing the request blocks any further approvals.
    assert (
        client.post(
            f"/sign-requests/{request_id}/approve",
            headers=headers_for("michal"),
            json={"share": shares["michal"]},
        ).status_code
        == 204
    )
    assert (
        client.post(
            f"/sign-requests/{request_id}/approve",
            headers=headers_for("michal"),
            json={"share": shares["michal"]},
        ).status_code
        == 409
    )


def test_corrupted_share_y_marks_request_failed_and_clears_store(
    client, headers_for, ids, events, monkeypatch
):
    group_id, _pem, shares = _make_active_group(
        client, headers_for, ids, monkeypatch, creator="piotr", invitees=("maciej",), threshold=2
    )
    created = client.post(
        "/sign-requests",
        headers=headers_for("piotr"),
        json=_request_payload(group_id, b"Corrupted share test", shares["piotr"]),
    )
    assert created.status_code == 201
    request_id = created.json()["id"]
    events.clear()

    corrupted_share = dict(shares["maciej"])
    field_int = int(corrupted_share["field"], 16)
    corrupted_y = (int(corrupted_share["y"], 16) + 1) % field_int
    corrupted_share["y"] = format(corrupted_y, "x")

    response = client.post(
        f"/sign-requests/{request_id}/approve",
        headers=headers_for("maciej"),
        json={"share": corrupted_share},
    )
    assert response.status_code == 204

    detail = client.get(f"/sign-requests/{request_id}", headers=headers_for("piotr")).json()
    assert detail["status"] == "failed"
    assert store.get_request_shares(request_id) == []
    assert (
        client.get(
            f"/sign-requests/{request_id}/signature", headers=headers_for("piotr")
        ).status_code
        == 409
    )
    assert events == [("sign_request_approval", [ids["piotr"]], request_id)]


def test_cancel_and_failing_reject_clear_request_shares_from_store(
    client, headers_for, ids, monkeypatch
):
    group_id, _pem, shares = _make_active_group(
        client, headers_for, ids, monkeypatch, creator="piotr", invitees=("maciej",), threshold=2
    )

    req_cancel = client.post(
        "/sign-requests",
        headers=headers_for("piotr"),
        json=_request_payload(group_id, b"To cancel", shares["piotr"]),
    ).json()["id"]
    assert len(store.get_request_shares(req_cancel)) == 1
    assert client.post(f"/sign-requests/{req_cancel}/cancel", headers=headers_for("piotr")).status_code == 204
    assert store.get_request_shares(req_cancel) == []

    req_reject = client.post(
        "/sign-requests",
        headers=headers_for("piotr"),
        json=_request_payload(group_id, b"To reject", shares["piotr"]),
    ).json()["id"]
    assert len(store.get_request_shares(req_reject)) == 1
    assert (
        client.post(
            f"/sign-requests/{req_reject}/reject",
            headers=headers_for("maciej"),
            json={"reason": "No"},
        ).status_code
        == 204
    )
    assert store.get_request_shares(req_reject) == []


def test_startup_cleanup_marks_pending_sign_requests_as_failed(
    client, headers_for, ids, monkeypatch
):
    group_id, _pem, shares = _make_active_group(
        client, headers_for, ids, monkeypatch, creator="piotr", invitees=("maciej",), threshold=2
    )
    request_id = client.post(
        "/sign-requests",
        headers=headers_for("piotr"),
        json=_request_payload(group_id, b"Interrupted by restart", shares["piotr"]),
    ).json()["id"]

    store.discard_request(request_id)
    with SessionLocal() as db:
        _fail_interrupted_sign_requests(db)

    detail = client.get(f"/sign-requests/{request_id}", headers=headers_for("piotr")).json()
    assert detail["status"] == "failed"
