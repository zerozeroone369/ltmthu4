"""Unit & Integration tests cho M04: Tài liệu Học tập & Truyền tệp (Huy).
Kiểm thử tự động các ca:
- TC-12: Upload PDF dưới 20 MB (Thành công, lưu metadata và tệp tin).
- TC-13: Upload tệp sai định dạng hoặc quá 20 MB (Bị từ chối 400 Bad Request, không lưu).
- TC-14: Đánh giá tài liệu hai lần (Bị chặn theo quy tắc duy nhất, tính lại điểm trung bình chuẩn).
- Tải về tệp tin nguyên vẹn và tăng số lượt tải (SoLuotTai).
- Khởi tạo màn hình Desktop Tkinter (Smoke test).
"""
from __future__ import annotations

import io
import tempfile
import tkinter as tk
from pathlib import Path
from unittest.mock import patch

import pytest

from src.Modules.M04_TaiLieu_TepTin__Huy.Controllers import m04_controller
from src.Modules.M04_TaiLieu_TepTin__Huy.Models import m04_model
from src.Modules.M04_TaiLieu_TepTin__Huy.Services import m04_service
from src.Modules.M04_TaiLieu_TepTin__Huy.Views.m04_view import Module04View
from src.Shared.tcp_test_client import TCPTestClient


class FakeM04Repo:
    """Kho dữ liệu giả lập bộ nhớ cho MonHoc, TaiLieu, DanhGiaTaiLieu."""

    def __init__(self) -> None:
        self.communities = {
            1: {"MaCongDong": 1, "TenCongDong": "Đại học Kiến trúc Đà Nẵng", "CapDo": "Truong", "TrangThai": "DangHoatDong"},
        }
        self.subjects = {
            1: {"MaMonHoc": 1, "MaTruong": 1, "KyHieuMonHoc": "LTM01", "TenMonHoc": "Lập trình mạng", "SoTinChi": 3, "TrangThai": "DangMo"},
            2: {"MaMonHoc": 2, "MaTruong": 1, "KyHieuMonHoc": "CSDL01", "TenMonHoc": "Cơ sở dữ liệu", "SoTinChi": 3, "TrangThai": "DangMo"},
        }
        self.documents = {
            1: {
                "MaTaiLieu": 1,
                "MaNguoiDung": 1,
                "MaMonHoc": 1,
                "MaCongDong": 1,
                "TieuDe": "Đề cương ôn tập Lập trình mạng",
                "MoTa": "Slide và bài tập socket TCP/UDP",
                "TenTep": "de_cuong_ltm.pdf",
                "DuongDanTep": "uploads/documents/fake_de_cuong_ltm.pdf",
                "KichThuocByte": 102400,
                "SoLuotTai": 5,
                "DiemDanhGiaTB": 4.50,
                "TrangThai": "CongBo",
                "NgayTao": "2026-11-20 10:00:00",
                "TenMonHoc": "Lập trình mạng",
                "KyHieuMonHoc": "LTM01",
                "TenNguoiDang": "Nguyễn Duy",
                "EmailNguoiDang": "duy@dau.edu.vn",
                "TenCongDong": "Đại học Kiến trúc Đà Nẵng",
            }
        }
        self.ratings: list[dict] = [
            {"MaTaiLieu": 1, "MaNguoiDung": 2, "Diem": 5, "NhanXet": "Tài liệu rất hay!", "NgayDanhGia": "2026-11-21", "TenNguoiDanhGia": "Minh Huy", "AnhDaiDien": None},
            {"MaTaiLieu": 1, "MaNguoiDung": 3, "Diem": 4, "NhanXet": "Đầy đủ kiến thức", "NgayDanhGia": "2026-11-22", "TenNguoiDanhGia": "Gia Bảo", "AnhDaiDien": None},
        ]
        self.next_doc_id = 2
        self.next_subject_id = 3


