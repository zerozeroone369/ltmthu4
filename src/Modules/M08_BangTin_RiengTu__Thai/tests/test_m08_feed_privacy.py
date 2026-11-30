"""Unit & integration tests for M08 (Feed, Privacy, Block/Unblock)."""
from __future__ import annotations

import tkinter as tk

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.Modules.M08_BangTin_RiengTu__Thai.Controllers import m08_controller
from src.Modules.M08_BangTin_RiengTu__Thai.Models import m08_model
from src.Modules.M08_BangTin_RiengTu__Thai.Views.m08_view import PRIVACY_LABELS, Module08View
from src.Shared.middlewares.auth_middleware import create_access_token


@pytest.fixture()
def m08_client(monkeypatch):
    app = FastAPI()
    app.include_router(m08_controller.router)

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
    headers = {"Authorization": f"Bearer {token}"}
    return TestClient(app), headers


def test_m08_status(m08_client):
    client, _ = m08_client
    res = client.get("/api/m08/status")
    assert res.status_code == 200
    assert res.json()["ok"] is True


def test_m08_feed_and_privacy_and_block(m08_client, monkeypatch):
    client, headers = m08_client

    monkeypatch.setattr(
        m08_controller.model,
        "get_feed",
        lambda user_id, scope_filter=None, limit=20, offset=0: [
            {"MaBaiViet": 10, "CapDo": "Lop", "NoiDung": "Bài lớp ưu tiên", "TacGia": "An"},
            {"MaBaiViet": 11, "CapDo": "Truong", "NoiDung": "Bài trường", "TacGia": "Admin"},
        ],
    )
    res_feed = client.get("/api/m08/feed", headers=headers)
    assert res_feed.status_code == 200
    assert len(res_feed.json()["items"]) == 2

    monkeypatch.setattr(
        m08_controller.model,
        "update_privacy_settings",
        lambda user_id, privacy: privacy,
    )
    res_priv = client.put(
        "/api/m08/privacy",
        headers=headers,
        json={"hienSdt": "BanBe", "hienEmail": "CongDong"},
    )
    assert res_priv.status_code == 200
    assert res_priv.json()["settings"]["hienSdt"] == "BanBe"

    monkeypatch.setattr(
        m08_controller.model,
        "block_user",
        lambda user_id, target_id: True,
    )
    res_blk = client.post("/api/m08/block/2", headers=headers)
    assert res_blk.status_code == 200
    assert res_blk.json()["status"] == "DaChan"

    monkeypatch.setattr(
        m08_controller.model,
        "unblock_user",
        lambda user_id, target_id: True,
    )
    res_unblk = client.delete("/api/m08/block/2", headers=headers)
    assert res_unblk.status_code == 200
    assert res_unblk.json()["status"] == "DaGoChan"


def test_m08_get_feed_handles_null_malop_fallback(monkeypatch):
    captured_sql: list[str] = []

    class _FakeCur:
        def execute(self, sql, _params=None):
            captured_sql.append(sql)

        def fetchall(self):
            return [{"item_type": "TinTruong", "item_id": 1}]

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

    class _FakeConn:
        def cursor(self):
            return _FakeCur()

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

    monkeypatch.setattr(m08_model, "get_conn", lambda: _FakeConn())
    rows = m08_model.get_feed(1, None, 20, 0)
    assert len(rows) == 1
    sql = captured_sql[0]
    assert 'LEFT JOIN "CongDong"' in sql
    assert 'cls."MaCongDong" IS NULL' in sql
    assert 'LEFT JOIN community_scope scope ON scope."MaCongDong" = p."MaCongDong"' in sql
    assert 'p."MaNguoiDung" = viewer."MaNguoiDung"' in sql


def test_m08_tkinter_view_smoke():
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("No GUI display available")
    root.withdraw()
    token_box = {"tok": ""}
    view = Module08View(
        root,
        server_url="http://127.0.0.1:8000",
        token_provider=lambda: token_box["tok"],
    )
    assert view is not None
    assert "ThongBao" in tuple(view.category_box["values"])
    assert view.privacy_vars["hienSdt"].get() == PRIVACY_LABELS["BanBe"]
    assert view.privacy_vars["hienEmail"].get() == PRIVACY_LABELS["CongDong"]

    sent_payloads = []
    view._request_async = lambda method, path, payload, cb: sent_payloads.append((method, path, payload))
    view.privacy_vars["hienSdt"].set(PRIVACY_LABELS["ChiMinhToi"])
    view.save_privacy()
    assert sent_payloads[-1] == (
        "PUT",
        "/api/m08/privacy",
        {"hienSdt": "ChiMinhToi", "hienEmail": "CongDong", "hienBaiViet": "CongDong"},
    )

    view.on_session_changed()
    assert "Access token" in view.status_var.get()
    root.update_idletasks()
    root.destroy()
