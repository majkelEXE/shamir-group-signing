"""Registry of open WebSocket connections used for notifications and presence."""

from collections.abc import Iterable

from fastapi import WebSocket

from server.app.schemas import WsEvent


class ConnectionHub:
    """Keep one open WebSocket per logged-in user.

    Until the hub is implemented nobody is online and notifications are dropped.
    Clients do not lose data that way: after an event they reload it over REST.
    """

    def __init__(self) -> None:
        self._connections: dict[int, WebSocket] = {}

    async def connect(self, user_id: int, websocket: WebSocket) -> None:
        """Accept the connection and register it, replacing an older one."""
        await websocket.accept()
        if user_id in self._connections:
            old_websocket = self._connections[user_id]
            try:
                await old_websocket.close()
            except Exception:
                pass   
        self._connections[user_id] = websocket
        others = []
        for other_id in self._connections:
            if other_id == user_id:
                continue
            others.append(other_id)
        event = WsEvent(type="user_online", user_id=user_id)
        await self.notify(others, event)

    async def disconnect(self, user_id: int) -> None:
        """Forget the user's connection."""
        if user_id not in self._connections:
            return
        
        del self._connections[user_id]

        others = []
        for other_id in self._connections:
            if other_id == user_id:
                continue
            others.append(other_id)
        event = WsEvent(type="user_offline", user_id=user_id)
        await self.notify(others, event)

        from server.app.services.key_creation import fail_generating_groups_for_user

        await fail_generating_groups_for_user(user_id)


    def is_online(self, user_id: int) -> bool:
        """Return True when the user has an open connection."""
        if user_id not in self._connections:
            return False
        return True

    async def notify(self, user_ids: Iterable[int], event: WsEvent) -> None:
        """Send the event to every listed user who is online and skip the rest."""
        message = event.model_dump_json()
        for user_id in set(user_ids):
            websocket = self._connections.get(user_id)
            if websocket is None:
                continue
            try:
                await websocket.send_text(message)
            except Exception:
                self._connections.pop(user_id, None)  # drop the connection on error


hub = ConnectionHub()
