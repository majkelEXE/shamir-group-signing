"""Client-side views of the server data.

Field names and status values follow server/app/schemas/ and server/app/models/.
"""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from pathlib import Path


class GroupStatus(StrEnum):
    PROPOSED = "proposed"
    DECLINED = "declined"
    READY = "ready"
    GENERATING = "generating"
    ACTIVE = "active"
    FAILED = "failed"


class InvitationStatus(StrEnum):
    PENDING = "pending"
    ACCEPTED = "accepted"
    DECLINED = "declined"


class ShareStatus(StrEnum):
    AWAITING = "awaiting"
    SAVED = "saved"


class SignRequestStatus(StrEnum):
    PENDING = "pending"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    EXPIRED = "expired"


class Decision(StrEnum):
    APPROVED = "approved"
    REJECTED = "rejected"


class SignRequestRole(StrEnum):
    INCOMING = "incoming"
    MINE = "mine"


class NotificationType(StrEnum):
    GROUP_INVITATION = "group_invitation"
    GROUP_DECLINED = "group_declined"
    GROUP_READY = "group_ready"
    SHARE_READY = "share_ready"
    GROUP_ACTIVE = "group_active"
    GROUP_FAILED = "group_failed"
    SIGN_REQUEST_NEW = "sign_request_new"
    SIGN_REQUEST_APPROVAL = "sign_request_approval"
    SIGN_REQUEST_REJECTED = "sign_request_rejected"
    SIGN_REQUEST_COMPLETED = "sign_request_completed"
    SIGN_REQUEST_CANCELLED = "sign_request_cancelled"
    USER_ONLINE = "user_online"
    USER_OFFLINE = "user_offline"


@dataclass(frozen=True)
class User:
    id: int
    username: str
    online: bool


@dataclass(frozen=True)
class GroupMember:
    user_id: int
    username: str
    invitation_status: InvitationStatus
    share_status: ShareStatus


@dataclass(frozen=True)
class GroupSummary:
    id: int
    name: str
    threshold: int
    member_count: int
    status: GroupStatus
    created_by: int
    created_by_username: str
    my_invitation_status: InvitationStatus
    my_share_status: ShareStatus
    created_at: datetime


@dataclass(frozen=True)
class GroupDetail(GroupSummary):
    public_key_pem: str | None
    key_id: str | None
    members: tuple[GroupMember, ...]


@dataclass(frozen=True)
class SignResponse:
    user_id: int
    username: str
    decision: Decision
    reason: str | None
    created_at: datetime


@dataclass(frozen=True)
class SignRequestSummary:
    id: int
    group_id: int
    group_name: str
    initiator_id: int
    initiator_username: str
    doc_name: str
    doc_sha256: str
    status: SignRequestStatus
    threshold: int
    approvals: int
    rejections: int
    my_decision: Decision | None
    created_at: datetime


@dataclass(frozen=True)
class SignRequestDetail(SignRequestSummary):
    doc_content: bytes
    responses: tuple[SignResponse, ...]


@dataclass(frozen=True)
class Notification:
    """Short WebSocket message; the client then refreshes data over REST."""

    type: NotificationType
    group_id: int | None = None
    request_id: int | None = None
    user_id: int | None = None


@dataclass(frozen=True)
class LocalShare:
    """Plaintext metadata of an encrypted share file on this computer."""

    label: str
    key_id: str
    path: Path
