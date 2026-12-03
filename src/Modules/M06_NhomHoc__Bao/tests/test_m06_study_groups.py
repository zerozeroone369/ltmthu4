"""Automated unit & API tests for M6: Study Groups (Bảo)."""
from __future__ import annotations

import gc
import tkinter as tk
import unittest
from datetime import UTC, datetime
from tkinter import ttk
from unittest.mock import patch

from src.Modules.M06_NhomHoc__Bao.Models import m06_model
from src.Modules.M06_NhomHoc__Bao.Models.m06_model import DomainError
from src.Modules.M06_NhomHoc__Bao.Views.m06_view import Module06View
from src.Shared.middlewares import auth_middleware
from src.Shared.tcp_test_client import TCPTestClient


class FakeM06Repo:
    """In-memory repository simulating MonHoc, CongDong, NguoiDung, NhomHoc, ThanhVienNhom, and ThongBao."""

    def __init__(self) -> None:
        now = datetime.now(UTC)
        self.subjects = {
            1: {"MaMonHoc": 1, "KyHieuMonHoc": "LTM01", "TenMonHoc": "Lập trình mạng", "SoTinChi": 3, "TrangThai": "DangMo"},
            2: {"MaMonHoc": 2, "KyHieuMonHoc": "CSDL01", "TenMonHoc": "Cơ sở dữ liệu", "SoTinChi": 3, "TrangThai": "DangMo"},
        }
        self.communities = {
            1: {"MaCongDong": 1, "MaCongDongCha": None, "KyHieu": "CNTT-DEMO", "TenCongDong": "Đại học CNTT", "CapDo": "Truong", "TrangThai": "DangHoatDong"},
            5: {"MaCongDong": 5, "MaCongDongCha": 1, "KyHieu": "D22CQCN01", "TenCongDong": "Lớp D22CQCN01", "CapDo": "Lop", "TrangThai": "DangHoatDong"},
        }
        self.users = {
            1: {"MaNguoiDung": 1, "HoTen": "Nguyễn Bảo", "Email": "bao@dau.edu.vn", "VaiTro": "SinhVien", "MaLop": 5, "MaSinhVien": "SV01", "TrangThai": "HoatDong"},
            2: {"MaNguoiDung": 2, "HoTen": "Trần An", "Email": "an@dau.edu.vn", "VaiTro": "SinhVien", "MaLop": 5, "MaSinhVien": "SV02", "TrangThai": "HoatDong"},
            3: {"MaNguoiDung": 3, "HoTen": "Lê Minh", "Email": "minh@dau.edu.vn", "VaiTro": "SinhVien", "MaLop": 5, "MaSinhVien": "SV03", "TrangThai": "HoatDong"},
        }
        self.groups: dict[int, dict] = {}
        self.memberships: dict[tuple[int, int], dict] = {}
        self.notifications: list[dict] = []
        self.next_group_id = 1
        self._now = now

    def list_meta_options(self) -> dict:
        return {
            "subjects": [dict(s) for s in self.subjects.values() if s["TrangThai"] == "DangMo"],
            "communities": [dict(c) for c in self.communities.values() if c["TrangThai"] == "DangHoatDong"],
        }

    def _enrich_group(self, g: dict, viewer_id: int | None = None) -> dict:
        subj = self.subjects[g["MaMonHoc"]]
        comm = self.communities[g["MaCongDong"]]
        leader = self.users[g["MaTruongNhom"]]
        pending = sum(
            1 for (gid, _), m in self.memberships.items() if gid == g["MaNhomHoc"] and m["TrangThai"] == "ChoDuyet"
        )
        my_row = self.memberships.get((g["MaNhomHoc"], viewer_id)) if viewer_id else None
        return {
            **g,
            "KyHieuMonHoc": subj["KyHieuMonHoc"],
            "TenMonHoc": subj["TenMonHoc"],
            "TenCongDong": comm["TenCongDong"],
            "CapDoCongDong": comm["CapDo"],
            "TenTruongNhom": leader["HoTen"],
            "SoChoTrong": max(g["SoThanhVienToiDa"] - g["SoThanhVienHienTai"], 0),
            "SoDonChoDuyet": pending,
            "VaiTroCuaToi": my_row["VaiTro"] if my_row else None,
            "TrangThaiCuaToi": my_row["TrangThai"] if my_row else None,
        }

    def create_group_transaction(
        self,
        *,
        creator_id: int,
        ma_mon_hoc: int,
        ma_cong_dong: int,
        ten_nhom: str,
        muc_tieu: str,
        so_thanh_vien_toi_da: int,
    ) -> dict:
        subj = self.subjects.get(ma_mon_hoc)
        if not subj or subj["TrangThai"] != "DangMo":
            raise DomainError("SUBJECT_NOT_FOUND")
        comm = self.communities.get(ma_cong_dong)
        if not comm or comm["TrangThai"] != "DangHoatDong":
            raise DomainError("COMMUNITY_NOT_FOUND")

        gid = self.next_group_id
        self.next_group_id += 1
        now = datetime.now(UTC)
        self.groups[gid] = {
            "MaNhomHoc": gid,
            "MaMonHoc": ma_mon_hoc,
            "MaCongDong": ma_cong_dong,
            "MaTruongNhom": creator_id,
            "TenNhom": ten_nhom,
            "MucTieu": muc_tieu,
            "SoThanhVienHienTai": 1,
            "SoThanhVienToiDa": so_thanh_vien_toi_da,
            "TrangThai": "DangTuyen",
            "NgayTao": now,
        }
        self.memberships[(gid, creator_id)] = {
            "MaNhomHoc": gid,
            "MaNguoiDung": creator_id,
            "VaiTro": "TruongNhom",
            "TrangThai": "DaThamGia",
            "LoiNhan": None,
            "NgayThamGia": now,
        }
        return self._enrich_group(self.groups[gid], viewer_id=creator_id)

    def search_groups(
        self,
        *,
        q: str = "",
        ma_mon_hoc: int | None = None,
        ma_cong_dong: int | None = None,
        trang_thai: str | None = None,
        only_mine: bool = False,
        viewer_id: int | None = None,
        limit: int = 30,
        offset: int = 0,
    ) -> dict:
        rows = [self._enrich_group(g, viewer_id=viewer_id) for g in self.groups.values() if g["TrangThai"] not in {"BiAn", "DaXoa"}]
        if q.strip():
            ql = q.strip().lower()
            rows = [r for r in rows if ql in r["TenNhom"].lower() or ql in r["MucTieu"].lower() or ql in r["TenMonHoc"].lower()]
        if ma_mon_hoc is not None:
            rows = [r for r in rows if r["MaMonHoc"] == ma_mon_hoc]
        if ma_cong_dong is not None:
            rows = [r for r in rows if r["MaCongDong"] == ma_cong_dong]
        if trang_thai:
            rows = [r for r in rows if r["TrangThai"] == trang_thai]
        if only_mine and viewer_id is not None:
            rows = [r for r in rows if r["TrangThaiCuaToi"] in {"DaThamGia", "ChoDuyet"}]
        return {"items": rows[offset : offset + limit], "total": len(rows)}

    def get_group_detail(self, group_id: int, viewer_id: int | None = None) -> dict | None:
        g = self.groups.get(group_id)
        if not g:
            return None
        members = []
        pending = []
        for (gid, uid), m in self.memberships.items():
            if gid != group_id:
                continue
            u = self.users[uid]
            entry = {
                **m,
                "HoTen": u["HoTen"],
                "MaSinhVien": u["MaSinhVien"],
                "TenLop": self.communities[u["MaLop"]]["TenCongDong"],
            }
            if m["TrangThai"] == "DaThamGia":
                members.append(entry)
            elif m["TrangThai"] == "ChoDuyet" and viewer_id is not None and g["MaTruongNhom"] == viewer_id:
                pending.append(entry)
        return {"group": self._enrich_group(g, viewer_id=viewer_id), "members": members, "pending_requests": pending}

    def join_group_transaction(self, *, group_id: int, user_id: int, loi_nhan: str | None) -> dict:
        g = self.groups.get(group_id)
        if not g:
            raise DomainError("GROUP_NOT_FOUND")
        if g["TrangThai"] in {"DaDong", "BiAn", "DaXoa"}:
            raise DomainError("GROUP_CLOSED")
        if g["TrangThai"] == "DaDay" or g["SoThanhVienHienTai"] >= g["SoThanhVienToiDa"]:
            raise DomainError("GROUP_FULL")

        existing = self.memberships.get((group_id, user_id))
        if existing:
            if existing["TrangThai"] == "DaThamGia":
                raise DomainError("ALREADY_MEMBER")
            if existing["TrangThai"] == "ChoDuyet":
                raise DomainError("ALREADY_PENDING")

        row = {
            "MaNhomHoc": group_id,
            "MaNguoiDung": user_id,
            "VaiTro": "ThanhVien",
            "TrangThai": "ChoDuyet",
            "LoiNhan": loi_nhan,
            "NgayThamGia": datetime.now(UTC),
        }
        self.memberships[(group_id, user_id)] = row
        notif = {
            "MaNguoiNhan": g["MaTruongNhom"],
            "MaNguoiThucHien": user_id,
            "LoaiThongBao": "NhomHoc",
            "NoiDung": f"{self.users[user_id]['HoTen']} xin vào nhóm '{g['TenNhom']}'.",
            "LienKet": f"/groups/{group_id}",
        }
        self.notifications.append(notif)
        return {"membership": dict(row), "notification": notif}

    def review_join_request_transaction(self, *, group_id: int, leader_id: int, target_user_id: int, decision: str) -> dict:
        g = self.groups.get(group_id)
        if not g:
            raise DomainError("GROUP_NOT_FOUND")
        if g["MaTruongNhom"] != leader_id:
            raise DomainError("NOT_LEADER")
        if g["TrangThai"] in {"DaDong", "BiAn", "DaXoa"}:
            raise DomainError("GROUP_CLOSED")

        req = self.memberships.get((group_id, target_user_id))
        if not req:
            raise DomainError("REQUEST_NOT_FOUND")
        if req["TrangThai"] != "ChoDuyet":
            raise DomainError("REQUEST_NOT_PENDING")

        if decision == "DaThamGia":
            active_cnt = sum(1 for (gid, _), m in self.memberships.items() if gid == group_id and m["TrangThai"] == "DaThamGia")
            if active_cnt >= g["SoThanhVienToiDa"]:
                g["TrangThai"] = "DaDay"
                raise DomainError("GROUP_FULL", current_count=active_cnt, max_capacity=g["SoThanhVienToiDa"])
            req["TrangThai"] = "DaThamGia"
            req["VaiTro"] = "ThanhVien"
            req["NgayThamGia"] = datetime.now(UTC)
            g["SoThanhVienHienTai"] = active_cnt + 1
            g["TrangThai"] = "DaDay" if g["SoThanhVienHienTai"] >= g["SoThanhVienToiDa"] else "DangTuyen"
        else:
            req["TrangThai"] = "TuChoi"

        notif = {
            "MaNguoiNhan": target_user_id,
            "MaNguoiThucHien": leader_id,
            "LoaiThongBao": "NhomHoc",
            "NoiDung": f"Kết quả duyệt nhóm '{g['TenNhom']}': {decision}",
            "LienKet": f"/groups/{group_id}",
        }
        self.notifications.append(notif)
        return {"group": self._enrich_group(g, viewer_id=leader_id), "notification": notif}

    def update_capacity_transaction(self, *, group_id: int, leader_id: int, new_max: int) -> dict:
        g = self.groups.get(group_id)
        if not g:
            raise DomainError("GROUP_NOT_FOUND")
        if g["MaTruongNhom"] != leader_id:
            raise DomainError("NOT_LEADER")
        if g["TrangThai"] in {"DaDong", "BiAn", "DaXoa"}:
            raise DomainError("GROUP_CLOSED")
        active_cnt = sum(1 for (gid, _), m in self.memberships.items() if gid == group_id and m["TrangThai"] == "DaThamGia")
        if new_max < active_cnt:
            raise DomainError("CAPACITY_BELOW_CURRENT", current_count=active_cnt)
        g["SoThanhVienHienTai"] = active_cnt
        g["SoThanhVienToiDa"] = new_max
        g["TrangThai"] = "DaDay" if active_cnt >= new_max else "DangTuyen"
        return self._enrich_group(g, viewer_id=leader_id)

    def transfer_and_leave_transaction(self, *, group_id: int, user_id: int, new_leader_id: int | None = None) -> dict:
        g = self.groups.get(group_id)
        if not g:
            raise DomainError("GROUP_NOT_FOUND")
        if g["TrangThai"] in {"DaDong", "BiAn", "DaXoa"}:
            raise DomainError("GROUP_CLOSED")

        active_ids = [uid for (gid, uid), m in self.memberships.items() if gid == group_id and m["TrangThai"] == "DaThamGia"]
        if user_id not in active_ids:
            raise DomainError("NOT_MEMBER")
        other_ids = [uid for uid in active_ids if uid != user_id]
        notif = None

        if g["MaTruongNhom"] != user_id:
            self.memberships.pop((group_id, user_id))
            g["SoThanhVienHienTai"] = len(other_ids)
            if g["TrangThai"] == "DaDay" and len(other_ids) < g["SoThanhVienToiDa"]:
                g["TrangThai"] = "DangTuyen"
            action = "member_left"
        elif not other_ids:
            self.memberships.pop((group_id, user_id))
            for (gid, _), m in self.memberships.items():
                if gid == group_id and m["TrangThai"] == "ChoDuyet":
                    m["TrangThai"] = "TuChoi"
            g["SoThanhVienHienTai"] = 0
            g["TrangThai"] = "DaDong"
            action = "group_closed"
        else:
            if new_leader_id is None:
                raise DomainError("NEW_LEADER_REQUIRED")
            if new_leader_id == user_id or new_leader_id not in other_ids:
                raise DomainError("INVALID_SUCCESSOR")
            self.memberships[(group_id, new_leader_id)]["VaiTro"] = "TruongNhom"
            self.memberships.pop((group_id, user_id))
            g["MaTruongNhom"] = new_leader_id
            g["SoThanhVienHienTai"] = len(other_ids)
            if g["TrangThai"] == "DaDay" and len(other_ids) < g["SoThanhVienToiDa"]:
                g["TrangThai"] = "DangTuyen"
            notif = {
                "MaNguoiNhan": new_leader_id,
                "MaNguoiThucHien": user_id,
                "LoaiThongBao": "NhomHoc",
                "NoiDung": f"Bạn đã trở thành Trưởng nhóm '{g['TenNhom']}'.",
                "LienKet": f"/groups/{group_id}",
            }
            self.notifications.append(notif)
            action = "leader_transferred_and_left"

        return {"action": action, "group": self._enrich_group(g, viewer_id=user_id), "notification": notif}

    def remove_member_transaction(self, *, group_id: int, leader_id: int, target_user_id: int) -> dict:
        g = self.groups.get(group_id)
        if not g:
            raise DomainError("GROUP_NOT_FOUND")
        if g["TrangThai"] in {"DaDong", "BiAn", "DaXoa"}:
            raise DomainError("GROUP_CLOSED")
        if g["MaTruongNhom"] != leader_id:
            raise DomainError("NOT_LEADER")
        if target_user_id == leader_id:
            raise DomainError("CANNOT_REMOVE_SELF")
        active_ids = [uid for (gid, uid), m in self.memberships.items() if gid == group_id and m["TrangThai"] == "DaThamGia"]
        if target_user_id not in active_ids:
            raise DomainError("TARGET_NOT_MEMBER")
        self.memberships.pop((group_id, target_user_id))
        new_count = len(active_ids) - 1
        g["SoThanhVienHienTai"] = new_count
        if g["TrangThai"] == "DaDay" and new_count < g["SoThanhVienToiDa"]:
            g["TrangThai"] = "DangTuyen"
        notif = {
            "MaNguoiNhan": target_user_id,
            "MaNguoiThucHien": leader_id,
            "LoaiThongBao": "NhomHoc",
            "NoiDung": f"Bạn đã bị xóa khỏi nhóm học '{g['TenNhom']}' bởi Trưởng nhóm.",
            "LienKet": f"/groups/{group_id}",
        }
        self.notifications.append(notif)
        return {"group": self._enrich_group(g, viewer_id=leader_id), "notification": notif}

    def disband_group_transaction(self, *, group_id: int, leader_id: int) -> dict:
        g = self.groups.get(group_id)
        if not g:
            raise DomainError("GROUP_NOT_FOUND")
        if g["TrangThai"] in {"DaDong", "BiAn", "DaXoa"}:
            raise DomainError("GROUP_CLOSED")
        if g["MaTruongNhom"] != leader_id:
            raise DomainError("NOT_LEADER")
        other_ids = [
            uid for (gid, uid), m in list(self.memberships.items())
            if gid == group_id and m["TrangThai"] == "DaThamGia" and uid != leader_id
        ]
        for (gid, uid), m in list(self.memberships.items()):
            if gid == group_id and m["TrangThai"] == "ChoDuyet":
                m["TrangThai"] = "TuChoi"
            elif gid == group_id and m["TrangThai"] == "DaThamGia":
                self.memberships.pop((gid, uid))
        g["SoThanhVienHienTai"] = 0
        g["TrangThai"] = "DaDong"
        notifs = [
            {
                "MaNguoiNhan": uid,
                "MaNguoiThucHien": leader_id,
                "LoaiThongBao": "NhomHoc",
                "NoiDung": f"Nhóm học '{g['TenNhom']}' đã được Trưởng nhóm giải tán/đóng.",
                "LienKet": f"/groups/{group_id}",
            }
            for uid in other_ids
        ]
        self.notifications.extend(notifs)
        return {"group": self._enrich_group(g, viewer_id=leader_id), "notifications": notifs}


