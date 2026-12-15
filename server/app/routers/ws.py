"""WebSocket notifications."""

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, status

from server.app.core.database import DbSession
from server.app.core.security import user_from_token
from server.app.services.notifications import hub

router = APIRouter(tags=["notifications"])


@router.websocket("/ws")
async def notifications(websocket: WebSocket, db: DbSession) -> None:
    """Authenticate with the bearer JWT from the Authorization header and send events."""
    auth_header = websocket.headers.get("authorization")
    if auth_header is None or not auth_header.startswith("Bearer "):
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    token = auth_header.removeprefix("Bearer ")
    user = user_from_token(token, db)
    if user is None:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    await hub.connect(user.id, websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        await hub.disconnect(user.id)
