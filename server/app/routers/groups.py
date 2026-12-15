"""Signing groups and share distribution."""

from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from fastapi import APIRouter, BackgroundTasks, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from common.crypto.keys import (
    SSS_FIELD,
    generate_key_pair,
    private_key_to_value,
    public_key_to_fingerprint,
)
from common.crypto.serialization import serialize_share
from common.crypto.sss import Share, split_secret
from server.app.core.database import DbSession
from server.app.models import (
    Group,
    GroupMember,
    GroupStatus,
    InvitationStatus,
    ShareStatus,
    User,
)
from server.app.schemas import (
    GroupCreate,
    GroupDetail,
    GroupMemberOut,
    GroupSummary,
    SharePayload,
    WsEvent,
    WsEventType,
)
from server.app.core.security import CurrentUser
from server.app.services.key_creation import (
    cancel_key_creation_timeout,
    start_key_creation_timeout,
)
from server.app.services.notifications import hub
from server.app.services.share_store import store

router = APIRouter(prefix="/groups", tags=["groups"])

_GROUP_WITH_MEMBERS = (
    selectinload(Group.creator),
    selectinload(Group.members).selectinload(GroupMember.user),
)


def _summary(group: Group, user_id: int) -> GroupSummary:
    mine = next(member for member in group.members if member.user_id == user_id)
    return GroupSummary(
        id=group.id,
        name=group.name,
        threshold=group.threshold,
        member_count=len(group.members),
        status=group.status,
        created_by=group.created_by,
        created_by_username=group.creator.username,
        my_invitation_status=mine.invitation_status,
        my_share_status=mine.share_status,
        created_at=group.created_at,
    )


def _detail(group: Group, user_id: int) -> GroupDetail:
    return GroupDetail(
        **_summary(group, user_id).model_dump(),
        public_key_pem=group.public_key_pem,
        key_id=group.key_id,
        members=[
            GroupMemberOut(
                user_id=member.user_id,
                username=member.user.username,
                invitation_status=member.invitation_status,
                share_status=member.share_status,
            )
            for member in sorted(group.members, key=lambda member: member.user.username)
        ],
    )


def _load_group(db: Session, group_id: int, user_id: int) -> Group:
    """Return the group with its members, or 404 when the user is not one of them."""
    group = db.scalar(
        select(Group)
        .join(GroupMember)
        .where(Group.id == group_id, GroupMember.user_id == user_id)
        .options(*_GROUP_WITH_MEMBERS)
    )
    if group is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Group not found")
    return group


def _pending_invitation(group: Group, user_id: int) -> GroupMember:
    """Return the user's invitation if they can still answer it, otherwise respond with 409."""
    member = next(member for member in group.members if member.user_id == user_id)
    if (
        group.status is not GroupStatus.PROPOSED
        or member.invitation_status is not InvitationStatus.PENDING
    ):
        raise HTTPException(status.HTTP_409_CONFLICT, "Invitation already answered or closed")
    return member


def _notify(
    background: BackgroundTasks, user_ids: list[int], event_type: WsEventType, group_id: int
) -> None:
    """Send the event after the response; the hub skips users who are offline."""
    background.add_task(hub.notify, user_ids, WsEvent(type=event_type, group_id=group_id))


@router.post("", response_model=GroupDetail, status_code=status.HTTP_201_CREATED)
def create_group(
    body: GroupCreate, user: CurrentUser, db: DbSession, background: BackgroundTasks
) -> GroupDetail:
    """Propose a group, add the proposer as an accepted member and invite the others."""
    invitee_ids = body.invitee_ids
    if len(set(invitee_ids)) != len(invitee_ids) or user.id in invitee_ids:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Invitees must be distinct and must not include the proposer",
        )
    found = db.scalar(select(func.count()).select_from(User).where(User.id.in_(invitee_ids)))
    if found != len(invitee_ids):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Unknown invitee")
    if body.threshold > len(invitee_ids) + 1:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Threshold cannot exceed the number of members",
        )

    group = Group(name=body.name, threshold=body.threshold, created_by=user.id)
    group.members = [
        GroupMember(user_id=user.id, invitation_status=InvitationStatus.ACCEPTED),
        *(GroupMember(user_id=invitee_id) for invitee_id in invitee_ids),
    ]
    db.add(group)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Group name already taken") from None

    _notify(background, invitee_ids, WsEventType.GROUP_INVITATION, group.id)
    return _detail(_load_group(db, group.id, user.id), user.id)


@router.get("", response_model=list[GroupSummary])
def list_groups(user: CurrentUser, db: DbSession) -> list[GroupSummary]:
    """List the groups the user belongs to or is invited to."""
    groups = db.scalars(
        select(Group)
        .join(GroupMember)
        .where(GroupMember.user_id == user.id)
        .options(*_GROUP_WITH_MEMBERS)
        .order_by(Group.created_at.desc(), Group.id.desc())
    )
    return [_summary(group, user.id) for group in groups]


@router.get("/{group_id}", response_model=GroupDetail)
def get_group(group_id: int, user: CurrentUser, db: DbSession) -> GroupDetail:
    """Return members, threshold, public key and distribution status."""
    return _detail(_load_group(db, group_id, user.id), user.id)


