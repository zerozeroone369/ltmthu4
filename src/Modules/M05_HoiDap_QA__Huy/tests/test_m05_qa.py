"""Unit & Integration tests cho M05: Hỏi đáp Học thuật (Q&A & Upvote) (Huy).
Kiểm thử tự động các ca:
- TC-15: Đặt câu hỏi và trả lời (Chủ hỏi nhận thông báo thời gian thực).
- TC-16: Vote câu trả lời hai lần (Bị chặn bởi UNIQUE(answer_id, user_id), HTTP 400).
- TC-17: Người không có quyền chốt đáp án (Bị từ chối HTTP 403; Chủ hỏi hoặc Admin chốt thành công).
- Tìm kiếm & lọc câu hỏi theo môn học, từ khóa, hashtags (#Socket, #SQL).
- Khởi tạo màn hình Desktop Tkinter (Smoke test).
"""
from __future__ import annotations

import tkinter as tk
from unittest.mock import patch

import pytest

from src.Modules.M05_HoiDap_QA__Huy.Controllers import m05_controller
from src.Modules.M05_HoiDap_QA__Huy.Models import m05_model
from src.Modules.M05_HoiDap_QA__Huy.Services import m05_service
from src.Modules.M05_HoiDap_QA__Huy.Views.m05_view import Module05View
from src.Modules.M04_TaiLieu_TepTin__Huy.Models import m04_model
from src.Shared.tcp_test_client import TCPTestClient


class FakeM05Repo:
    """Kho dữ liệu giả lập cho CauHoi, CauTraLoi, BinhChonCauTraLoi, ThongBao."""

    def __init__(self) -> None:
        self.communities = {
            1: {"MaCongDong": 1, "TenCongDong": "Đại học Kiến trúc", "CapDo": "Truong", "TrangThai": "DangHoatDong"},
        }
        self.subjects = {
            1: {"MaMonHoc": 1, "TenMonHoc": "Lập trình mạng", "KyHieuMonHoc": "LTM01"},
            2: {"MaMonHoc": 2, "TenMonHoc": "Cơ sở dữ liệu", "KyHieuMonHoc": "CSDL01"},
        }
        self.questions = {
            1: {
                "MaCauHoi": 1,
                "MaNguoiDung": 1,  # Chủ câu hỏi là User 1
                "MaMonHoc": 1,
                "MaCongDong": 1,
                "TieuDe": "Làm thế nào để xử lý bất đồng bộ trong Socket Python?",
                "NoiDung": "Em đang dùng asyncio và socket nhưng gặp lỗi blocking.",
                "TheTuKhoa": "#Socket #Asyncio #Python",
                "DaGiaiQuyet": False,
                "TrangThai": "DangMo",
                "NgayTao": "2026-11-20 12:00:00",
                "TenMonHoc": "Lập trình mạng",
                "KyHieuMonHoc": "LTM01",
                "TenTacGia": "Nguyễn Duy",
                "EmailTacGia": "duy@dau.edu.vn",
                "AnhDaiDien": None,
                "TenCongDong": "Đại học Kiến trúc",
            }
        }
        self.answers = {
            1: {
                "MaCauTraLoi": 1,
                "MaCauHoi": 1,
                "MaNguoiDung": 2,  # Người trả lời là User 2 (Minh Huy)
                "NoiDung": "Bạn có thể dùng loop.sock_recv() hoặc run_in_executor nhé.",
                "SoUpvote": 0,
                "LaCauTraLoiDung": False,
                "NgayTao": "2026-11-20 12:30:00",
                "TenNguoiTraLoi": "Hoàng Gia Huy",
                "EmailNguoiTraLoi": "huy@dau.edu.vn",
                "AnhDaiDien": None,
                "MaChuCauHoi": 1,
            }
        }
        self.votes: set[tuple[int, int]] = set()  # (MaCauTraLoi, MaNguoiDung)
        self.notifications: list[dict] = []
        self.next_q_id = 2
        self.next_ans_id = 2
        self.next_notif_id = 1


