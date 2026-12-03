"""TCP Command Controller cho M05: Hỏi đáp Học thuật (Q&A & Upvote) (Huy)."""
from __future__ import annotations

from typing import Any

from src.Shared.errors import AppError
from src.Shared.middlewares.auth_middleware import optional_user, verify_token
from src.Shared.validation import opt_bool, opt_int, opt_str, req_int, req_str

from ..Models import m05_model as model
from ..Services import m05_service as service

ACTIONS = [
    "STATUS",
    "QUESTION_LIST",
    "QUESTION_CREATE",
    "QUESTION_DETAIL",
    "ANSWER_CREATE",
    "ANSWER_UPVOTE",
    "ANSWER_MARK_CORRECT",
]


def handle_command(action: str, payload: dict[str, Any], token: str = "") -> tuple[int, dict[str, Any]]:
    act = action.upper()

    if act == "STATUS":
        return 200, {"ok": True, **model.get_module_health(), "actions": ACTIONS}

    if act == "QUESTION_LIST":
        result = service.search_questions(
            keyword=opt_str(payload, "keyword", default="") or "",
            the_tu_khoa=opt_str(payload, "the_tu_khoa", default="") or "",
            ma_mon_hoc=opt_int(payload, "ma_mon_hoc"),
            ma_cong_dong=opt_int(payload, "ma_cong_dong"),
            da_giai_quyet=opt_bool(payload, "da_giai_quyet"),
            limit=opt_int(payload, "limit", default=20, min_val=1, max_val=100) or 20,
            offset=opt_int(payload, "offset", default=0, min_val=0) or 0,
        )
        return 200, {"ok": True, **result}

    if act == "QUESTION_CREATE":
        current_user = verify_token(token)
        q = service.create_question(
            user_id=current_user["user_id"],
            ma_mon_hoc=req_int(payload, "ma_mon_hoc", min_val=1),
            ma_cong_dong=opt_int(payload, "ma_cong_dong", default=1, min_val=1) or 1,
            tieu_de=req_str(payload, "tieu_de", min_len=3, max_len=255),
            noi_dung=req_str(payload, "noi_dung", min_len=5),
            the_tu_khoa=opt_str(payload, "the_tu_khoa", default="", max_len=200) or "",
        )
        return 201, {"ok": True, "question": q}

    if act == "QUESTION_DETAIL":
        qid = req_int(payload, "question_id", min_val=1)
        resolved_uid = opt_int(payload, "user_id")
        if token.strip():
            try:
                user = optional_user(token)
                if user:
                    resolved_uid = int(user["user_id"])
            except AppError:
                pass
        data = service.get_question_detail(qid, current_user_id=resolved_uid)
        return 200, {"ok": True, **data}

    if act == "ANSWER_CREATE":
        current_user = verify_token(token)
        qid = req_int(payload, "question_id", min_val=1)
        user_name = current_user.get("full_name") or current_user.get("email", "Sinh viên")
        ans = service.post_answer(
            question_id=qid,
            user_id=current_user["user_id"],
            user_name=user_name,
            noi_dung=req_str(payload, "noi_dung", min_len=1),
        )
        return 201, {"ok": True, "answer": ans}

    if act == "ANSWER_UPVOTE":
        current_user = verify_token(token)
        ans_id = req_int(payload, "answer_id", min_val=1)
        result = service.upvote_answer(answer_id=ans_id, user_id=current_user["user_id"])
        return 200, {"ok": True, **result}

    if act == "ANSWER_MARK_CORRECT":
        current_user = verify_token(token)
        ans_id = req_int(payload, "answer_id", min_val=1)
        result = service.mark_correct_answer(
            answer_id=ans_id,
            user_id=current_user["user_id"],
            user_role=current_user.get("role", "SinhVien"),
            user_name=current_user.get("full_name") or current_user.get("email", "Tác giả"),
        )
        return 200, {"ok": True, **result}

    raise AppError(404, f"Không tìm thấy lệnh M05.{act}.")
