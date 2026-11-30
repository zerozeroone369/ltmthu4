"""Unit & integration tests for M09 (Chat, Notifications, WebSocket /ws)."""
from __future__ import annotations

import json
import tkinter as tk
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

import server
from src.Modules.M09_Chat_ThongBao_Realtime__Thai.Controllers import m09_controller
from src.Modules.M09_Chat_ThongBao_Realtime__Thai.Models import m09_model
from src.Modules.M09_Chat_ThongBao_Realtime__Thai.Views.m09_view import Module09View
from src.Shared.middlewares.auth_middleware import create_access_token


@pytest.fixture()
def m09_headers(monkeypatch):
    monkeypatch.setattr(
        "src.Shared.middlewares.auth_middleware.fetch_active_user_auth_state",
        lambda uid: {
            "MaNguoiDung": uid,
            "TrangThai": "HoatDong",
            "VaiTro": "SinhVien",
            "Email": f"sv{uid}@dau.edu.vn",
            "HoTen": f"Sinh vien {uid}",
            "MaLop": 5,
        },
    )
    token, _ = create_access_token(1, "sv1@dau.edu.vn", "SinhVien")
    return token, {"Authorization": f"Bearer {token}"}


def test_m09_rest_chat_and_notifications(m09_headers, monkeypatch):
    _, headers = m09_headers
    client = TestClient(server.app)

    res_status = client.get("/api/m09/status")
    assert res_status.status_code == 200
    assert res_status.json()["ok"] is True

    monkeypatch.setattr(
        m09_controller.model,
        "create_message",
        lambda user_id, content, recipient_id=None, group_id=None: (
            {"MaTinNhan": 100, "MaNguoiGui": user_id, "MaNguoiNhan": recipient_id, "NoiDung": content},
            [user_id, recipient_id] if recipient_id else [user_id],
        ),
    )
    res_send = client.post(
        "/api/m09/chat/send",
        headers=headers,
        json={"recipient_id": 2, "content": "Xin chào từ M09"},
    )
    assert res_send.status_code == 200
    assert res_send.json()["message"]["MaTinNhan"] == 100

    monkeypatch.setattr(
        m09_controller.model,
        "list_notifications",
        lambda user_id, unread_only=False, limit=50, offset=0: [
            {"MaThongBao": 1, "LoaiThongBao": "TIN_NHAN", "NoiDung": "Có tin nhắn mới", "DaDoc": False}
        ],
    )
    res_notifs = client.get("/api/m09/notifications", headers=headers)
    assert res_notifs.status_code == 200
    assert len(res_notifs.json()["items"]) == 1

    monkeypatch.setattr(
        m09_controller.model,
        "mark_notification_read",
        lambda user_id, nid: {"MaThongBao": nid, "DaDoc": True},
    )
    res_read = client.put("/api/m09/notifications/1/read", headers=headers)
    assert res_read.status_code == 200
    assert res_read.json()["notification"]["DaDoc"] is True


def test_m09_websocket_auth_and_chat_message(m09_headers, monkeypatch):
    token, headers = m09_headers
    client = TestClient(server.app)

    # Without token -> rejected
    with pytest.raises(WebSocketDisconnect), client.websocket_connect("/ws"):
        pass

    monkeypatch.setattr(
        m09_controller.model,
        "create_message",
        lambda user_id, content, recipient_id=None, group_id=None: (
            {"MaTinNhan": 101, "MaNguoiGui": user_id, "MaNguoiNhan": recipient_id, "NoiDung": content},
            [user_id, recipient_id] if recipient_id else [user_id],
        ),
    )

    with client.websocket_connect("/ws", headers=headers) as ws:
        evt_conn = ws.receive_json()
        assert evt_conn["event"] == "connected"
        assert evt_conn["payload"]["user_id"] == 1

        ws.send_json({"event": "chat_message", "payload": {"recipient_id": 2, "content": "Ping WS"}})
        evt_ack = ws.receive_json()
        assert evt_ack["event"] == "ack"
        assert evt_ack["payload"]["MaTinNhan"] == 101


def test_m09_model_serializes_datetime_for_json(monkeypatch):
    now = datetime(2026, 11, 30, 12, 0, tzinfo=UTC)

    class _FakeCur:
        def __init__(self):
            self._last_sql = ""

        def execute(self, sql, _params=None):
            self._last_sql = sql

        def fetchone(self):
            if 'INSERT INTO "TinNhan"' in self._last_sql:
                return {
                    "MaTinNhan": 1,
                    "MaNguoiGui": 1,
                    "MaNguoiNhan": 2,
                    "MaNhomHoc": None,
                    "NoiDung": "Hi",
                    "DaDoc": False,
                    "ThoiGianGui": now,
                }
            if 'INSERT INTO "ThongBao"' in self._last_sql:
                return {
                    "MaThongBao": 5,
                    "MaNguoiNhan": 2,
                    "MaNguoiThucHien": 1,
                    "LoaiThongBao": "TIN_NHAN",
                    "NoiDung": "New msg",
                    "LienKet": None,
                    "DaDoc": False,
                    "NgayTao": now,
                }
            if 'SELECT 1 FROM "NguoiDung"' in self._last_sql:
                return {"ok": 1}
            if 'SELECT "HoTen"' in self._last_sql:
                return {"HoTen": "Sinh viên 1"}
            return {"blocked": False}

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

    class _FakeConn:
        def cursor(self):
            return _FakeCur()

        def commit(self):
            return None

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

    monkeypatch.setattr(m09_model, "get_conn", lambda: _FakeConn())
    msg, _ = m09_model.create_message(1, "Hi", recipient_id=2)
    assert isinstance(msg["ThoiGianGui"], str)
    assert json.loads(json.dumps(msg))["ThoiGianGui"] == now.isoformat()

    notif = m09_model.create_notification(2, 1, "TIN_NHAN", "New msg")
    assert isinstance(notif["NgayTao"], str)
    assert json.loads(json.dumps(notif))["NgayTao"] == now.isoformat()


def test_m09_tkinter_view_smoke():
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("No GUI display available")
    root.withdraw()
    view = Module09View(root, server_url="http://127.0.0.1:8000")
    assert view is not None

    view._ws_connected = True
    view._handle_ws_event({"event": "error", "payload": {"detail": "Bad payload"}})
    assert view._ws_connected is True

    view._handle_ws_event(
        {"event": "ack", "payload": {"MaTinNhan": 101, "MaNguoiGui": 1, "NoiDung": "Ping WS"}}
    )
    assert "Ping WS" in view.chat_text.get("1.0", "end")

    view.load_notifications = lambda: None
    view._handle_ws_event({"event": "campus_post", "payload": {"content": "Học bổng mới"}})
    assert "Học bổng mới" in view.status_var.get()

    view._handle_ws_event({"event": "join_request", "payload": {"content": "Xin vào nhóm"}})
    assert "Xin vào nhóm" in view.status_var.get()

    view._handle_ws_event({"event": "disconnected", "payload": {}})
    assert view._ws_connected is False

    view.on_session_changed()
    root.update_idletasks()
    root.destroy()
