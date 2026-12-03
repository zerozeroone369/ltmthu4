"""Nghiệp vụ (Service) cho M5: Hỏi đáp Học thuật (Q&A & Upvote) (Huy).
Xử lý:
- Đặt câu hỏi theo môn học kèm thẻ từ khóa (FR-05).
- Trả lời câu hỏi & phát thông báo thời gian thực tới chủ câu hỏi (TC-15).
- Upvote câu trả lời hữu ích, chặn vote trùng lặp bằng UNIQUE (TC-16).
- Kiểm soát phân quyền chốt đáp án đúng: chỉ chủ câu hỏi hoặc Quản trị viên (TC-17).
"""
from __future__ import annotations

from src.Shared.errors import AppError
from src.Shared.middlewares.realtime_helper import manager

from ..Models import m05_model as model
from ...M04_TaiLieu_TepTin__Huy.Models import m04_model


def _push_realtime_best_effort(notification: dict | None) -> None:
    """Đẩy thông báo thời gian thực trực tiếp qua kênh TCP Socket của người nhận."""
    if not notification:
        return
    try:
        manager.send_notification(
            str(notification["MaNguoiNhan"]),
            "notification",
            {
                "type": notification["LoaiThongBao"],
                "content": notification["NoiDung"],
                "link": notification.get("LienKet"),
            },
        )
    except Exception:
        pass


def create_question(
    user_id: int,
    ma_mon_hoc: int,
    ma_cong_dong: int,
    tieu_de: str,
    noi_dung: str,
    the_tu_khoa: str = "",
) -> dict:
    """Tạo câu hỏi học thuật mới (TC-15: Đặt câu hỏi và trả lời)."""
    if not tieu_de.strip():
        raise AppError(status_code=400, detail="Tiêu đề câu hỏi không được để trống.")
    if not noi_dung.strip():
        raise AppError(status_code=400, detail="Nội dung câu hỏi không được để trống.")

    # Kiểm tra môn học tồn tại (Quy tắc nghiệp vụ: Môn học không tồn tại -> từ chối)
    subject = m04_model.get_subject_by_id(ma_mon_hoc)
    if not subject:
        raise AppError(status_code=404, detail="Môn học không tồn tại trong hệ thống đào tạo.")

    # Kiểm tra cộng đồng tồn tại (FK)
    community = model.get_community_by_id(ma_cong_dong)
    if not community:
        raise AppError(status_code=404, detail="Cộng đồng không tồn tại hoặc đã ngừng hoạt động.")

    # Chuẩn hóa thẻ từ khóa (hashtags) — đảm bảo mọi thẻ đều có tiền tố '#'
    tags = the_tu_khoa.strip()
    if tags:
        words = [w.strip("# ") for w in tags.replace(",", " ").split() if w.strip("# ")]
        tags = " ".join(f"#{w}" for w in words)

    try:
        return model.create_question(
            ma_nguoi_dung=user_id,
            ma_mon_hoc=ma_mon_hoc,
            ma_cong_dong=ma_cong_dong,
            tieu_de=tieu_de,
            noi_dung=noi_dung,
            the_tu_khoa=tags,
        )
    except ValueError as exc:
        raise AppError(status_code=400, detail=f"Không thể tạo câu hỏi: {exc}") from exc


def search_questions(
    keyword: str = "",
    the_tu_khoa: str = "",
    ma_mon_hoc: int | None = None,
    ma_cong_dong: int | None = None,
    da_giai_quyet: bool | None = None,
    limit: int = 20,
    offset: int = 0,
) -> dict:
    """Tìm kiếm câu hỏi phân trang theo môn, từ khóa, thẻ và trạng thái."""
    items, total = model.list_questions(
        keyword=keyword,
        the_tu_khoa=the_tu_khoa,
        ma_mon_hoc=ma_mon_hoc,
        ma_cong_dong=ma_cong_dong,
        da_giai_quyet=da_giai_quyet,
        limit=limit,
        offset=offset,
    )
    return {
        "items": items,
        "total": total,
        "limit": limit,
        "offset": offset,
    }


def get_question_detail(question_id: int, current_user_id: int | None = None) -> dict:
    """Xem chi tiết câu hỏi và danh sách câu trả lời (xếp theo vote/đáp án đúng)."""
    question = model.get_question_by_id(question_id)
    if not question or question.get("TrangThai") != "DangMo":
        raise AppError(status_code=404, detail="Câu hỏi không tồn tại.")

    answers = model.list_answers_for_question(question_id)

    # Đánh dấu những câu trả lời mà user hiện tại đã upvote
    voted_ids = set()
    if current_user_id:
        voted_ids = model.get_user_voted_answer_ids(question_id, current_user_id)

    for ans in answers:
        ans["da_vote"] = ans["MaCauTraLoi"] in voted_ids

    return {
        "question": question,
        "answers": answers,
    }


