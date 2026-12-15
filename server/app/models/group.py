"""Signing groups and their members."""

from datetime import datetime

from sqlalchemy import ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from server.app.core.database import Base
from server.app.models.enums import GroupStatus, InvitationStatus, ShareStatus
from server.app.models.types import UtcDateTime, str_enum, utc_now
from server.app.models.user import User


class Group(Base):
    __tablename__ = "groups"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(128), unique=True)
    threshold: Mapped[int]
    public_key_pem: Mapped[str | None] = mapped_column(Text)
    key_id: Mapped[str | None] = mapped_column(String(64))
    status: Mapped[GroupStatus] = mapped_column(
        str_enum(GroupStatus), default=GroupStatus.PROPOSED
    )
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=utc_now)

    creator: Mapped[User] = relationship()
    members: Mapped[list["GroupMember"]] = relationship(back_populates="group")


class GroupMember(Base):
    __tablename__ = "group_members"
    __table_args__ = (UniqueConstraint("group_id", "share_x"),)

    group_id: Mapped[int] = mapped_column(ForeignKey("groups.id"), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    invitation_status: Mapped[InvitationStatus] = mapped_column(
        str_enum(InvitationStatus), default=InvitationStatus.PENDING
    )
    share_x: Mapped[str | None] = mapped_column(String(64))
    share_status: Mapped[ShareStatus] = mapped_column(
        str_enum(ShareStatus), default=ShareStatus.AWAITING
    )

    group: Mapped[Group] = relationship(back_populates="members")
    user: Mapped[User] = relationship()
