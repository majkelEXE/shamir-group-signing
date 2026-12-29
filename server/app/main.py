"""FastAPI application entry point."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy import select
from sqlalchemy.orm import Session

from server.app.core.database import SessionLocal, init_db
from server.app.routers import auth, groups, sign_requests, users, ws
from server.app.core.seed import seed_users
from server.app.models import Group, GroupStatus, SignRequest, SignRequestStatus
from server.app.services.key_creation import cancel_all_key_creation_timeouts
from server.app.services.share_store import store


def _fail_interrupted_key_generations(db: Session) -> None:
    """Mark groups left in 'generating' as 'failed' after a server restart."""
    generating_groups = db.scalars(
        select(Group).where(Group.status == GroupStatus.GENERATING)
    ).all()

    if len(generating_groups) == 0:
        return

    for group in generating_groups:
        group.status = GroupStatus.FAILED

    db.commit()


def _fail_interrupted_sign_requests(db: Session) -> None:
    """Mark signing requests left in 'pending' as 'failed' after a server restart."""
    pending_requests = db.scalars(
        select(SignRequest).where(SignRequest.status == SignRequestStatus.PENDING)
    ).all()

    if len(pending_requests) == 0:
        return

    for sign_request in pending_requests:
        sign_request.status = SignRequestStatus.FAILED

    db.commit()


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    init_db()
    with SessionLocal() as db:
        seed_users(db)
        _fail_interrupted_key_generations(db)
        _fail_interrupted_sign_requests(db)
    yield
    cancel_all_key_creation_timeouts()
    store.clear()


app = FastAPI(title="SSS Group Signing Server", version="0.1.0", lifespan=lifespan)

for module in (auth, users, groups, sign_requests, ws):
    app.include_router(module.router)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