def post_answer(
    question_id: int,
    user_id: int,
    user_name: str,
    noi_dung: str,
) -> dict:
    """
    Gửi câu trả lời cho câu hỏi (TC-15).
    Tự động thông báo cho chủ câu hỏi.
    """
    if not noi_dung.strip():
        raise AppError(status_code=400, detail="Nội dung câu trả lời không được để trống.")

    question = model.get_question_by_id(question_id)
    if not question or question.get("TrangThai") != "DangMo":
        raise AppError(status_code=404, detail="Câu hỏi không tồn tại.")

    answer = model.create_answer(
        ma_cau_hoi=question_id,
        ma_nguoi_dung=user_id,
        noi_dung=noi_dung,
    )

    # Nếu người trả lời khác với chủ câu hỏi -> Gửi thông báo cho chủ câu hỏi (TC-15)
    if question["MaNguoiDung"] != user_id:
        notif = model.create_notification(
            ma_nguoi_nhan=question["MaNguoiDung"],
            ma_nguoi_thuc_hien=user_id,
            loai_thong_bao="TraLoiCauHoi",
            noi_dung=f"{user_name} đã trả lời câu hỏi: '{question['TieuDe'][:40]}...'",
            lien_ket=f"/questions/{question_id}",
        )
        _push_realtime_best_effort(notif)

    return answer


def upvote_answer(answer_id: int, user_id: int) -> dict:
    """
    Upvote cho câu trả lời hữu ích (TC-16).
    Ràng buộc UNIQUE(answer_id, user_id): Chặn vote lần hai -> HTTP 400.
    """
    answer = model.get_answer_by_id(answer_id)
    if not answer:
        raise AppError(status_code=404, detail="Câu trả lời không tồn tại.")

    question = model.get_question_by_id(answer["MaCauHoi"])
    if not question or question.get("TrangThai") != "DangMo":
        raise AppError(status_code=404, detail="Câu hỏi không tồn tại.")

    if answer.get("MaNguoiDung") is not None and int(answer["MaNguoiDung"]) == int(user_id):
        raise AppError(
            status_code=400,
            detail="Bạn không thể tự upvote câu trả lời của chính mình.",
        )

    # Kiểm tra người dùng đã vote câu này chưa (TC-16)
    if model.has_user_voted(answer_id, user_id):
        raise AppError(
            status_code=400,
            detail="Bạn đã vote cho câu trả lời này rồi. Mỗi sinh viên chỉ được vote 1 lần.",
        )

    try:
        new_upvotes = model.add_upvote(answer_id, user_id)
    except ValueError as exc:
        if "DUPLICATE_UPVOTE" in str(exc):
            raise AppError(
                status_code=400,
                detail="Bạn đã vote cho câu trả lời này rồi. Mỗi sinh viên chỉ được vote 1 lần.",
            ) from exc
        raise AppError(status_code=400, detail=str(exc)) from exc
    return {
        "answer_id": answer_id,
        "so_upvote": new_upvotes,
    }


def mark_correct_answer(
    answer_id: int,
    user_id: int,
    user_role: str,
    user_name: str = "",
) -> dict:
    """
    Chốt đáp án đúng cho câu hỏi (TC-17).
    Chỉ CHỦ CÂU HỎI hoặc ADMIN mới có quyền chốt -> Nếu khác thì HTTP 403 Forbidden.
    """
    answer = model.get_answer_by_id(answer_id)
    if not answer:
        raise AppError(status_code=404, detail="Câu trả lời không tồn tại.")

    question_id = answer["MaCauHoi"]
    question = model.get_question_by_id(question_id)
    if not question or question.get("TrangThai") != "DangMo":
        raise AppError(status_code=404, detail="Câu hỏi không tồn tại.")

    # Kiểm tra quyền: phải là chủ câu hỏi HOẶC Quản trị viên (TC-17)
    is_owner = (question["MaNguoiDung"] == user_id)
    is_admin = (user_role == "QuanTriVien")

    if not is_owner and not is_admin:
        raise AppError(
            status_code=403,
            detail="Bạn không có quyền chốt đáp án đúng. Chỉ tác giả câu hỏi hoặc Quản trị viên mới có quyền này.",
        )

    model.set_correct_answer(question_id, answer_id)

    # Thông báo cho người viết câu trả lời được chọn
    if answer["MaNguoiDung"] != user_id:
        notif = model.create_notification(
            ma_nguoi_nhan=answer["MaNguoiDung"],
            ma_nguoi_thuc_hien=user_id,
            loai_thong_bao="DapAnDung",
            noi_dung=f"Câu trả lời của bạn đã được chốt là đáp án đúng cho: '{question['TieuDe'][:40]}...'",
            lien_ket=f"/questions/{question_id}",
        )
        _push_realtime_best_effort(notif)

    return {
        "question_id": question_id,
        "accepted_answer_id": answer_id,
        "da_giai_quyet": True,
    }