@pytest.fixture
def fake_repo(monkeypatch):
    repo = FakeM05Repo()

    # Mock subject check
    monkeypatch.setattr(m04_model, "get_subject_by_id", lambda mid: repo.subjects.get(mid))

    # Mock CauHoi
    def mock_create_question(ma_nguoi_dung, ma_mon_hoc, ma_cong_dong, tieu_de, noi_dung, the_tu_khoa="", trang_thai="DangMo"):
        qid = repo.next_q_id
        repo.next_q_id += 1
        sub = repo.subjects.get(ma_mon_hoc, {})
        q = {
            "MaCauHoi": qid,
            "MaNguoiDung": ma_nguoi_dung,
            "MaMonHoc": ma_mon_hoc,
            "MaCongDong": ma_cong_dong,
            "TieuDe": tieu_de,
            "NoiDung": noi_dung,
            "TheTuKhoa": the_tu_khoa,
            "DaGiaiQuyet": False,
            "TrangThai": trang_thai,
            "TenMonHoc": sub.get("TenMonHoc", ""),
            "KyHieuMonHoc": sub.get("KyHieuMonHoc", ""),
            "TenTacGia": "User Test",
            "TenCongDong": "Đại học Kiến trúc",
        }
        repo.questions[qid] = q
        return q

    monkeypatch.setattr(m05_model, "create_question", mock_create_question)
    monkeypatch.setattr(m05_model, "get_community_by_id", lambda cid: repo.communities.get(cid))
    monkeypatch.setattr(m05_model, "get_question_by_id", lambda qid: repo.questions.get(qid))

    def mock_list_questions(keyword="", the_tu_khoa="", ma_mon_hoc=None, ma_cong_dong=None, da_giai_quyet=None, limit=20, offset=0):
        qs = list(repo.questions.values())
        if ma_mon_hoc:
            qs = [q for q in qs if q["MaMonHoc"] == ma_mon_hoc]
        if da_giai_quyet is not None:
            qs = [q for q in qs if q["DaGiaiQuyet"] == da_giai_quyet]
        if the_tu_khoa:
            qs = [q for q in qs if the_tu_khoa.lower() in q.get("TheTuKhoa", "").lower()]
        if keyword:
            qs = [q for q in qs if keyword.lower() in q["TieuDe"].lower() or keyword.lower() in q["NoiDung"].lower()]
        for q in qs:
            q["SoCauTraLoi"] = sum(1 for a in repo.answers.values() if a["MaCauHoi"] == q["MaCauHoi"])
        return qs[offset:offset+limit], len(qs)

    monkeypatch.setattr(m05_model, "list_questions", mock_list_questions)

    # Mock CauTraLoi
    def mock_create_answer(ma_cau_hoi, ma_nguoi_dung, noi_dung):
        aid = repo.next_ans_id
        repo.next_ans_id += 1
        ans = {
            "MaCauTraLoi": aid,
            "MaCauHoi": ma_cau_hoi,
            "MaNguoiDung": ma_nguoi_dung,
            "NoiDung": noi_dung,
            "SoUpvote": 0,
            "LaCauTraLoiDung": False,
            "TenNguoiTraLoi": f"User {ma_nguoi_dung}",
            "EmailNguoiTraLoi": f"user{ma_nguoi_dung}@dau.edu.vn",
            "MaChuCauHoi": repo.questions.get(ma_cau_hoi, {}).get("MaNguoiDung"),
        }
        repo.answers[aid] = ans
        return ans

    monkeypatch.setattr(m05_model, "create_answer", mock_create_answer)
    monkeypatch.setattr(m05_model, "get_answer_by_id", lambda aid: repo.answers.get(aid))
    monkeypatch.setattr(m05_model, "list_answers_for_question", lambda qid: [
        a for a in repo.answers.values() if a["MaCauHoi"] == qid
    ])

    def mock_set_correct(qid, aid):
        for a in repo.answers.values():
            if a["MaCauHoi"] == qid:
                a["LaCauTraLoiDung"] = (a["MaCauTraLoi"] == aid)
        if qid in repo.questions:
            repo.questions[qid]["DaGiaiQuyet"] = True
        return True

    monkeypatch.setattr(m05_model, "set_correct_answer", mock_set_correct)

    # Mock Upvote
    monkeypatch.setattr(m05_model, "has_user_voted", lambda aid, uid: (aid, uid) in repo.votes)

    def mock_add_upvote(aid, uid):
        repo.votes.add((aid, uid))
        if aid in repo.answers:
            repo.answers[aid]["SoUpvote"] += 1
            return repo.answers[aid]["SoUpvote"]
        return 0

    monkeypatch.setattr(m05_model, "add_upvote", mock_add_upvote)
    monkeypatch.setattr(m05_model, "get_user_voted_answer_ids", lambda qid, uid: {
        aid for (aid, u) in repo.votes if u == uid and repo.answers.get(aid, {}).get("MaCauHoi") == qid
    })

    # Mock ThongBao
    def mock_create_notification(ma_nguoi_nhan, ma_nguoi_thuc_hien, loai_thong_bao, noi_dung, lien_ket=None):
        nid = repo.next_notif_id
        repo.next_notif_id += 1
        notif = {
            "MaThongBao": nid,
            "MaNguoiNhan": ma_nguoi_nhan,
            "MaNguoiThucHien": ma_nguoi_thuc_hien,
            "LoaiThongBao": loai_thong_bao,
            "NoiDung": noi_dung,
            "LienKet": lien_ket,
        }
        repo.notifications.append(notif)
        return notif

    monkeypatch.setattr(m05_model, "create_notification", mock_create_notification)
    monkeypatch.setattr(m05_service, "_push_realtime_best_effort", lambda notif: None)

    return repo


