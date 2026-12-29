"""Signing requests, approvals and signatures."""

import hashlib

from cryptography.hazmat.primitives.serialization import load_pem_public_key
from fastapi import APIRouter, BackgroundTasks, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from common.crypto.keys import int_to_private_key, validate_private_key
from common.crypto.serialization import deserialize_share
from common.crypto.signatures import sign, verify
from common.crypto.sss import Share, reconstruct_secret
from server.app.core.database import DbSession
from server.app.core.security import CurrentUser
from server.app.models import (
    Decision,
    Group,
    GroupMember,
    GroupStatus,
    SignRequest,
    SignRequestStatus,
    SignResponse,
)
from server.app.schemas import (
    ApproveIn,
    RejectIn,
    SharePayload,
    SignatureOut,
    SignRequestCreate,
    SignRequestDetail,
    SignRequestRole,
    SignRequestSummary,
    SignResponseOut,
    WsEvent,
    WsEventType,
)
from server.app.services.notifications import hub
from server.app.services.share_store import store

router = APIRouter(prefix="/sign-requests", tags=["sign requests"])

_REQUEST_WITH_RELATIONS = (
    selectinload(SignRequest.group).selectinload(Group.members),
    selectinload(SignRequest.initiator),
    selectinload(SignRequest.responses).selectinload(SignResponse.user),
)


def _count(request: SignRequest, decision: Decision) -> int:
    return sum(response.decision is decision for response in request.responses)


def _my_decision(request: SignRequest, user_id: int) -> Decision | None:
    return next(
        (response.decision for response in request.responses if response.user_id == user_id),
        None,
    )


def _summary(request: SignRequest, user_id: int) -> SignRequestSummary:
    return SignRequestSummary(
        id=request.id,
        group_id=request.group_id,
        group_name=request.group.name,
        initiator_id=request.initiator_id,
        initiator_username=request.initiator.username,
        doc_name=request.doc_name,
        doc_sha256=request.doc_sha256,
        status=request.status,
        threshold=request.group.threshold,
        approvals=_count(request, Decision.APPROVED),
        rejections=_count(request, Decision.REJECTED),
        my_decision=_my_decision(request, user_id),
        created_at=request.created_at,
    )


def _detail(request: SignRequest, user_id: int) -> SignRequestDetail:
    """Build a full SignRequestDetail response including sorted member responses."""
    sorted_responses = sorted(request.responses, key=lambda response: response.created_at)
    response_items: list[SignResponseOut] = []
    for response in sorted_responses:
        response_items.append(
            SignResponseOut(
                user_id=response.user_id,
                username=response.user.username,
                decision=response.decision,
                reason=response.reason,
                created_at=response.created_at,
            )
        )

    return SignRequestDetail(
        **_summary(request, user_id).model_dump(),
        doc_content=request.doc_content,
        responses=response_items,
    )


def _find_member(group: Group, user_id: int) -> GroupMember | None:
    """Return the GroupMember record for the given user, or None."""
    for member in group.members:
        if member.user_id == user_id:
            return member
    return None


def _parse_member_share(payload: SharePayload, group: Group, member: GroupMember) -> Share:
    """Deserialize and verify that the submitted share belongs to this group and member."""
    try:
        share = deserialize_share(payload.model_dump_json().encode())
    except (ValueError, TypeError):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Invalid share") from None

    if share.key_id != group.key_id or format(share.x, "x") != member.share_x:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Share does not belong to you")

    if share.threshold != group.threshold:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Invalid share")

    return share


def _sign_from_shares(request: SignRequest, shares: list[Share]) -> bytes:
    """Reconstruct the group private key, validate it, sign the document and verify the result."""
    if request.group.public_key_pem is None:
        raise ValueError("Group has no public key")

    reconstructed_value = reconstruct_secret(shares)
    private_key = int_to_private_key(reconstructed_value)
    public_key = load_pem_public_key(request.group.public_key_pem.encode())
    validate_private_key(private_key, public_key)
    signature = sign(private_key, request.doc_content)
    if not verify(public_key, request.doc_content, signature):
        raise ValueError("Generated signature failed verification")
    return signature


def _load_request(db: Session, request_id: int, user_id: int) -> SignRequest:
    """Return the request, or 404 when the user is not a member of its group."""
    request = db.scalar(
        select(SignRequest)
        .join(GroupMember, GroupMember.group_id == SignRequest.group_id)
        .where(SignRequest.id == request_id, GroupMember.user_id == user_id)
        .options(*_REQUEST_WITH_RELATIONS)
    )
    if request is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Signing request not found")
    return request


def _require_pending(request: SignRequest) -> None:
    if request.status is not SignRequestStatus.PENDING:
        raise HTTPException(status.HTTP_409_CONFLICT, "Signing request is no longer pending")


def _notify(
    background: BackgroundTasks, user_ids: list[int], event_type: WsEventType, request: SignRequest
) -> None:
    """Send the event after the response; the hub skips users who are offline."""
    event = WsEvent(type=event_type, group_id=request.group_id, request_id=request.id)
    background.add_task(hub.notify, user_ids, event)