@pytest.fixture
def fake_repo(tmp_path, monkeypatch):
    repo = FakeM04Repo()

    # Tạo tệp tin vật lý giả để test download
    fake_file = tmp_path / "fake_de_cuong_ltm.pdf"
    fake_file.write_bytes(b"%PDF-1.4 Fake PDF Content for Unit Test")
    repo.documents[1]["DuongDanTep"] = str(fake_file)

    monkeypatch.setattr(m04_service, "UPLOAD_DIR", tmp_path)

    # Monkeypatch model methods
    monkeypatch.setattr(m04_model, "list_subjects", lambda ma_truong=None, search="": [
        s for s in repo.subjects.values() if not search or search.lower() in s["TenMonHoc"].lower()
    ])
    monkeypatch.setattr(m04_model, "get_subject_by_id", lambda mid: repo.subjects.get(mid))
    monkeypatch.setattr(m04_model, "get_community_by_id", lambda cid: repo.communities.get(cid))
    monkeypatch.setattr(m04_model, "get_subject_by_code", lambda code: next((s for s in repo.subjects.values() if s["KyHieuMonHoc"] == code), None))

    def mock_create_subject(ma_truong, ky_hieu, ten_mon_hoc, so_tin_chi=3, trang_thai="DangMo"):
        sid = repo.next_subject_id
        repo.next_subject_id += 1
        sub = {"MaMonHoc": sid, "MaTruong": ma_truong, "KyHieuMonHoc": ky_hieu, "TenMonHoc": ten_mon_hoc, "SoTinChi": so_tin_chi, "TrangThai": trang_thai}
        repo.subjects[sid] = sub
        return sub

    monkeypatch.setattr(m04_model, "create_subject", mock_create_subject)

    def mock_create_document(ma_nguoi_dung, ma_mon_hoc, ma_cong_dong, tieu_de, mo_ta, ten_tep, duong_dan_tep, kich_thuoc_byte, trang_thai="CongBo"):
        did = repo.next_doc_id
        repo.next_doc_id += 1
        sub = repo.subjects.get(ma_mon_hoc, {})
        doc = {
            "MaTaiLieu": did,
            "MaNguoiDung": ma_nguoi_dung,
            "MaMonHoc": ma_mon_hoc,
            "MaCongDong": ma_cong_dong,
            "TieuDe": tieu_de,
            "MoTa": mo_ta,
            "TenTep": ten_tep,
            "DuongDanTep": duong_dan_tep,
            "KichThuocByte": kich_thuoc_byte,
            "SoLuotTai": 0,
            "DiemDanhGiaTB": 0.00,
            "TrangThai": trang_thai,
            "TenMonHoc": sub.get("TenMonHoc", ""),
            "KyHieuMonHoc": sub.get("KyHieuMonHoc", ""),
            "TenNguoiDang": "Sinh viên Test",
            "EmailNguoiDang": "test@dau.edu.vn",
            "TenCongDong": "Đại học Kiến trúc",
        }
        repo.documents[did] = doc
        return doc

    monkeypatch.setattr(m04_model, "create_document", mock_create_document)
    monkeypatch.setattr(m04_model, "get_document_by_id", lambda did: repo.documents.get(did))

    def mock_list_documents(keyword="", ma_mon_hoc=None, ma_cong_dong=None, limit=20, offset=0):
        docs = list(repo.documents.values())
        if ma_mon_hoc:
            docs = [d for d in docs if d["MaMonHoc"] == ma_mon_hoc]
        if keyword:
            docs = [d for d in docs if keyword.lower() in d["TieuDe"].lower() or keyword.lower() in d["MoTa"].lower()]
        return docs[offset:offset+limit], len(docs)

    monkeypatch.setattr(m04_model, "list_documents", mock_list_documents)

    def mock_increment_download(did):
        if did in repo.documents:
            repo.documents[did]["SoLuotTai"] += 1
            return repo.documents[did]["SoLuotTai"]
        return 0

    monkeypatch.setattr(m04_model, "increment_download_count", mock_increment_download)

    monkeypatch.setattr(m04_model, "has_user_rated", lambda did, uid: any(
        r["MaTaiLieu"] == did and r["MaNguoiDung"] == uid for r in repo.ratings
    ))

    def mock_add_rating(did, uid, diem, nhan_xet=""):
        r = {"MaTaiLieu": did, "MaNguoiDung": uid, "Diem": diem, "NhanXet": nhan_xet, "TenNguoiDanhGia": "User Rated", "AnhDaiDien": None}
        repo.ratings.append(r)
        return r

    monkeypatch.setattr(m04_model, "add_rating", mock_add_rating)

    def mock_recalc_rating(did):
        scores = [r["Diem"] for r in repo.ratings if r["MaTaiLieu"] == did]
        avg = round(sum(scores) / len(scores), 2) if scores else 0.00
        if did in repo.documents:
            repo.documents[did]["DiemDanhGiaTB"] = avg
        return avg

    monkeypatch.setattr(m04_model, "recalculate_average_rating", mock_recalc_rating)
    monkeypatch.setattr(m04_model, "list_document_ratings", lambda did, limit=50: [
        r for r in repo.ratings if r["MaTaiLieu"] == did
    ][:limit])

    def mock_delete_document(did):
        if did in repo.documents:
            repo.documents.pop(did, None)
            repo.ratings = [r for r in repo.ratings if r["MaTaiLieu"] != did]
            return True
        return False

    monkeypatch.setattr(m04_model, "delete_document", mock_delete_document)

    return repo


