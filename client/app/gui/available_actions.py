"""What the logged-in user can do with a group or a signing request in its current state."""

from client.app.models import (
    GroupDetail,
    GroupStatus,
    InvitationStatus,
    ShareStatus,
    SignRequestDetail,
    SignRequestStatus,
)


def can_answer_invitation(group: GroupDetail) -> bool:
    return (
        group.status is GroupStatus.PROPOSED
        and group.my_invitation_status is InvitationStatus.PENDING
    )


def can_generate_key(group: GroupDetail, user_id: int) -> bool:
    return group.created_by == user_id and group.status in (
        GroupStatus.READY,
        GroupStatus.FAILED,
    )


def can_save_share(group: GroupDetail) -> bool:
    return (
        group.status is GroupStatus.GENERATING
        and group.my_share_status is ShareStatus.AWAITING
    )


def needs_action(group: GroupDetail, user_id: int) -> bool:
    """Return True when the group waits for a step that only this user can take."""
    return (
        can_answer_invitation(group)
        or can_generate_key(group, user_id)
        or can_save_share(group)
    )


def can_decide(request: SignRequestDetail, user_id: int) -> bool:
    """Return True until the user approves or rejects; sending a request approves it."""
    return request.status is SignRequestStatus.PENDING and all(
        response.user_id != user_id for response in request.responses
    )
