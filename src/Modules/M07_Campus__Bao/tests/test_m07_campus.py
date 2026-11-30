"""Automated unit & API tests for M7: Campus News (Bảo)."""
from __future__ import annotations

import gc
import json
import socket
import tempfile
import threading
import time
import tkinter as tk
import unittest
import urllib.error
import urllib.request
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import uvicorn
from fastapi import FastAPI

from src.Modules.M07_Campus__Bao.Controllers.m07_controller import router
from src.Modules.M07_Campus__Bao.Models import m07_model, m07_permissions
from src.Modules.M07_Campus__Bao.Models.m07_model import CampusDomainError
from src.Modules.M07_Campus__Bao.Views.m07_view import Module07View
from src.Modules.M10_QuanTri_KiemDuyet__TuAnh.Views.m10_view import Module10View
from src.Shared.middlewares import auth_middleware


class FakeM07Repo:
    """In-memory repository simulating CongDong, NguoiDung, TinTruong, and ThongBao."""

    def __init__(self) -> None:
        now = datetime.now(UTC)
        self.communities = {
            1: {"MaCongDong": 1, "MaCongDongCha": None, "KyHieu": "CNTT-DEMO", "TenCongDong": "Đại học CNTT", "CapDo": "Truong", "TrangThai": "DangHoatDong"},
            2: {"MaCongDong": 2, "MaCongDongCha": 1, "KyHieu": "CNTT", "TenCongDong": "Khoa CNTT", "CapDo": "Khoa", "TrangThai": "DangHoatDong"},
            5: {"MaCongDong": 5, "MaCongDongCha": 2, "KyHieu": "D22CQCN01", "TenCongDong": "Lớp D22CQCN01", "CapDo": "Lop", "TrangThai": "DangHoatDong"},
            6: {"MaCongDong": 6, "MaCongDongCha": 1, "KyHieu": "KT", "TenCongDong": "Khoa Kinh tế", "CapDo": "Khoa", "TrangThai": "DangHoatDong"},
        }
        self.users = {
            1: {"MaNguoiDung": 1, "HoTen": "Admin Tú Anh", "Email": "admin@dau.edu.vn", "VaiTro": "QuanTriVien", "MaLop": 5, "TrangThai": "HoatDong"},
            2: {"MaNguoiDung": 2, "HoTen": "Bảo Sinh viên", "Email": "bao@dau.edu.vn", "VaiTro": "SinhVien", "MaLop": 5, "TrangThai": "HoatDong"},
            3: {"MaNguoiDung": 3, "HoTen": "Sinh viên Khác Khoa", "Email": "kt@dau.edu.vn", "VaiTro": "SinhVien", "MaLop": 6, "TrangThai": "HoatDong"},
        }
        self.news: dict[int, dict] = {
            10: {
                "MaTinTruong": 10,
                "MaQuanTriVien": 1,
                "MaCongDong": 1,
                "DanhMuc": "HocBong",
                "TieuDe": "Học bổng khuyến khích học tập 2026",
                "NoiDung": "Sinh viên nộp hồ sơ trước cuối tháng.",
                "NgayHetHan": now + timedelta(days=15),
                "TrangThai": "CongBo",
                "NgayDang": now - timedelta(hours=2),
            },
            11: {
                "MaTinTruong": 11,
                "MaQuanTriVien": 1,
                "MaCongDong": 5,
                "DanhMuc": "SuKien",
                "TieuDe": "Seminar Lập trình mạng",
                "NoiDung": "Chia sẻ kiến thức Socket & FastAPI.",
                "NgayHetHan": now + timedelta(days=10),
                "TrangThai": "CongBo",
                "NgayDang": now - timedelta(hours=1),
            },
            12: {
                "MaTinTruong": 12,
                "MaQuanTriVien": 1,
                "MaCongDong": 1,
                "DanhMuc": "ThongBao",
                "TieuDe": "Tin cũ đã hết hạn",
                "NoiDung": "Đã hết hạn hiển thị.",
                "NgayHetHan": now - timedelta(days=2),
                "TrangThai": "CongBo",
                "NgayDang": now - timedelta(days=10),
            },
            13: {
                "MaTinTruong": 13,
                "MaQuanTriVien": 1,
                "MaCongDong": 1,
                "DanhMuc": "CLB",
                "TieuDe": "Bản nháp CLB",
                "NoiDung": "Chưa công bố.",
                "NgayHetHan": now + timedelta(days=20),
                "TrangThai": "BanNhap",
                "NgayDang": now,
            },
        }
        self.notifications: list[dict] = []
        self.next_news_id = 14

    def list_communities(self) -> list[dict]:
        return [dict(c) for c in self.communities.values() if c["TrangThai"] == "DangHoatDong"]

    def _enrich(self, row: dict) -> dict:
        comm = self.communities[row["MaCongDong"]]
        admin = self.users[row["MaQuanTriVien"]]
        return {
            **row,
            "TenQuanTriVien": admin["HoTen"],
            "TenCongDong": comm["TenCongDong"],
            "CapDoCongDong": comm["CapDo"],
        }

    def _ancestors(self, comm_id: int) -> set[int]:
        res = set()
        cur = self.communities.get(comm_id)
        while cur:
            res.add(cur["MaCongDong"])
            parent = cur["MaCongDongCha"]
            cur = self.communities.get(parent) if parent else None
        return res

    def _descendants(self, comm_id: int) -> set[int]:
        res = {comm_id}
        changed = True
        while changed:
            changed = False
            for cid, c in self.communities.items():
                if c["MaCongDongCha"] in res and cid not in res:
                    res.add(cid)
                    changed = True
        return res

    def get_campus_news_by_id(self, news_id: int) -> dict | None:
        row = self.news.get(news_id)
        return self._enrich(row) if row else None

    def list_assignable_users(self) -> list[dict]:
        return [
            {
                **u,
                "TenLop": self.communities.get(u.get("MaLop"), {}).get("TenCongDong"),
            }
            for u in self.users.values()
            if u.get("TrangThai") == "HoatDong"
        ]

    def get_user_basic_by_id(self, user_id: int) -> dict | None:
        u = self.users.get(user_id)
        return dict(u) if u else None

    def list_campus_news(
        self,
        *,
        danh_muc: str | None = None,
        allowed_categories: list[str] | tuple[str, ...] | None = None,
        ma_cong_dong: int | None = None,
        search: str = "",
        trang_thai: str | None = None,
        include_expired: bool = False,
        exact_scope: bool = False,
        admin_mode: bool = False,
        limit: int = 20,
        offset: int = 0,
    ) -> dict:
        now = datetime.now(UTC)
        rows = list(self.news.values())
        if admin_mode:
            if trang_thai:
                rows = [r for r in rows if r["TrangThai"] == trang_thai]
            if allowed_categories is not None:
                allowed_set = set(allowed_categories)
                rows = [r for r in rows if r["DanhMuc"] in allowed_set]
        else:
            rows = [r for r in rows if r["TrangThai"] == "CongBo"]
            if not include_expired:
                rows = [r for r in rows if r["NgayHetHan"] >= now]

        if danh_muc:
            rows = [r for r in rows if r["DanhMuc"] == danh_muc]
        if search.strip():
            q = search.strip().lower()
            rows = [r for r in rows if q in r["TieuDe"].lower() or q in r["NoiDung"].lower()]
        if ma_cong_dong is not None:
            if exact_scope or admin_mode:
                rows = [r for r in rows if r["MaCongDong"] == ma_cong_dong]
            else:
                scope = self._ancestors(ma_cong_dong)
                rows = [r for r in rows if r["MaCongDong"] in scope]

        rows.sort(key=lambda r: (r["NgayDang"], r["MaTinTruong"]), reverse=True)
        enriched = [self._enrich(r) for r in rows]
        return {"items": enriched[offset : offset + limit], "total": len(enriched)}

    def create_campus_news_transaction(
        self,
        *,
        admin_id: int,
        ma_cong_dong: int,
        danh_muc: str,
        tieu_de: str,
        noi_dung: str,
        ngay_het_han: datetime | None,
        trang_thai: str,
    ) -> dict:
        comm = self.communities.get(ma_cong_dong)
        if not comm or comm["TrangThai"] != "DangHoatDong":
            raise CampusDomainError("COMMUNITY_NOT_FOUND")
        now = datetime.now(UTC)
        nid = self.next_news_id
        self.next_news_id += 1
        row = {
            "MaTinTruong": nid,
            "MaQuanTriVien": admin_id,
            "MaCongDong": ma_cong_dong,
            "DanhMuc": danh_muc,
            "TieuDe": tieu_de,
            "NoiDung": noi_dung,
            "NgayHetHan": ngay_het_han or (now + timedelta(days=30)),
            "TrangThai": trang_thai,
            "NgayDang": now,
        }
        self.news[nid] = row
        notifications = []
        if trang_thai == "CongBo":
            tree = self._descendants(ma_cong_dong)
            for uid, u in self.users.items():
                if uid != admin_id and u["TrangThai"] == "HoatDong" and (u["MaLop"] in tree or u["MaLop"] is None):
                    notif = {
                        "MaNguoiNhan": uid,
                        "MaNguoiThucHien": admin_id,
                        "LoaiThongBao": "Campus",
                        "NoiDung": f"[{danh_muc}] {tieu_de}",
                        "LienKet": f"/campus/{nid}",
                    }
                    notifications.append(notif)
                    self.notifications.append(notif)
        return {"news": self._enrich(row), "notifications": notifications}

    def update_campus_news(self, *, news_id: int, fields: dict) -> dict | None:
        if "MaCongDong" in fields and fields["MaCongDong"] not in self.communities:
            raise CampusDomainError("COMMUNITY_NOT_FOUND")
        row = self.news.get(news_id)
        if not row:
            return None
        row.update(fields)
        return self._enrich(row)

    def delete_campus_news(self, *, news_id: int, hard_delete: bool = False) -> dict | None:
        row = self.news.get(news_id)
        if not row:
            return None
        if hard_delete:
            removed = self._enrich(row)
            removed["TrangThai"] = "DaXoa"
            del self.news[news_id]
            return removed
        row["TrangThai"] = "DaAn"
        return self._enrich(row)