@pytest.fixture
def client(fake_repo, monkeypatch):
    user = {
        "user_id": 10,
        "email": "huy@dau.edu.vn",
        "role": "SinhVien",
        "user_data": {"HoTen": "Hoàng Gia Huy"},
    }
    monkeypatch.setattr(m04_controller, "verify_token", lambda _tok="": user)
    monkeypatch.setattr(m04_controller, "optional_user", lambda _tok="": user)

    with TCPTestClient() as test_client:
        yield test_client


# =========================================================================
# TEST CASES
# =========================================================================

def test_m04_status(client):
    """Kiểm tra endpoint status của M4."""
    resp = client.get("/api/m04/status")
    assert resp.status_code == 200
    data = resp.json()
    assert data["ok"] is True
    assert data["module"] == "M4"
    assert data["owner"] == "Huy"
    assert "TaiLieu" in data["tables"]


def test_subjects_list_and_create(client):
    """Kiểm tra danh mục môn học."""
    resp = client.get("/api/m04/subjects")
    assert resp.status_code == 200
    assert resp.json()["total"] >= 2

    # Thêm môn mới
    resp_create = client.post(
        "/api/m04/subjects",
        json={"ma_truong": 1, "ky_hieu": "CTDL01", "ten_mon_hoc": "Cấu trúc dữ liệu", "so_tin_chi": 4},
    )
    assert resp_create.status_code == 201
    assert resp_create.json()["subject"]["KyHieuMonHoc"] == "CTDL01"


def test_tc12_upload_pdf_under_20mb(client):
    """
    TC-12: Upload PDF dưới 20 MB (M4, FR-04).
    Kết quả mong đợi: Lưu tệp thành công, trả về bản ghi TaiLieu với đầy đủ metadata.
    """
    pdf_content = b"%PDF-1.4 Sample Document Content For Testing"
    files = {"file": ("tailieu_on_tap.pdf", io.BytesIO(pdf_content), "application/pdf")}
    data = {
        "tieu_de": "Tài liệu ôn thi Lập trình mạng",
        "ma_mon_hoc": 1,
        "ma_cong_dong": 1,
        "mo_ta": "Tổng hợp lý thuyết và câu hỏi trắc nghiệm",
    }

    resp = client.post("/api/m04/documents/upload", data=data, files=files)
    assert resp.status_code == 201
    doc = resp.json()["document"]
    assert doc["TieuDe"] == "Tài liệu ôn thi Lập trình mạng"
    assert doc["TenTep"] == "tailieu_on_tap.pdf"
    assert doc["KichThuocByte"] == len(pdf_content)
    assert doc["SoLuotTai"] == 0


def test_tc13_upload_invalid_format_and_oversize(client, monkeypatch):
    """
    TC-13: Upload tệp sai định dạng hoặc quá 20 MB (M4, NFR-05).
    Kết quả mong đợi: Bị từ chối với HTTP 400 Bad Request, không lưu vào hệ thống.
    """
    # 1. Sai định dạng (.exe)
    exe_content = b"MZ executable content"
    files_exe = {"file": ("virus.exe", io.BytesIO(exe_content), "application/octet-stream")}
    resp_exe = client.post(
        "/api/m04/documents/upload",
        data={"tieu_de": "File chạy độc hại", "ma_mon_hoc": 1, "ma_cong_dong": 1},
        files=files_exe,
    )
    assert resp_exe.status_code == 400
    assert "không được hỗ trợ" in resp_exe.json()["detail"]

    # 2. Vượt quá 20 MB
    oversize_bytes = 21 * 1024 * 1024  # 21 MB
    # Giả lập kiểm tra kích thước thông qua service
    with pytest.raises(Exception) as excinfo:
        m04_service.validate_file_format_and_size("large_file.pdf", oversize_bytes)
    assert "vượt quá giới hạn tối đa 20 MB" in str(excinfo.value.detail)


def test_download_document_increments_counter(client):
    """
    Kiểm tra tải xuống tài liệu: Tệp tải về thành công và số lượt tải (SoLuotTai) tăng lên.
    """
    resp = client.get("/api/m04/documents/1/download")
    assert resp.status_code == 200
    assert resp.content == b"%PDF-1.4 Fake PDF Content for Unit Test"
    # Lượt tải ban đầu là 5, sau khi tải phải là 6
    assert resp.headers.get("X-Download-Count") == "6"


