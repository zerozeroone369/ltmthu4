"""WebSocket ConnectionManager & Realtime Push Helper (Thái - M09)."""
from __future__ import annotations

import asyncio
import json
from typing import Any, Dict

from fastapi import WebSocket


class ConnectionManager:
    def __init__(self) -> None:
        self.active_clients: Dict[str, WebSocket] = {}
        self._connections: Dict[str, list[WebSocket]] = {}
        self._loop: asyncio.AbstractEventLoop | None = None

    def set_event_loop(self, loop: asyncio.AbstractEventLoop | None) -> None:
        """Register the main server asyncio loop for thread-safe sync dispatch."""
        self._loop = loop

    async def connect(self, user_id: str, websocket: WebSocket) -> None:
        await websocket.accept()
        try:
            self._loop = asyncio.get_running_loop()
        except RuntimeError:
            pass
        uid = str(user_id)
        conns = self._connections.setdefault(uid, [])
        if all(existing is not websocket for existing in conns):
            conns.append(websocket)
        self.active_clients[uid] = websocket

    def disconnect(self, user_id: str, websocket: WebSocket | None = None) -> None:
        uid = str(user_id)
        if websocket is None:
            self._connections.pop(uid, None)
            self.active_clients.pop(uid, None)
            return

        conns = self._connections.get(uid)
        if conns is not None:
            remaining = [ws for ws in conns if ws is not websocket]
            if remaining:
                self._connections[uid] = remaining
                self.active_clients[uid] = remaining[-1]
            else:
                self._connections.pop(uid, None)
                self.active_clients.pop(uid, None)
        elif self.active_clients.get(uid) is websocket:
            self.active_clients.pop(uid, None)

    @staticmethod
    async def _send_ws_message(ws: WebSocket, serialized: str, fallback_data: dict[str, Any]) -> None:
        if hasattr(ws, "send_text"):
            await ws.send_text(serialized)
        else:
            await ws.send_json(fallback_data)

    async def send_notification(self, user_id: str, event_type: str, payload: dict) -> bool:
        uid = str(user_id)
        sockets = list(self._connections.get(uid, []))
        if not sockets:
            ws = self.active_clients.get(uid)
            if ws is not None:
                sockets = [ws]
        if not sockets:
            return False

        serialized = json.dumps({"event": event_type, "payload": payload}, ensure_ascii=False, default=str)
        fallback_data = json.loads(serialized)
        delivered = False
        for ws in sockets:
            try:
                await self._send_ws_message(ws, serialized, fallback_data)
                delivered = True
            except Exception:
                self.disconnect(uid, ws)
        return delivered

    def send_notification_sync(self, user_id: str, event_type: str, payload: dict) -> bool:
        """Thread-safe sync helper fallback to schedule a notification on the main loop."""
        uid = str(user_id)
        if not self._connections.get(uid) and uid not in self.active_clients:
            return False
        try:
            running = asyncio.get_running_loop()
            running.create_task(self.send_notification(uid, event_type, payload))
            return True
        except RuntimeError:
            pass
        loop = self._loop
        if loop is None or loop.is_closed() or not loop.is_running():
            return False
        try:
            asyncio.run_coroutine_threadsafe(self.send_notification(uid, event_type, payload), loop)
            return True
        except RuntimeError:
            return False


manager = ConnectionManager()
send_notification = manager.send_notification
