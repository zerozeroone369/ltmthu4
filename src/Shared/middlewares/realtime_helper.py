"""Trình quản lý kênh TCP Realtime thuần (đẩy tin nhắn & thông báo trực tiếp qua TCP Socket).

Hoạt động hoàn toàn đồng bộ, an toàn đa luồng (`threading.Lock`) — KHÔNG dùng WebSocket hay HTTP.
Mỗi Client mở kênh lắng nghe realtime sẽ đăng ký một adapter TCP Socket vào `manager`.
Khi bất kỳ mô đun nào (M03, M05, M06, M07, M09, M10) phát sinh sự kiện mới, `manager`
đóng gói sự kiện thành gói tin chuỗi TCP (`packet_type="EVENT"`) và ghi thẳng vào kênh ảo Client.
"""
from __future__ import annotations

import logging
from threading import Lock
from typing import Any, Protocol

logger = logging.getLogger(__name__)


class RealtimeChannel(Protocol):
    def send_event(self, event_type: str, payload: dict[str, Any]) -> None: ...
    def close(self, reason: str = "") -> None: ...


class TCPConnectionManager:
    """Quản lý tất cả các kết nối kênh ảo TCP Realtime theo từng `user_id`."""

    def __init__(self) -> None:
        self._lock = Lock()
        self.active_clients: dict[str, Any] = {}
        self._connections: dict[str, list[Any]] = {}

    def connect(self, user_id: str | int, channel: Any) -> None:
        uid = str(user_id)
        with self._lock:
            conns = self._connections.setdefault(uid, [])
            if all(existing is not channel for existing in conns):
                conns.append(channel)
            self.active_clients[uid] = channel

    def disconnect(self, user_id: str | int, channel: Any | None = None) -> None:
        uid = str(user_id)
        with self._lock:
            if channel is None:
                self._connections.pop(uid, None)
                self.active_clients.pop(uid, None)
                return
            conns = self._connections.get(uid)
            if conns is not None:
                remaining = [c for c in conns if c is not channel]
                if remaining:
                    self._connections[uid] = remaining
                    self.active_clients[uid] = remaining[-1]
                else:
                    self._connections.pop(uid, None)
                    self.active_clients.pop(uid, None)
            elif self.active_clients.get(uid) is channel:
                self.active_clients.pop(uid, None)

    def close_user_connections(self, user_id: str | int, reason: str = "Phiên làm việc đã kết thúc") -> int:
        """Chủ động đóng mọi kênh TCP Realtime của một người dùng (vd: bị khóa tài khoản / đổi mật khẩu)."""
        uid = str(user_id)
        with self._lock:
            channels = list(self._connections.pop(uid, []))
            active = self.active_clients.pop(uid, None)
            if active is not None and all(c is not active for c in channels):
                channels.append(active)
        closed = 0
        for ch in channels:
            try:
                if hasattr(ch, "close"):
                    ch.close(reason)
                closed += 1
            except Exception as exc:
                logger.debug("Bỏ qua lỗi đóng kênh TCP cho user %s: %s", uid, exc)
        return closed

    def disconnect_user_sync(self, user_id: str | int, code: int = 4003) -> bool:
        """Ngắt toàn bộ kết nối TCP Realtime của người dùng một cách an toàn đa luồng."""
        return self.close_user_connections(user_id, reason=f"Phiên chấm dứt ({code})") > 0

    def get_online_user_ids(self) -> list[int]:
        with self._lock:
            keys = set(self.active_clients.keys()) | {uid for uid, conns in self._connections.items() if conns}
        out: list[int] = []
        for k in keys:
            try:
                out.append(int(k))
            except (TypeError, ValueError):
                pass
        return sorted(out)

    def is_user_online(self, user_id: str | int) -> bool:
        uid = str(user_id)
        with self._lock:
            return bool(self._connections.get(uid)) or uid in self.active_clients

    def send_notification(self, user_id: str | int, event_type: str, payload: dict[str, Any]) -> bool:
        """Gửi trực tiếp 1 sự kiện realtime qua tất cả kênh TCP đang mở của `user_id`."""
        uid = str(user_id)
        with self._lock:
            channels = list(self._connections.get(uid, []))
            if not channels:
                ch = self.active_clients.get(uid)
                if ch is not None:
                    channels = [ch]
        if not channels:
            return False

        delivered = False
        stale: list[Any] = []
        for ch in channels:
            try:
                if hasattr(ch, "send_event"):
                    ch.send_event(event_type, payload)
                elif callable(ch):
                    ch(event_type, payload)
                delivered = True
            except Exception as exc:
                logger.debug("Gửi gói tin TCP realtime thất bại cho user %s: %s", uid, exc)
                stale.append(ch)
        for ch in stale:
            self.disconnect(uid, ch)
        return delivered

    def broadcast_event(
        self,
        event_type: str,
        payload: dict[str, Any],
        *,
        exclude_user_id: str | int | None = None,
    ) -> int:
        excluded = str(exclude_user_id) if exclude_user_id is not None else None
        with self._lock:
            target_uids = [uid for uid in list(self.active_clients.keys()) if uid != excluded]
        sent = 0
        for uid in target_uids:
            if self.send_notification(uid, event_type, payload):
                sent += 1
        return sent


manager = TCPConnectionManager()


def send_notification(user_id: int | str, event_type: str, payload: dict[str, Any]) -> bool:
    """Hàm tiện ích gửi sự kiện realtime qua TCP Socket."""
    return manager.send_notification(str(user_id), event_type, payload)