class TestM07Campus(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = FastAPI()
        cls.app.include_router(router)
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            cls.port = s.getsockname()[1]

        config = uvicorn.Config(cls.app, host="127.0.0.1", port=cls.port, log_level="error")
        cls.server = uvicorn.Server(config)
        cls.thread = threading.Thread(target=cls.server.run, daemon=True)
        cls.thread.start()
        deadline = time.time() + 5
        while not cls.server.started and time.time() < deadline:
            time.sleep(0.05)
        if not cls.server.started:
            raise RuntimeError("Uvicorn test server failed to start within 5s")
        cls.base_url = f"http://127.0.0.1:{cls.port}"

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.should_exit = True
        cls.thread.join(timeout=3)

    def setUp(self) -> None:
        self.repo = FakeM07Repo()
        self._tmp_dir = tempfile.TemporaryDirectory()
        auth_middleware.clear_revoked_tokens()
        self._patches = [
            patch.dict("os.environ", {"JWT_SECRET": "unit-test-secret-key-at-least-32-chars"}),
            patch.object(m07_permissions, "PERMISSIONS_FILE", Path(self._tmp_dir.name) / "perms.json"),
            patch.object(auth_middleware, "fetch_active_user_auth_state", side_effect=self._auth_state),
            patch.object(m07_model, "list_communities", self.repo.list_communities),
            patch.object(m07_model, "get_campus_news_by_id", self.repo.get_campus_news_by_id),
            patch.object(m07_model, "list_assignable_users", self.repo.list_assignable_users),
            patch.object(m07_model, "get_user_basic_by_id", self.repo.get_user_basic_by_id),
            patch.object(m07_model, "list_campus_news", self.repo.list_campus_news),
            patch.object(m07_model, "create_campus_news_transaction", self.repo.create_campus_news_transaction),
            patch.object(m07_model, "update_campus_news", self.repo.update_campus_news),
            patch.object(m07_model, "delete_campus_news", self.repo.delete_campus_news),
        ]
        for p in self._patches:
            p.start()

        self.admin_tok, _ = auth_middleware.create_access_token(1, "admin@dau.edu.vn", "QuanTriVien")
        self.sv_tok, _ = auth_middleware.create_access_token(2, "bao@dau.edu.vn", "SinhVien")

    def tearDown(self) -> None:
        for p in reversed(self._patches):
            p.stop()
        self._tmp_dir.cleanup()

    def _auth_state(self, user_id: int) -> dict | None:
        u = self.repo.users.get(user_id)
        return dict(u) if u else None

    def _req(self, path: str, method: str = "GET", body: dict | None = None, token: str = "") -> tuple[int, dict]:
        headers = {"Accept": "application/json"}
        data = None
        if body is not None:
            headers["Content-Type"] = "application/json; charset=utf-8"
            data = json.dumps(body).encode("utf-8")
        if token:
            headers["Authorization"] = f"Bearer {token}"
        req = urllib.request.Request(f"{self.base_url}{path}", data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as err:
            with err:
                return err.code, json.loads(err.read().decode("utf-8"))

    def test_student_campus_filtering_and_pagination(self) -> None:
        st, body = self._req("/api/m07/campus?limit=1&offset=0")
        self.assertEqual(st, 200)
        self.assertEqual(body["total"], 2)  # Only active CongBo & unexpired (#10, #11)
        self.assertEqual(len(body["items"]), 1)

        # Student in Lop 5 sees both Lop 5 and ancestor Truong 1
        st, scoped = self._req("/api/m07/campus?ma_cong_dong=5")
        self.assertEqual(st, 200)
        self.assertEqual(scoped["total"], 2)

        # Exact scope on Lop 5 sees only Lop 5 (#11)
        st, exact = self._req("/api/m07/campus?ma_cong_dong=5&exact_scope=true")
        self.assertEqual(st, 200)
        self.assertEqual(exact["total"], 1)
        self.assertEqual(exact["items"][0]["MaTinTruong"], 11)

    def test_admin_permissions_and_campus_crud(self) -> None:
        # Unauthenticated -> 401; student -> 403
        st, _ = self._req("/api/m07/admin/campus", "POST", {"ma_cong_dong": 1, "danh_muc": "SuKien", "tieu_de": "A", "noi_dung": "B"})
        self.assertEqual(st, 401)
        st, _ = self._req(
            "/api/m07/admin/campus",
            "POST",
            {"ma_cong_dong": 1, "danh_muc": "SuKien", "tieu_de": "A", "noi_dung": "B"},
            token=self.sv_tok,
        )
        self.assertEqual(st, 403)

        # Admin publishes news scoped to Khoa 2 -> notifies student #2 (Lop 5 under Khoa 2), NOT student #3 (Lop 6)
        st, created = self._req(
            "/api/m07/admin/campus",
            "POST",
            {
                "ma_cong_dong": 2,
                "danh_muc": "ThucTap",
                "tieu_de": "Tuyển thực tập Python Backend",
                "noi_dung": "Cơ hội thực tập cho sinh viên CNTT.",
                "trang_thai": "CongBo",
            },
            token=self.admin_tok,
        )
        self.assertEqual(st, 201)
        nid = created["news"]["MaTinTruong"]
        self.assertEqual(created["notified_count"], 1)
        self.assertEqual(self.repo.notifications[-1]["MaNguoiNhan"], 2)

        # Admin updates title
        st, updated = self._req(
            f"/api/m07/admin/campus/{nid}",
            "PUT",
            {"tieu_de": "Tuyển thực tập Python FastAPI"},
            token=self.admin_tok,
        )
        self.assertEqual(st, 200)
        self.assertEqual(updated["news"]["TieuDe"], "Tuyển thực tập Python FastAPI")

        # Admin soft-hides post -> student list drops back from 3 to 2
        st, deleted = self._req(f"/api/m07/admin/campus/{nid}", "DELETE", token=self.admin_tok)
        self.assertEqual(st, 200)
        self.assertEqual(deleted["news"]["TrangThai"], "DaAn")

        st, student_list = self._req("/api/m07/campus")
        self.assertEqual(student_list["total"], 2)

    def test_category_delegation_workflow(self) -> None:
        # Unassigned student sees no management rights and cannot delegate
        st, perms = self._req("/api/m07/my-permissions", token=self.sv_tok)
        self.assertEqual(st, 200)
        self.assertFalse(perms["can_manage_any"])
        self.assertFalse(perms["can_delegate"])
        self.assertEqual(perms["allowed_categories"], [])

        st, _ = self._req("/api/m07/admin/permissions", token=self.sv_tok)
        self.assertEqual(st, 403)
        st, _ = self._req("/api/m07/admin/permissions/2", "PUT", {"categories": ["CLB"]}, token=self.sv_tok)
        self.assertEqual(st, 403)

        # QuanTriVien delegates ONLY 'CLB' to student #2 (and keeps highest authority)
        st, overview = self._req("/api/m07/admin/permissions", token=self.admin_tok)
        self.assertEqual(st, 200)
        self.assertEqual(len(overview["users"]), 3)

        st, assigned = self._req("/api/m07/admin/permissions/2", "PUT", {"categories": ["CLB"]}, token=self.admin_tok)
        self.assertEqual(st, 200)
        self.assertEqual(assigned["assigned_categories"], ["CLB"])

        st, sv_perms = self._req("/api/m07/my-permissions", token=self.sv_tok)
        self.assertEqual(st, 200)
        self.assertEqual(sv_perms["allowed_categories"], ["CLB"])
        self.assertTrue(sv_perms["can_manage_any"])
        self.assertFalse(sv_perms["can_delegate"])

        # Delegated CLB manager can list ONLY CLB items in admin endpoint
        st, clb_list = self._req("/api/m07/admin/campus", token=self.sv_tok)
        self.assertEqual(st, 200)
        self.assertTrue(all(item["DanhMuc"] == "CLB" for item in clb_list["items"]))
        self.assertEqual(clb_list["total"], 1)  # draft #13 (CLB)

        st, _ = self._req("/api/m07/admin/campus?danh_muc=HocBong", token=self.sv_tok)
        self.assertEqual(st, 403)

        # Delegated CLB manager posts CLB news at School level (ma_cong_dong=1) -> notifies users #1 and #3
        st, clb_created = self._req(
            "/api/m07/admin/campus",
            "POST",
            {
                "ma_cong_dong": 1,
                "danh_muc": "CLB",
                "tieu_de": "CLB IT tuyển thành viên Gen 5",
                "noi_dung": "Mở đơn toàn trường.",
                "trang_thai": "CongBo",
            },
            token=self.sv_tok,
        )
        self.assertEqual(st, 201)
        clb_id = clb_created["news"]["MaTinTruong"]
        self.assertEqual(clb_created["notified_count"], 2)

        # Cannot post or edit other categories (HocBong / ThongBao) or reclassify CLB -> ThongBao
        st, _ = self._req(
            "/api/m07/admin/campus",
            "POST",
            {"ma_cong_dong": 1, "danh_muc": "ThongBao", "tieu_de": "Gia mao", "noi_dung": "No"},
            token=self.sv_tok,
        )
        self.assertEqual(st, 403)
        st, _ = self._req("/api/m07/admin/campus/10", "PUT", {"tieu_de": "Hack"}, token=self.sv_tok)
        self.assertEqual(st, 403)
        st, _ = self._req("/api/m07/admin/campus/10", "DELETE", token=self.sv_tok)
        self.assertEqual(st, 403)
        st, _ = self._req(f"/api/m07/admin/campus/{clb_id}", "PUT", {"danh_muc": "ThongBao"}, token=self.sv_tok)
        self.assertEqual(st, 403)

        # Student feed combines CLB post + School HocBong/SuKien posts
        st, feed = self._req("/api/m07/campus")
        self.assertEqual(st, 200)
        self.assertEqual(feed["total"], 3)

        # QuanTriVien retains highest authority: can edit/hide CLB post AND revoke student #2's permission
        st, adm_upd = self._req(
            f"/api/m07/admin/campus/{clb_id}",
            "PUT",
            {"tieu_de": "CLB IT tuyển thành viên Gen 5 (Đã duyệt Trường)"},
            token=self.admin_tok,
        )
        self.assertEqual(st, 200)
        st, _ = self._req(f"/api/m07/admin/campus/{clb_id}", "DELETE", token=self.admin_tok)
        self.assertEqual(st, 200)

        st, revoked = self._req("/api/m07/admin/permissions/2", "PUT", {"categories": []}, token=self.admin_tok)
        self.assertEqual(st, 200)
        self.assertEqual(revoked["assigned_categories"], [])
        st, _ = self._req("/api/m07/admin/campus", token=self.sv_tok)
        self.assertEqual(st, 403)

    def test_tkinter_view_standalone_and_embedded_in_m10(self) -> None:
        try:
            root = tk.Tk()
        except tk.TclError:
            self.skipTest("No GUI display available")
        root.withdraw()
        standalone = Module07View(root, server_url=self.base_url)
        admin_shell = Module10View(root, server_url=self.base_url, auth_token=self.admin_tok)
        dlg = None
        perm_dlg = None
        embedded_m07 = []
        try:
            self.assertIsNotNone(standalone._quick_auth)
            self.assertFalse(hasattr(standalone, "nb"))
            self.assertEqual(standalone.menu_btn.cget("text"), "⋮")
            self.assertEqual(standalone._active_section, "student")
            self.assertEqual(standalone.student_page.winfo_manager(), "pack")
            self.assertEqual(standalone.admin_page.winfo_manager(), "")
            self.assertEqual(standalone.nav_admin_btn.winfo_manager(), "")

            # Unassigned student cannot open admin section
            standalone.show_section("admin")
            self.assertEqual(standalone._active_section, "student")
            self.assertEqual(standalone.nav_admin_btn.winfo_manager(), "")

            # Delegated student sees Quản trị chuyên mục M7 but NOT Ủy quyền mục
            standalone._my_permissions = {
                "is_super_admin": False,
                "allowed_categories": ["CLB"],
                "can_manage_any": True,
                "can_delegate": False,
            }
            standalone._apply_permission_visibility()
            self.assertEqual(standalone.nav_admin_btn.winfo_manager(), "pack")
            self.assertEqual(standalone.delegate_btn.winfo_manager(), "")

            standalone.show_section("admin")
            self.assertEqual(standalone._active_section, "admin")
            self.assertEqual(standalone.admin_page.winfo_manager(), "pack")

            # QuanTriVien sees both Quản trị chuyên mục M7 and Ủy quyền mục
            standalone._my_permissions = {
                "is_super_admin": True,
                "allowed_categories": ["SuKien", "HocBong", "ThucTap", "CLB", "ThongBao"],
                "can_manage_any": True,
                "can_delegate": True,
            }
            standalone._apply_permission_visibility()
            self.assertEqual(standalone.nav_admin_btn.winfo_manager(), "pack")
            self.assertEqual(standalone.delegate_btn.winfo_manager(), "pack")

            self.assertFalse(hasattr(standalone, "f_body_text"))
            dlg = standalone.open_create_news_dialog()
            self.assertTrue(dlg.winfo_exists())
            self.assertIsNone(standalone._editing_news_id)
            standalone._close_create_dialog()

            sample_row = {
                "MaTinTruong": 99,
                "MaCongDong": 1,
                "DanhMuc": "SuKien",
                "TieuDe": "Hội thảo AI",
                "NoiDung": "Chi tiết hội thảo",
                "NgayHetHan": "2026-12-30",
                "TrangThai": "CongBo",
            }
            standalone._admin_news[99] = sample_row
            standalone._selected_admin_id = 99
            dlg = standalone.open_edit_news_dialog()
            self.assertIsNotNone(dlg)
            self.assertEqual(standalone._editing_news_id, 99)
            self.assertEqual(standalone.dlg_title_var.get(), "Hội thảo AI")
            self.assertEqual(standalone.dlg_cat_var.get(), "Sự kiện")
            standalone._close_create_dialog()

            perm_dlg = standalone.open_delegation_dialog()
            self.assertTrue(perm_dlg.winfo_exists())
            standalone._close_delegation_dialog()

            embedded_m07 = [w for w in admin_shell.m07_tab.winfo_children() if isinstance(w, Module07View)]
            self.assertEqual(len(embedded_m07), 1)
            self.assertIsNone(embedded_m07[0]._quick_auth)
            self.assertEqual(embedded_m07[0]._active_section, "admin")
            self.assertEqual(embedded_m07[0]._token(), self.admin_tok)

            # Verify on_session_changed updates permissions on login and clears on logout
            session_token = {"tok": ""}
            session_view = Module07View(
                root,
                server_url=self.base_url,
                get_token=lambda: session_token["tok"],
                get_server_url=lambda: self.base_url,
            )
            try:
                session_view.on_session_changed()
                self.assertEqual(session_view.nav_admin_btn.winfo_manager(), "")
                session_token["tok"] = self.admin_tok
                with patch(
                    "src.Modules.M07_Campus__Bao.Views.m07_view.run_async_tk",
                    side_effect=lambda _w, fn, on_done: on_done(fn()),
                ):
                    session_view.on_session_changed()
                self.assertTrue(session_view._my_permissions.get("can_manage_any"))
                self.assertTrue(session_view._my_permissions.get("can_delegate"))
                self.assertEqual(session_view.nav_admin_btn.winfo_manager(), "pack")
                session_token["tok"] = ""
                session_view.on_session_changed()
                self.assertFalse(session_view._my_permissions.get("can_manage_any"))
                self.assertEqual(session_view.nav_admin_btn.winfo_manager(), "")
            finally:
                session_view.destroy()
        finally:
            if perm_dlg is not None and perm_dlg.winfo_exists():
                perm_dlg.destroy()
            del perm_dlg
            if dlg is not None and dlg.winfo_exists():
                dlg.destroy()
            del dlg
            standalone.destroy()
            admin_shell.destroy()
            del standalone, admin_shell, embedded_m07
            root.update_idletasks()
            root.destroy()
            del root
            gc.collect()


if __name__ == "__main__":
    unittest.main()