def test_tc14_rate_document_twice_blocked(client):
    """
    TC-14: Đánh giá tài liệu hai lần (M4, FR-04).
    Kết quả mong đợi:
    - Lần 1: Thành công, cập nhật điểm trung bình chuẩn xác.
    - Lần 2: Bị chặn bởi quy tắc duy nhất (HTTP 400 Bad Request).
    """
    # Lần 1: Sinh viên (ID 10) đánh giá 5 sao
    resp1 = client.post("/api/m04/documents/1/rate", json={"diem": 5, "nhan_xet": "Tài liệu cực kỳ bổ ích"})
    assert resp1.status_code == 200
    data1 = resp1.json()
    assert data1["ok"] is True
    # (5 + 4 + 5) / 3 = 4.67
    assert data1["new_average_score"] == 4.67

    # Lần 2: Sinh viên (ID 10) tiếp tục gửi đánh giá lần 2 -> Bị chặn
    resp2 = client.post("/api/m04/documents/1/rate", json={"diem": 4, "nhan_xet": "Đánh giá lại lần nữa"})
    assert resp2.status_code == 400
    assert "chỉ được đánh giá 1 lần" in resp2.json()["detail"]


def test_search_and_filter_documents(client):
    """Kiểm tra tìm kiếm và lọc danh sách tài liệu."""
    resp = client.get("/api/m04/documents/search", params={"keyword": "đề cương", "ma_mon_hoc": 1})
    assert resp.status_code == 200
    items = resp.json()["items"]
    assert len(items) >= 1
    assert "Lập trình mạng" in items[0]["TieuDe"]


def test_upload_invalid_community_no_orphan_and_hidden_doc_blocked(client, fake_repo, tmp_path):
    """Upload sai ma_cong_dong bị từ chối 404 không để lại tệp rác; tài liệu không CongBo bị chặn."""
    before_files = set(tmp_path.iterdir())
    resp = client.post(
        "/api/m04/documents/upload",
        data={"tieu_de": "Test bad community", "ma_mon_hoc": 1, "ma_cong_dong": 999},
        files={"file": ("../../evil.pdf", io.BytesIO(b"%PDF-1.4 hi"), "application/pdf")},
    )
    assert resp.status_code == 404
    assert set(tmp_path.iterdir()) == before_files

    fake_repo.documents[1]["TrangThai"] = "BiAn"
    assert client.get("/api/m04/documents/1").status_code == 404
    assert client.get("/api/m04/documents/1/download").status_code == 404
    assert client.post("/api/m04/documents/1/rate", json={"diem": 5}).status_code == 404


def test_self_rating_blocked_and_owner_delete_document(client, fake_repo):
    """Tác giả không được tự đánh giá tài liệu của mình; chỉ tác giả/Admin được xóa tài liệu."""
    # User 10 uploads a document -> doc id 2
    files = {"file": ("my_notes.pdf", io.BytesIO(b"%PDF-1.4 own doc"), "application/pdf")}
    up = client.post(
        "/api/m04/documents/upload",
        data={"tieu_de": "Ghi chú của tôi", "ma_mon_hoc": 1, "ma_cong_dong": 1},
        files=files,
    )
    assert up.status_code == 201
    own_id = up.json()["document"]["MaTaiLieu"]

    # Self-rating is blocked (400)
    self_rate = client.post(f"/api/m04/documents/{own_id}/rate", json={"diem": 5, "nhan_xet": "Tự khen"})
    assert self_rate.status_code == 400
    assert "tự đánh giá" in self_rate.json()["detail"].lower()

    # Non-owner (User 10) cannot delete User 1's document #1 (403)
    del_other = client.delete("/api/m04/documents/1")
    assert del_other.status_code == 403

    # Owner (User 10) can delete own document (200)
    del_own = client.delete(f"/api/m04/documents/{own_id}")
    assert del_own.status_code == 200
    assert del_own.json()["ok"] is True
    assert own_id not in fake_repo.documents


def test_m04_tkinter_view_smoke():
    """Smoke test giao diện Desktop Tkinter Module04View."""
    try:
        root = tk.Tk()
    except tk.TclError as e:
        pytest.skip(f"No GUI display available: {e}")
    root.withdraw()
    view = Module04View(root, server_url="127.0.0.1:9000")
    assert view is not None
    root.update_idletasks()
    root.destroy()