@router.post("", response_model=SignRequestDetail, status_code=status.HTTP_201_CREATED)
def create_sign_request(
    body: SignRequestCreate, user: CurrentUser, db: DbSession, background: BackgroundTasks
) -> SignRequestDetail:
    """Submit a document with the initiator's share and notify the group."""
    group = db.scalar(
        select(Group)
        .join(GroupMember)
        .where(Group.id == body.group_id, GroupMember.user_id == user.id)
        .options(selectinload(Group.members))
    )
    if group is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Group not found")

    if group.status is not GroupStatus.ACTIVE:
        raise HTTPException(status.HTTP_409_CONFLICT, "Group is not active")

    actual_sha256 = hashlib.sha256(body.doc_content).hexdigest()
    if actual_sha256 != body.doc_sha256:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Document SHA-256 does not match content",
        )

    member = _find_member(group, user.id)
    if member is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Group not found")
    share = _parse_member_share(body.share, group, member)

    request = SignRequest(
        group_id=group.id,
        initiator_id=user.id,
        doc_name=body.doc_name,
        doc_sha256=body.doc_sha256,
        doc_content=body.doc_content,
        status=SignRequestStatus.PENDING,
    )
    request.responses = [SignResponse(user_id=user.id, decision=Decision.APPROVED)]
    db.add(request)
    db.commit()

    store.add_request_share(request.id, user.id, share)

    others: list[int] = []
    for group_member in group.members:
        if group_member.user_id != user.id:
            others.append(group_member.user_id)
    _notify(background, others, WsEventType.SIGN_REQUEST_NEW, request)

    return _detail(_load_request(db, request.id, user.id), user.id)


@router.get("", response_model=list[SignRequestSummary])
def list_sign_requests(
    role: SignRequestRole, user: CurrentUser, db: DbSession
) -> list[SignRequestSummary]:
    """List requests from other members of the user's groups, or the user's own requests."""
    query = select(SignRequest).options(*_REQUEST_WITH_RELATIONS)
    if role is SignRequestRole.MINE:
        query = query.where(SignRequest.initiator_id == user.id)
    else:
        query = query.join(
            GroupMember, GroupMember.group_id == SignRequest.group_id
        ).where(GroupMember.user_id == user.id, SignRequest.initiator_id != user.id)
    requests = db.scalars(query.order_by(SignRequest.created_at.desc(), SignRequest.id.desc()))
    return [_summary(request, user.id) for request in requests]


@router.get("/{request_id}", response_model=SignRequestDetail)
def get_sign_request(
    request_id: int, user: CurrentUser, db: DbSession
) -> SignRequestDetail:
    """Return the document and the members' responses."""
    request = _load_request(db, request_id, user.id)
    return _detail(request, user.id)


@router.post("/{request_id}/approve", status_code=status.HTTP_204_NO_CONTENT)
def approve(
    request_id: int,
    body: ApproveIn,
    user: CurrentUser,
    db: DbSession,
    background: BackgroundTasks,
) -> None:
    """Approve and submit the member's share; sign once the threshold is reached."""
    request = _load_request(db, request_id, user.id)
    _require_pending(request)
    if _my_decision(request, user.id) is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Already responded")

    member = _find_member(request.group, user.id)
    if member is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Signing request not found")
    share = _parse_member_share(body.share, request.group, member)

    request.responses.append(SignResponse(user_id=user.id, decision=Decision.APPROVED))
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Already responded") from None

    collected_shares = store.add_request_share(request.id, user.id, share)
    if len(collected_shares) >= request.group.threshold:
        try:
            signature = _sign_from_shares(request, collected_shares)
        except (ValueError, TypeError):
            request.status = SignRequestStatus.FAILED
        else:
            request.signature = signature
            request.status = SignRequestStatus.COMPLETED
        finally:
            store.discard_request(request.id)

    db.commit()

    _notify(background, [request.initiator_id], WsEventType.SIGN_REQUEST_APPROVAL, request)
    if request.status is SignRequestStatus.COMPLETED:
        member_ids: list[int] = []
        for group_member in request.group.members:
            member_ids.append(group_member.user_id)
        _notify(background, member_ids, WsEventType.SIGN_REQUEST_COMPLETED, request)


@router.post("/{request_id}/reject", status_code=status.HTTP_204_NO_CONTENT)
def reject(
    request_id: int,
    body: RejectIn,
    user: CurrentUser,
    db: DbSession,
    background: BackgroundTasks,
) -> None:
    """Reject the request; it fails once too few members are left to reach the threshold."""
    request = _load_request(db, request_id, user.id)
    _require_pending(request)
    if request.initiator_id == user.id:
        raise HTTPException(status.HTTP_409_CONFLICT, "The initiator cancels instead of rejecting")
    if _my_decision(request, user.id) is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Already responded")

    request.responses.append(
        SignResponse(user_id=user.id, decision=Decision.REJECTED, reason=body.reason)
    )
    member_count = len(request.group.members)
    if member_count - _count(request, Decision.REJECTED) < request.group.threshold:
        request.status = SignRequestStatus.FAILED
    db.commit()

    if request.status is SignRequestStatus.FAILED:
        store.discard_request(request.id)

    _notify(background, [request.initiator_id], WsEventType.SIGN_REQUEST_REJECTED, request)


@router.post("/{request_id}/cancel", status_code=status.HTTP_204_NO_CONTENT)
def cancel(
    request_id: int, user: CurrentUser, db: DbSession, background: BackgroundTasks
) -> None:
    """Cancel a pending request; initiator only."""
    request = _load_request(db, request_id, user.id)
    if request.initiator_id != user.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the initiator can cancel")
    _require_pending(request)
    request.status = SignRequestStatus.CANCELLED
    db.commit()

    store.discard_request(request.id)

    others = [m.user_id for m in request.group.members if m.user_id != user.id]
    _notify(background, others, WsEventType.SIGN_REQUEST_CANCELLED, request)


@router.get("/{request_id}/signature", response_model=SignatureOut)
def get_signature(request_id: int, user: CurrentUser, db: DbSession) -> SignatureOut:
    """Return the DER signature of a signed request."""
    request = _load_request(db, request_id, user.id)
    if request.status is not SignRequestStatus.COMPLETED or request.signature is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Signing request is not signed")
    return SignatureOut(request_id=request.id, signature=request.signature)