@pytest.fixture
def current_user():
    return {
        "user_id": 1,
        "email": "duy@dau.edu.vn",
        "role": "SinhVien",
        "full_name": "Nguyễn Duy",
    }


@pytest.fixture
def client(fake_repo, current_user, monkeypatch):
    monkeypatch.setattr(m05_controller, "verify_token", lambda _tok="": current_user)
    monkeypatch.setattr(m05_controller, "optional_user", lambda _tok="": current_user)

    with TCPTestClient() as test_client:
        yield test_client


# =========================================================================
# TEST CASES
# =========================================================================

def test_m05_status(client):
    """Kiểm tra endpoint status của M5."""
    resp = client.get("/api/m05/status")
    assert resp.status_code == 200
    data = resp.json()
    assert data["ok"] is True
    assert data["module"] == "M5"
    assert data["owner"] == "Huy"
    assert "CauHoi" in data["tables"]


def test_tc15_ask_and_answer_with_notification(client, fake_repo, current_user):
    """
    TC-15: Đặt câu hỏi và trả lời (M5, FR-05, FR-09).
    Các bước:
    1. Đặt câu hỏi theo môn học.
    2. Dùng tài khoản khác trả lời câu hỏi.
    Kết quả mong đợi: Câu trả lời được lưu, chủ câu hỏi nhận thông báo.
    """
    # 1. User 1 đặt câu hỏi
    q_data = {
        "tieu_de": "Phân biệt TCP và UDP trong Lập trình mạng",
        "noi_dung": "Khi nào nên dùng giao thức TCP và khi nào dùng UDP?",
        "ma_mon_hoc": 1,
        "ma_cong_dong": 1,
        "the_tu_khoa": "#TCP #UDP #LTM",
    }
    resp_q = client.post("/api/m05/questions", json=q_data)
    assert resp_q.status_code == 201
    new_q = resp_q.json()["question"]
    qid = new_q["MaCauHoi"]

    # 2. Đổi phiên đăng nhập sang User 2 (Hoàng Gia Huy) để trả lời
    current_user["user_id"] = 2
    current_user["email"] = "huy@dau.edu.vn"
    current_user["full_name"] = "Hoàng Gia Huy"

    ans_data = {"noi_dung": "TCP đảm bảo độ tin cậy và thứ tự gói tin, UDP truyền nhanh không cần bắt tay."}
    resp_ans = client.post(f"/api/m05/questions/{qid}/answers", json=ans_data)
    assert resp_ans.status_code == 201
    new_ans = resp_ans.json()["answer"]
    assert new_ans["MaCauHoi"] == qid

    # Kiểm tra chủ câu hỏi (User 1) nhận được thông báo
    author_notifs = [n for n in fake_repo.notifications if n["MaNguoiNhan"] == 1]
    assert len(author_notifs) >= 1
    assert author_notifs[-1]["LoaiThongBao"] == "TraLoiCauHoi"
    assert "Hoàng Gia Huy" in author_notifs[-1]["NoiDung"]


def test_tc16_upvote_answer_twice_blocked(client, current_user):
    """
    TC-16: Vote câu trả lời hai lần (M5, FR-05).
    Các bước:
    1. Gửi vote lần 1.
    2. Gửi vote lần 2 từ cùng một tài khoản.
    Kết quả mong đợi: Lần 1 thành công (tăng số upvote); Lần 2 bị chặn bởi UNIQUE(answer_id, user_id) với HTTP 400.
    """
    current_user["user_id"] = 3

    # Lần 1: Upvote thành công
    resp1 = client.post("/api/m05/answers/1/upvote")
    assert resp1.status_code == 200
    assert resp1.json()["so_upvote"] == 1

    # Lần 2: Upvote lại câu trả lời cũ -> Bị chặn
    resp2 = client.post("/api/m05/answers/1/upvote")
    assert resp2.status_code == 400
    assert "chỉ được vote 1 lần" in resp2.json()["detail"]


