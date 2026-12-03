"""Unit & integration tests for M09 (Chat, Notifications & Standalone TCP Realtime Stream)."""
from __future__ import annotations

import json
import tkinter as tk
from datetime import UTC, datetime

import pytest

from src.Modules.M09_Chat_ThongBao_Realtime__Thai.Controllers import m09_controller
from src.Modules.M09_Chat_ThongBao_Realtime__Thai.Models import m09_model
from src.Modules.M09_Chat_ThongBao_Realtime__Thai.Views.m09_view import Module09View
from src.Shared.middlewares.auth_middleware import create_access_token
from src.Shared.tcp_test_client import TCPTestClient


def _recv_event_wait(stream, timeout_sec: float = 3.0) -> dict:
    import time

    deadline = time.monotonic() + timeout_sec
    while time.monotonic() < deadline:
        ev = stream.recv_event(timeout=0.15)
        if ev is not None:
            return ev
    raise AssertionError("Hết thời gian chờ sự kiện TCP Realtime.")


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


def test_m09_tcp_chat_and_notifications(m09_headers, monkeypatch):
    _, headers = m09_headers
    with TCPTestClient() as client:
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
            json={"recipient_id": 2, "content": "Xin chào từ M09 TCP"},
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


def test_m09_tcp_realtime_auth_and_chat_message(m09_headers, monkeypatch):
    token, _ = m09_headers
    with TCPTestClient() as client:
        # Empty token -> rejected with auth_error
        with client.open_stream("") as bad_stream:
            err_evt = _recv_event_wait(bad_stream)
            assert err_evt["event"] == "auth_error"

        monkeypatch.setattr(
            m09_controller.model,
            "create_message",
            lambda user_id, content, recipient_id=None, group_id=None: (
                {"MaTinNhan": 101, "MaNguoiGui": user_id, "MaNguoiNhan": recipient_id, "NoiDung": content},
                [user_id, recipient_id] if recipient_id else [user_id],
            ),
        )

        with client.open_stream(token) as s1:
            evt_conn = _recv_event_wait(s1)
            assert evt_conn["event"] == "connected"
            assert evt_conn["payload"]["user_id"] == 1

            s1.send_event_packet({"event": "chat_message", "payload": {"recipient_id": 2, "content": "Ping TCP"}})
            evt_ack = _recv_event_wait(s1)
            assert evt_ack["event"] == "ack"
            assert evt_ack["payload"]["MaTinNhan"] == 101


def test_m09_tcp_realtime_presence_and_typing_relay(m09_headers):
    tok1, _ = m09_headers
    tok2, _ = create_access_token(2, "sv2@dau.edu.vn", "SinhVien")

    with TCPTestClient() as client:
        with client.open_stream(tok1) as s1:
            c1 = _recv_event_wait(s1)
            assert c1["event"] == "connected"
            assert 1 in c1["payload"]["online_user_ids"]

            with client.open_stream(tok2) as s2:
                c2 = _recv_event_wait(s2)
                assert c2["event"] == "connected"
                assert {1, 2}.issubset(set(c2["payload"]["online_user_ids"]))

                p_on = _recv_event_wait(s1)
                assert p_on == {"event": "presence", "payload": {"user_id": 2, "online": True}}

                s2.send_event_packet(
                    {
                        "event": "typing",
                        "payload": {"recipient_id": 1, "sender_name": "Sinh viên 2", "is_typing": True},
                    }
                )
                t_evt = _recv_event_wait(s1)
                assert t_evt["event"] == "typing"
                assert t_evt["payload"]["user_id"] == 2
                assert t_evt["payload"]["is_typing"] is True
                assert t_evt["payload"]["sender_name"] == "Sinh viên 2"

            p_off = _recv_event_wait(s1)
            assert p_off == {"event": "presence", "payload": {"user_id": 2, "online": False}}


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
    toasts: list[tuple] = []
    view = Module09View(
        root,
        server_url="127.0.0.1:9000",
        get_current_user=lambda: {"MaNguoiDung": 1, "HoTen": "Sinh viên 1"},
        on_realtime_toast=lambda title, msg, **kw: toasts.append((title, msg, kw)),
    )
    assert view is not None

    view._handle_ws_event({"event": "connected", "payload": {"user_id": 1, "online_user_ids": [1, 2]}})
    assert view._ws_connected is True
    assert 2 in view._online_user_ids

    view.load_history = lambda: None
    view.open_conversation("user", 2, "Sinh viên 2")
    assert "trực tuyến" in view.conv_sub_lbl.cget("text").lower()

    # Typing indicator on active conversation
    view._handle_ws_event({"event": "typing", "payload": {"user_id": 2, "group_id": None, "is_typing": True}})
    assert "đang nhập" in view.conv_sub_lbl.cget("text").lower()
    view._handle_ws_event({"event": "typing", "payload": {"user_id": 2, "group_id": None, "is_typing": False}})
    assert "trực tuyến" in view.conv_sub_lbl.cget("text").lower()

    # Presence offline updates subtitle
    view._handle_ws_event({"event": "presence", "payload": {"user_id": 2, "online": False}})
    assert 2 not in view._online_user_ids
    assert "ngoại tuyến" in view.conv_sub_lbl.cget("text").lower()

    # Incoming chat from another conversation fires toast
    view._handle_ws_event(
        {
            "event": "chat_message",
            "payload": {"MaTinNhan": 102, "MaNguoiGui": 3, "MaNguoiNhan": 1, "sender_name": "SV 3", "NoiDung": "Chào bạn"},
        }
    )
    assert len(toasts) == 1
    assert "SV 3" in toasts[0][0]
    assert toasts[0][2]["target_id"] == 3

    view._handle_ws_event({"event": "error", "payload": {"detail": "Bad payload"}})
    assert view._ws_connected is True

    view._handle_ws_event(
        {"event": "ack", "payload": {"MaTinNhan": 101, "MaNguoiGui": 1, "MaNguoiNhan": 2, "NoiDung": "Ping WS"}}
    )
    assert "Ping WS" in view.chat_text.get("1.0", "end")

    # H1: send_message always targets active conversation even if target_id_var changed without clicking "Mở"
    view.target_id_var.set("999")
    view.message_var.set("Gửi đúng hội thoại đang mở")
    view.send_message()
    queued = view._outgoing.get_nowait()
    assert queued["payload"]["recipient_id"] == 2
    assert queued["payload"]["content"] == "Gửi đúng hội thoại đang mở"

    # H2: switching conversation clears previous chat log immediately
    view.open_conversation("user", 3, "Sinh viên 3")
    assert "Ping WS" not in view.chat_text.get("1.0", "end")

    view.load_notifications = lambda: None
    view._handle_ws_event({"event": "campus_post", "payload": {"content": "Học bổng mới"}})
    assert "Học bổng mới" in view.status_var.get()
    assert any("Tin Campus" in t[0] for t in toasts)

    view._handle_ws_event({"event": "join_request", "payload": {"content": "Xin vào nhóm"}})
    assert "Xin vào nhóm" in view.status_var.get()

    view._handle_ws_event({"event": "disconnected", "payload": {}})
    assert view._ws_connected is False
    assert len(view._online_user_ids) == 0

    view.on_session_changed()
    root.update_idletasks()
    root.destroy()
