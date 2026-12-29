"""Sample data shown in the views until they load it from the server."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from hashlib import sha256
from pathlib import Path

from client.app.core.session import Session
from client.app.models import (
    Decision,
    GroupDetail,
    GroupMember,
    GroupStatus,
    InvitationStatus,
    LocalShare,
    ShareStatus,
    SignRequestDetail,
    SignRequestStatus,
    SignResponse,
    User,
)

_OTHER_USERNAMES = ("maciej", "piotr", "mateusz", "michal")


@dataclass(frozen=True)
class DemoData:
    users: tuple[User, ...]
    groups: tuple[GroupDetail, ...]
    shares: tuple[LocalShare, ...]
    incoming_requests: tuple[SignRequestDetail, ...]
    my_requests: tuple[SignRequestDetail, ...]


def _key_id(group_name: str) -> str:
    return sha256(group_name.encode()).hexdigest()


def build_demo_data(session: Session) -> DemoData:
    """Build a consistent set of groups, shares and requests around the logged-in user."""
    me = User(session.user_id, session.username, online=True)
    others = [name for name in _OTHER_USERNAMES if name != session.username][:3]
    a, b, c = (User(index, name, online=index != 3) for index, name in enumerate(others, start=1))
    users = (me, a, b, c)

    accepted, invited = InvitationStatus.ACCEPTED, InvitationStatus.PENDING
    saved, awaiting = ShareStatus.SAVED, ShareStatus.AWAITING

    def member(user: User, invitation: InvitationStatus, share: ShareStatus) -> GroupMember:
        return GroupMember(user.id, user.username, invitation, share)

    def make_group(
        group_id: int,
        name: str,
        threshold: int,
        status: GroupStatus,
        founder: User,
        members: tuple[GroupMember, ...],
        day: int,
    ) -> GroupDetail:
        mine = next(m for m in members if m.user_id == me.id)
        has_key = status in (GroupStatus.GENERATING, GroupStatus.ACTIVE)
        return GroupDetail(
            id=group_id,
            name=name,
            threshold=threshold,
            member_count=len(members),
            status=status,
            created_by=founder.id,
            created_by_username=founder.username,
            my_invitation_status=mine.invitation_status,
            my_share_status=mine.share_status,
            created_at=datetime(2026, 11, day, 10, 0),
            public_key_pem=None,
            key_id=_key_id(name) if has_key else None,
            members=members,
        )

    board = make_group(
        1, "Zarząd", 2, GroupStatus.ACTIVE, a,
        (member(a, accepted, saved), member(me, accepted, saved), member(b, accepted, saved)),
        day=1,
    )
    project = make_group(
        2, "Projekt kryptografia", 3, GroupStatus.ACTIVE, me,
        tuple(member(user, accepted, saved) for user in users),
        day=1,
    )
    accounting = make_group(
        3, "Księgowość", 2, GroupStatus.PROPOSED, b,
        (member(b, accepted, awaiting), member(me, invited, awaiting), member(c, invited, awaiting)),
        day=3,
    )
    it = make_group(
        4, "Dział IT", 2, GroupStatus.READY, me,
        (member(me, accepted, awaiting), member(a, accepted, awaiting), member(c, accepted, awaiting)),
        day=3,
    )
    audit = make_group(
        5, "Audyt", 2, GroupStatus.GENERATING, a,
        (member(a, accepted, saved), member(me, accepted, awaiting), member(b, accepted, awaiting)),
        day=4,
    )
    hr = make_group(
        6, "Kadry", 2, GroupStatus.FAILED, me,
        (member(me, accepted, awaiting), member(b, accepted, awaiting)),
        day=4,
    )

    share_dir = Path.home() / "udzialy"
    shares = (
        LocalShare("Komputer domowy", board.key_id, share_dir / "zarzad.share.json"),
        LocalShare("Laptop", project.key_id, share_dir / "projekt.share.json"),
    )

    def make_request(
        request_id: int,
        group: GroupDetail,
        doc_name: str,
        text: str,
        status: SignRequestStatus,
        approved_by: tuple[User, ...],
        rejected_by: tuple[tuple[User, str | None], ...] = (),
        tampered: bool = False,
    ) -> SignRequestDetail:
        """Build a request sent by the first user who approved it."""
        initiator = approved_by[0]
        content = text.encode()
        digest = sha256(content + b"!" if tampered else content).hexdigest()
        created_at = datetime(2026, 11, 4, 8 + request_id, 15)
        decisions = [
            *((user, Decision.APPROVED, None) for user in approved_by),
            *((user, Decision.REJECTED, reason) for user, reason in rejected_by),
        ]
        my_decision: Decision | None = None
        for user, decision, _reason in decisions:
            if user.id == me.id:
                my_decision = decision
                break
        return SignRequestDetail(
            id=request_id,
            group_id=group.id,
            group_name=group.name,
            initiator_id=initiator.id,
            initiator_username=initiator.username,
            doc_name=doc_name,
            doc_sha256=digest,
            status=status,
            threshold=group.threshold,
            approvals=len(approved_by),
            rejections=len(rejected_by),
            my_decision=my_decision,
            created_at=created_at,
            doc_content=content,
            responses=tuple(
                SignResponse(
                    user.id, user.username, decision, reason,
                    created_at + timedelta(minutes=17 * index),
                )
                for index, (user, decision, reason) in enumerate(decisions)
            ),
        )

    pending, completed = SignRequestStatus.PENDING, SignRequestStatus.COMPLETED
    incoming = (
        make_request(1, board, "umowa_najmu.txt",
                     "Umowa najmu lokalu nr 12.\nCzynsz: 2500 zł miesięcznie.\n", pending, (a,)),
        make_request(2, project, "faktura_2026_11.txt",
                     "Faktura 11/2026\nKwota: 1230,00 zł\n", pending, (b,), tampered=True),
        make_request(5, project, "oferta.txt", "Oferta współpracy na rok 2027.\n",
                     completed, (c, me, b)),
        make_request(6, board, "aneks.txt", "Aneks nr 1 do umowy.\n",
                     SignRequestStatus.CANCELLED, (a,)),
        make_request(7, project, "zamowienie.txt", "Zamówienie sprzętu.\n",
                     SignRequestStatus.FAILED, (b,), ((a, "Zła specyfikacja"), (c, None))),
    )
    mine = (
        make_request(3, project, "regulamin.txt", "Regulamin pracowni.\n", pending, (me, a)),
        make_request(4, board, "protokol.txt", "Protokół z zebrania zarządu.\n",
                     completed, (me, b)),
    )

    return DemoData(users, (board, project, accounting, it, audit, hr), shares, incoming, mine)
