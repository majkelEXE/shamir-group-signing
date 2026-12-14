"""Timeout and failure handling for group key generation."""

import asyncio

import anyio
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from server.app.core.config import settings
from server.app.core.database import SessionLocal
from server.app.models import Group, GroupMember, GroupStatus
from server.app.schemas import WsEvent, WsEventType
from server.app.services.notifications import hub
from server.app.services.share_store import store

_active_timeouts: dict[int, asyncio.Task[None]] = {}


async def fail_key_generation(group_id: int, expected_key_id: str | None = None) -> None:
    """Abort an in-progress key generation, clear its shares from RAM and notify members."""
    current_task = asyncio.current_task()
    if group_id in _active_timeouts:
        saved_task = _active_timeouts[group_id]
        if saved_task is not current_task:
            saved_task.cancel()
        del _active_timeouts[group_id]

    member_ids: list[int] = []
    with SessionLocal() as db:
        group = db.scalar(
            select(Group)
            .where(Group.id == group_id)
            .options(selectinload(Group.members))
        )

        if group is None or group.status is not GroupStatus.GENERATING:
            return

        if expected_key_id is not None and group.key_id != expected_key_id:
            return

        group.status = GroupStatus.FAILED
        for member in group.members:
            member_ids.append(member.user_id)
        db.commit()

    store.discard_group(group_id)
    event = WsEvent(type=WsEventType.GROUP_FAILED, group_id=group_id)
    await hub.notify(member_ids, event)


async def _wait_and_fail(group_id: int, expected_key_id: str, timeout_seconds: float) -> None:
    """Sleep for the configured timeout and fail the group if generation has not completed."""
    try:
        await asyncio.sleep(timeout_seconds)
    except asyncio.CancelledError:
        return

    await fail_key_generation(group_id, expected_key_id=expected_key_id)


async def start_key_creation_timeout(group_id: int, key_id: str) -> None:
    """Start a background timeout task for a group's key generation attempt."""
    cancel_key_creation_timeout(group_id)
    timeout_seconds = settings.key_creation_timeout_seconds
    task = asyncio.create_task(_wait_and_fail(group_id, key_id, timeout_seconds))
    _active_timeouts[group_id] = task


def cancel_key_creation_timeout(group_id: int) -> None:
    """Cancel the active timeout task for a group, if any."""
    if group_id in _active_timeouts:
        task = _active_timeouts[group_id]
        task.cancel()
        del _active_timeouts[group_id]


def cancel_all_key_creation_timeouts() -> None:
    """Cancel all active key generation timeouts during server shutdown."""
    for task in _active_timeouts.values():
        task.cancel()
    _active_timeouts.clear()


async def fail_generating_groups_for_user(user_id: int) -> None:
    """Fail every generating group that includes a user who just disconnected."""
    with anyio.CancelScope(shield=True):
        with SessionLocal() as db:
            group_ids = list(
                db.scalars(
                    select(Group.id)
                    .join(GroupMember)
                    .where(
                        GroupMember.user_id == user_id,
                        Group.status == GroupStatus.GENERATING,
                    )
                ).all()
            )

        for group_id in group_ids:
            await fail_key_generation(group_id)