class TestM06StudyGroups(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.tcp = TCPTestClient().start()
        cls.port = cls.tcp.port
        cls.base_url = cls.tcp.addr

    @classmethod
    def tearDownClass(cls) -> None:
        cls.tcp.stop()

    def setUp(self) -> None:
        self.repo = FakeM06Repo()
        auth_middleware.clear_revoked_tokens()
        self._patches = [
            patch.dict("os.environ", {"JWT_SECRET": "unit-test-secret-key-at-least-32-chars"}),
            patch.object(auth_middleware, "fetch_active_user_auth_state", side_effect=self._auth_state),
            patch.object(m06_model, "list_meta_options", self.repo.list_meta_options),
            patch.object(m06_model, "create_group_transaction", self.repo.create_group_transaction),
            patch.object(m06_model, "search_groups", self.repo.search_groups),
            patch.object(m06_model, "get_group_detail", self.repo.get_group_detail),
            patch.object(m06_model, "join_group_transaction", self.repo.join_group_transaction),
            patch.object(m06_model, "review_join_request_transaction", self.repo.review_join_request_transaction),
            patch.object(m06_model, "update_capacity_transaction", self.repo.update_capacity_transaction),
            patch.object(m06_model, "transfer_and_leave_transaction", self.repo.transfer_and_leave_transaction),
            patch.object(m06_model, "remove_member_transaction", self.repo.remove_member_transaction),
            patch.object(m06_model, "disband_group_transaction", self.repo.disband_group_transaction),
        ]
        for p in self._patches:
            p.start()

        self.tok_u1, _ = auth_middleware.create_access_token(1, "bao@dau.edu.vn", "SinhVien")
        self.tok_u2, _ = auth_middleware.create_access_token(2, "an@dau.edu.vn", "SinhVien")
        self.tok_u3, _ = auth_middleware.create_access_token(3, "minh@dau.edu.vn", "SinhVien")

    def tearDown(self) -> None:
        for p in reversed(self._patches):
            p.stop()

    def _auth_state(self, user_id: int) -> dict | None:
        u = self.repo.users.get(user_id)
        return dict(u) if u else None

    def _req(self, path: str, method: str = "GET", body: dict | None = None, token: str = "") -> tuple[int, dict]:
        headers = {"Authorization": f"Bearer {token}"} if token else None
        resp = self.tcp._call(method, path, headers=headers, json_body=body)
        return resp.status_code, resp.json()

    def test_status_and_meta(self) -> None:
        st, body = self._req("/api/m06/status")
        self.assertEqual(st, 200)
        self.assertTrue(body["ok"])

        st, meta = self._req("/api/m06/meta")
        self.assertEqual(st, 200)
        self.assertEqual(len(meta["subjects"]), 2)
        self.assertEqual(len(meta["communities"]), 2)

    def test_group_lifecycle_capacity_guard_and_leadership_transfer(self) -> None:
        # Unauthenticated create rejected
        st, _ = self._req("/api/m06/groups", "POST", {"ma_mon_hoc": 1, "ma_cong_dong": 5, "ten_nhom": "Test"})
        self.assertEqual(st, 401)

        # User 1 creates group with max capacity 2
        st, created = self._req(
            "/api/m06/groups",
            "POST",
            {
                "ma_mon_hoc": 1,
                "ma_cong_dong": 5,
                "ten_nhom": "Ôn tập Lập trình mạng",
                "muc_tieu": "Làm đồ án FastAPI + Tkinter",
                "so_thanh_vien_toi_da": 2,
            },
            token=self.tok_u1,
        )
        self.assertEqual(st, 201)
        gid = created["group"]["MaNhomHoc"]
        self.assertEqual(created["group"]["MaTruongNhom"], 1)
        self.assertEqual(created["group"]["SoThanhVienHienTai"], 1)

        # User 2 and User 3 apply to join
        st, _ = self._req(f"/api/m06/groups/{gid}/join", "POST", {"loi_nhan": "Cho mình học chung"}, token=self.tok_u2)
        self.assertEqual(st, 201)
        st, _ = self._req(f"/api/m06/groups/{gid}/join", "POST", {"loi_nhan": "Mình cũng xin vào"}, token=self.tok_u3)
        self.assertEqual(st, 201)

        # Non-leader cannot view pending requests in detail or approve
        st, detail_u2 = self._req(f"/api/m06/groups/{gid}", token=self.tok_u2)
        self.assertEqual(st, 200)
        self.assertEqual(detail_u2["pending_requests"], [])

        st, forbidden = self._req(f"/api/m06/groups/{gid}/requests/2", "PUT", {"trang_thai": "DaThamGia"}, token=self.tok_u2)
        self.assertEqual(st, 403)

        # Leader sees 2 pending requests and approves User 2 -> group hits max capacity 2 ('DaDay')
        st, detail_u1 = self._req(f"/api/m06/groups/{gid}", token=self.tok_u1)
        self.assertEqual(len(detail_u1["pending_requests"]), 2)

        st, rev2 = self._req(f"/api/m06/groups/{gid}/requests/2", "PUT", {"trang_thai": "DaThamGia"}, token=self.tok_u1)
        self.assertEqual(st, 200)
        self.assertEqual(rev2["group"]["SoThanhVienHienTai"], 2)
        self.assertEqual(rev2["group"]["TrangThai"], "DaDay")

        # Approving User 3 when group is full -> 409 conflict
        st, full_err = self._req(f"/api/m06/groups/{gid}/requests/3", "PUT", {"trang_thai": "DaThamGia"}, token=self.tok_u1)
        self.assertEqual(st, 409)

        # Shrinking capacity below current member count rejected (min 2, let's test reject then increase to 3)
        st, cap_up = self._req(f"/api/m06/groups/{gid}/capacity", "PUT", {"so_thanh_vien_toi_da": 3}, token=self.tok_u1)
        self.assertEqual(st, 200)
        self.assertEqual(cap_up["group"]["TrangThai"], "DangTuyen")

        # Approve User 3 now succeeds -> 3/3
        st, rev3 = self._req(f"/api/m06/groups/{gid}/requests/3", "PUT", {"trang_thai": "DaThamGia"}, token=self.tok_u1)
        self.assertEqual(st, 200)
        self.assertEqual(rev3["group"]["SoThanhVienHienTai"], 3)

        # Shrinking capacity below 3 fails (400)
        st, shrink_err = self._req(f"/api/m06/groups/{gid}/capacity", "PUT", {"so_thanh_vien_toi_da": 2}, token=self.tok_u1)
        self.assertEqual(st, 400)

        # Leader cannot leave without choosing a successor while other members remain
        st, no_succ = self._req(f"/api/m06/groups/{gid}/transfer-leave", "POST", {}, token=self.tok_u1)
        self.assertEqual(st, 400)

        # Leader transfers leadership to User 2 and leaves -> User 2 is new leader, count=2, reopened to DangTuyen
        st, transferred = self._req(f"/api/m06/groups/{gid}/transfer-leave", "POST", {"new_leader_id": 2}, token=self.tok_u1)
        self.assertEqual(st, 200)
        self.assertEqual(transferred["action"], "leader_transferred_and_left")
        self.assertEqual(transferred["group"]["MaTruongNhom"], 2)
        self.assertEqual(transferred["group"]["SoThanhVienHienTai"], 2)
        self.assertEqual(transferred["group"]["TrangThai"], "DangTuyen")

        # User 3 (regular member) leaves normally -> count=1
        st, left_u3 = self._req(f"/api/m06/groups/{gid}/transfer-leave", "POST", {}, token=self.tok_u3)
        self.assertEqual(st, 200)
        self.assertEqual(left_u3["action"], "member_left")
        self.assertEqual(left_u3["group"]["SoThanhVienHienTai"], 1)

        # User 2 (now solo leader) leaves -> group closes ('DaDong')
        st, closed = self._req(f"/api/m06/groups/{gid}/transfer-leave", "POST", {}, token=self.tok_u2)
        self.assertEqual(st, 200)
        self.assertEqual(closed["action"], "group_closed")
        self.assertEqual(closed["group"]["TrangThai"], "DaDong")
        self.assertEqual(closed["group"]["SoThanhVienHienTai"], 0)

    def test_tkinter_view_smoke(self) -> None:
        try:
            root = tk.Tk()
        except tk.TclError:
            self.skipTest("No GUI display available")
        root.withdraw()
        view = Module06View(root, server_url=self.base_url)
        dlg = None
        try:
            self.assertFalse(hasattr(view, "detail_nb"))
            self.assertEqual(view._active_section, "list")
            self.assertEqual(view.list_page.winfo_manager(), "pack")
            self.assertEqual(view.leader_page.winfo_manager(), "")
            self.assertEqual(view.menu_btn.cget("text"), "⋮")
            self.assertIsNotNone(view.action_menu)
            self.assertFalse(hasattr(view, "nav_bar"))
            self.assertFalse(hasattr(view, "nav_leader_btn"))
            self.assertFalse(hasattr(view, "selected_req_lbl"))
            self.assertEqual(view.action_menu.entrycget(2, "label"), "Quản lý nhóm (Trưởng nhóm)")

            view.show_section("leader")
            self.assertEqual(view._active_section, "leader")
            self.assertEqual(view.leader_page.winfo_manager(), "pack")
            self.assertEqual(view.list_page.winfo_manager(), "")
            # Ensure back button lives inside leader_page (accessible when navigating from menu ⋮)
            leader_btn_texts = [
                w.cget("text")
                for frame in view.leader_page.winfo_children()
                for w in frame.winfo_children()
                if isinstance(w, ttk.Button)
            ]
            self.assertIn("← Danh sách nhóm", leader_btn_texts)
            # Ensure leader dropdown only lists groups where current user is actually TruongNhom
            has_led = view._apply_leader_groups_list([
                {
                    "MaNhomHoc": 10,
                    "TenNhom": "Nhóm mình làm trưởng",
                    "TenMonHoc": "LTM",
                    "SoThanhVienHienTai": 2,
                    "SoThanhVienToiDa": 10,
                    "TrangThai": "DangTuyen",
                    "VaiTroCuaToi": "TruongNhom",
                    "TrangThaiCuaToi": "DaThamGia",
                },
                {
                    "MaNhomHoc": 11,
                    "TenNhom": "Nhóm chỉ là thành viên",
                    "TenMonHoc": "CSDL",
                    "SoThanhVienHienTai": 3,
                    "SoThanhVienToiDa": 10,
                    "TrangThai": "DangTuyen",
                    "VaiTroCuaToi": "ThanhVien",
                    "TrangThaiCuaToi": "DaThamGia",
                },
            ])
            self.assertTrue(has_led)
            self.assertEqual(view._leader_group_ids, [10])
            self.assertEqual(len(view.leader_group_cb["values"]), 1)
            self.assertIn("Nhóm mình làm trưởng", view.leader_group_cb["values"][0])
            self.assertEqual(view.approve_btn.cget("text"), "Chấp nhận gia nhập")
            self.assertEqual(view.reject_btn.cget("text"), "Từ chối")
            view.requests_tree.insert("", "end", iid="99", values=("An", "Lớp D22CQCN01", "12"))
            view.requests_tree.selection_set("99")
            self.assertEqual(view.requests_tree.selection(), ("99",))

            view._subjects = [{"MaMonHoc": 1, "KyHieuMonHoc": "LTM01", "TenMonHoc": "Lập trình mạng"}]
            view._communities = [{"MaCongDong": 1, "TenCongDong": "Đại học CNTT", "CapDo": "Truong"}]
            dlg = view.open_create_group_dialog()
            self.assertTrue(dlg.winfo_exists())
            view.new_name_var.set("Nhóm test")
            if view.create_subject_cb is not None and view.create_subject_cb["values"]:
                view.create_subject_cb.current(0)
            if view.create_comm_cb is not None and view.create_comm_cb["values"]:
                view.create_comm_cb.current(0)
            view.new_max_var.set("")  # type: ignore[arg-type]
            view.auth_token = self.tok_u1
            with patch("src.Modules.M06_NhomHoc__Bao.Views.m06_view.messagebox.showwarning"):
                view.create_group()
            self.assertIn("số nguyên", view.status_lbl.cget("text").lower())

            view._selected_leader_group_id = 10
            view.edit_cap_var.set("")  # type: ignore[arg-type]
            with patch("src.Modules.M06_NhomHoc__Bao.Views.m06_view.messagebox.showwarning"):
                view.update_capacity()
            self.assertIn("số nguyên", view.status_lbl.cget("text").lower())

            view._close_create_dialog()
            view.show_section("list")

            # C1: Join button must be enabled when group is DangTuyen and viewer hasn't joined
            with patch("src.Modules.M06_NhomHoc__Bao.Views.m06_view.run_async_tk", side_effect=lambda _w, fn, cb: cb((200, {
                "group": {
                    "MaNhomHoc": 12,
                    "TenNhom": "Nhóm đang tuyển",
                    "TenMonHoc": "LTM",
                    "TenCongDong": "Lớp D22",
                    "TenTruongNhom": "Bảo",
                    "MaTruongNhom": 1,
                    "SoThanhVienHienTai": 1,
                    "SoThanhVienToiDa": 5,
                    "SoDonChoDuyet": 0,
                    "TrangThai": "DangTuyen",
                    "TrangThaiCuaToi": None,
                    "VaiTroCuaToi": None,
                },
                "members": [],
                "pending_requests": [],
            }))):
                view.load_group_detail(12)
            self.assertEqual(str(view.join_btn.cget("state")), "normal")
            self.assertEqual(str(view.leave_btn.cget("state")), "disabled")
        finally:
            if dlg is not None and dlg.winfo_exists():
                dlg.destroy()
            del dlg
            view.destroy()
            del view
            root.update_idletasks()
            root.destroy()
            del root
            gc.collect()

    def test_hidden_and_deleted_group_detail_excluded(self) -> None:
        class _FakeCur:
            def __init__(self, row):
                self._row = row

            def execute(self, *_args, **_kwargs):
                return None

            def fetchone(self):
                return self._row

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

        class _FakeConn:
            def __init__(self, row):
                self._row = row

            def cursor(self):
                return _FakeCur(self._row)

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

        for hidden_status in ("BiAn", "DaXoa"):
            with patch.object(
                m06_model,
                "get_conn",
                return_value=_FakeConn({"MaNhomHoc": 77, "MaTruongNhom": 1, "TrangThai": hidden_status}),
            ):
                self.assertIsNone(m06_model.get_group_detail(77, viewer_id=1))

    def test_remove_member_and_disband_group(self) -> None:
        st, created = self._req(
            "/api/m06/groups",
            "POST",
            {"ma_mon_hoc": 1, "ma_cong_dong": 5, "ten_nhom": "Nhóm Kick & Disband", "so_thanh_vien_toi_da": 2},
            token=self.tok_u1,
        )
        self.assertEqual(st, 201)
        gid = created["group"]["MaNhomHoc"]

        # User 2 joins and gets approved -> group becomes DaDay (2/2)
        self.assertEqual(self._req(f"/api/m06/groups/{gid}/join", "POST", {}, token=self.tok_u2)[0], 201)
        st, rev = self._req(f"/api/m06/groups/{gid}/requests/2", "PUT", {"trang_thai": "DaThamGia"}, token=self.tok_u1)
        self.assertEqual(st, 200)
        self.assertEqual(rev["group"]["TrangThai"], "DaDay")

        # Non-leader cannot kick or disband
        self.assertEqual(self._req(f"/api/m06/groups/{gid}/members/1", "DELETE", token=self.tok_u2)[0], 403)
        self.assertEqual(self._req(f"/api/m06/groups/{gid}", "DELETE", token=self.tok_u2)[0], 403)

        # Leader cannot kick self (400)
        self.assertEqual(self._req(f"/api/m06/groups/{gid}/members/1", "DELETE", token=self.tok_u1)[0], 400)

        # Leader removes User 2 -> count=1, group reopens to DangTuyen
        st, kicked = self._req(f"/api/m06/groups/{gid}/members/2", "DELETE", token=self.tok_u1)
        self.assertEqual(st, 200)
        self.assertEqual(kicked["group"]["SoThanhVienHienTai"], 1)
        self.assertEqual(kicked["group"]["TrangThai"], "DangTuyen")

        # Leader disbands group -> DaDong, count=0
        st, disbanded = self._req(f"/api/m06/groups/{gid}", "DELETE", token=self.tok_u1)
        self.assertEqual(st, 200)
        self.assertEqual(disbanded["group"]["TrangThai"], "DaDong")
        self.assertEqual(disbanded["group"]["SoThanhVienHienTai"], 0)


if __name__ == "__main__":
    unittest.main()