@router.post("/{group_id}/accept", status_code=status.HTTP_204_NO_CONTENT)
def accept_invitation(
    group_id: int, user: CurrentUser, db: DbSession, background: BackgroundTasks
) -> None:
    """Accept the invitation; the group becomes ready once everyone has accepted."""
    group = _load_group(db, group_id, user.id)
    _pending_invitation(group, user.id).invitation_status = InvitationStatus.ACCEPTED
    db.flush()

    still_pending = db.scalar(
        select(func.count())
        .select_from(GroupMember)
        .where(
            GroupMember.group_id == group_id,
            GroupMember.invitation_status == InvitationStatus.PENDING,
        )
    )
    if still_pending == 0:
        group.status = GroupStatus.READY
    db.commit()

    if group.status is GroupStatus.READY:
        _notify(background, [group.created_by], WsEventType.GROUP_READY, group_id)


@router.post("/{group_id}/decline", status_code=status.HTTP_204_NO_CONTENT)
def decline_invitation(
    group_id: int, user: CurrentUser, db: DbSession, background: BackgroundTasks
) -> None:
    """Decline the invitation, which ends the proposal for the whole group."""
    group = _load_group(db, group_id, user.id)
    _pending_invitation(group, user.id).invitation_status = InvitationStatus.DECLINED
    group.status = GroupStatus.DECLINED
    db.commit()

    others = [member.user_id for member in group.members if member.user_id != user.id]
    _notify(background, others, WsEventType.GROUP_DECLINED, group_id)


@router.post("/{group_id}/generate", status_code=status.HTTP_202_ACCEPTED)
def generate_key(
    group_id: int, user: CurrentUser, db: DbSession, background: BackgroundTasks
) -> None:
    """Start creating the group key; proposer only, every member must be online."""
    group = _load_group(db, group_id, user.id)

    if group.created_by != user.id:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Only the group creator can generate the key",
        )

    if group.status not in (GroupStatus.READY, GroupStatus.FAILED):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Group must be ready or failed to generate a key",
        )

    for member in group.members:
        if not hub.is_online(member.user_id):
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "All group members must be online to generate the key",
            )

    if group.status is GroupStatus.FAILED:
        for member in group.members:
            member.share_x = None
        db.flush()

    private_key, public_key = generate_key_pair()
    key_id = public_key_to_fingerprint(public_key)
    shares = split_secret(
        private_key_to_value(private_key),
        group.threshold,
        len(group.members),
        SSS_FIELD,
        key_id,
    )

    group.public_key_pem = public_key.public_bytes(
        Encoding.PEM, PublicFormat.SubjectPublicKeyInfo
    ).decode()
    group.key_id = key_id
    group.status = GroupStatus.GENERATING

    shares_by_user: dict[int, Share] = {}
    member_ids: list[int] = []
    for member, share in zip(group.members, shares):
        member.share_x = format(share.x, "x")
        member.share_status = ShareStatus.AWAITING
        shares_by_user[member.user_id] = share
        member_ids.append(member.user_id)

    db.commit()
    store.put_group_shares(group.id, shares_by_user)
    _notify(background, member_ids, WsEventType.SHARE_READY, group.id)
    background.add_task(start_key_creation_timeout, group.id, key_id)


@router.get("/{group_id}/my-share", response_model=SharePayload)
def get_my_share(group_id: int, user: CurrentUser, db: DbSession) -> SharePayload:
    """Return the member's new share while the group key is being created."""
    group = _load_group(db, group_id, user.id)

    if group.status is not GroupStatus.GENERATING:
        raise HTTPException(status.HTTP_409_CONFLICT, "Group is not generating a key")

    share = store.get_group_share(group.id, user.id)
    if share is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Share is no longer available")

    return SharePayload.model_validate_json(serialize_share(share))


@router.post("/{group_id}/shares/ack", status_code=status.HTTP_204_NO_CONTENT)
def acknowledge_share(
    group_id: int, user: CurrentUser, db: DbSession, background: BackgroundTasks
) -> None:
    """Mark the member's share as saved on their computer."""
    group = _load_group(db, group_id, user.id)
    if group.status is not GroupStatus.GENERATING:
        raise HTTPException(status.HTTP_409_CONFLICT, "Group is not generating a key")

    current_member = None
    for member in group.members:
        if member.user_id == user.id:
            current_member = member
            break

    if current_member is None or current_member.share_status is ShareStatus.SAVED:
        raise HTTPException(status.HTTP_409_CONFLICT, "Share already acknowledged")

    removed = store.remove_group_share(group.id, user.id)
    if not removed:
        raise HTTPException(status.HTTP_409_CONFLICT, "Share is no longer available")

    current_member.share_status = ShareStatus.SAVED
    db.flush()

    still_awaiting = db.scalar(
        select(func.count())
        .select_from(GroupMember)
        .where(
            GroupMember.group_id == group_id,
            GroupMember.share_status != ShareStatus.SAVED,
        )
    )

    if still_awaiting == 0:
        group.status = GroupStatus.ACTIVE
        db.commit()
        store.discard_group(group.id)
        background.add_task(cancel_key_creation_timeout, group.id)

        member_ids: list[int] = []
        for member in group.members:
            member_ids.append(member.user_id)
        _notify(background, member_ids, WsEventType.GROUP_ACTIVE, group.id)
    else:
        db.commit()