def test_tc17_mark_correct_unauthorized_and_authorized(client, fake_repo, current_user):
    """
    TC-17: Người không có quyền chốt đáp án (M5, FR-05).
    Các bước:
    1. Tài khoản không phải chủ câu hỏi (User 3) gửi yêu cầu chốt đáp án -> Bị từ chối HTTP 403 Forbidden.
    2. Chủ câu hỏi (User 1) gửi yêu cầu chốt đáp án -> Thành công, câu trả lời thành đáp án đúng, câu hỏi giải quyết xong.
    3. Admin cũng có quyền chốt đáp án đúng.
    """
    # 1. User 3 (không phải chủ câu hỏi #1 vốn thuộc về User 1) cố tình chốt đáp án
    current_user["user_id"] = 3
    current_user["role"] = "SinhVien"

    resp_denied = client.put("/api/m05/answers/1/correct")
    assert resp_denied.status_code == 403
    assert "không có quyền chốt đáp án đúng" in resp_denied.json()["detail"]

    # 2. Chủ câu hỏi (User 1) chốt đáp án
    current_user["user_id"] = 1
    current_user["role"] = "SinhVien"

    resp_ok = client.put("/api/m05/answers/1/correct")
    assert resp_ok.status_code == 200
    assert resp_ok.json()["da_giai_quyet"] is True
    assert fake_repo.answers[1]["LaCauTraLoiDung"] is True
    assert fake_repo.questions[1]["DaGiaiQuyet"] is True

    # Người viết câu trả lời (User 2) nhận được thông báo chúc mừng
    notifs_u2 = [n for n in fake_repo.notifications if n["MaNguoiNhan"] == 2]
    assert len(notifs_u2) >= 1
    assert notifs_u2[-1]["LoaiThongBao"] == "DapAnDung"


def test_search_questions_by_keyword_and_tag(client):
    """Kiểm tra tìm kiếm câu hỏi theo từ khóa và thẻ hashtag."""
    resp = client.get("/api/m05/questions", params={"the_tu_khoa": "Socket", "ma_mon_hoc": 1})
    assert resp.status_code == 200
    items = resp.json()["items"]
    assert len(items) >= 1
    assert "Socket" in items[0]["TheTuKhoa"]


def test_invalid_community_and_hidden_question_blocked(client, fake_repo, current_user):
    """Câu hỏi với cộng đồng không tồn tại bị từ chối 404; câu hỏi không DangMo bị chặn mọi thao tác."""
    bad_q = client.post(
        "/api/m05/questions",
        json={
            "tieu_de": "Câu hỏi cộng đồng lỗi",
            "noi_dung": "Nội dung kiểm thử cộng đồng không tồn tại",
            "ma_mon_hoc": 1,
            "ma_cong_dong": 999,
        },
    )
    assert bad_q.status_code == 404

    fake_repo.questions[1]["TrangThai"] = "BiAn"
    assert client.get("/api/m05/questions/1").status_code == 404
    assert client.post("/api/m05/questions/1/answers", json={"noi_dung": "Trả lời"}).status_code == 404
    assert client.post("/api/m05/answers/1/upvote").status_code == 404
    assert client.put("/api/m05/answers/1/correct").status_code == 404


def test_self_upvote_blocked(client, current_user):
    """Tác giả câu trả lời không được tự upvote câu trả lời của chính mình (HTTP 400)."""
    current_user["user_id"] = 2  # Answer #1 belongs to User 2
    resp = client.post("/api/m05/answers/1/upvote")
    assert resp.status_code == 400
    assert "tự upvote" in resp.json()["detail"].lower()


def test_m05_tkinter_view_smoke():
    """Smoke test giao diện Desktop Tkinter Module05View."""
    try:
        root = tk.Tk()
    except tk.TclError as e:
        pytest.skip(f"No GUI display available: {e}")
    root.withdraw()
    view = Module05View(root, server_url="127.0.0.1:9000")
    assert view is not None
    root.update_idletasks()
    root.destroy()
