"""FastAPI Controller cho M5: Hỏi đáp Học thuật (Q&A & Upvote) (Huy).
Xử lý các endpoint REST API:
- GET  /api/m05/questions
- POST /api/m05/questions
- GET  /api/m05/questions/{id}
- POST /api/m05/questions/{id}/answers
- POST /api/m05/answers/{id}/upvote
- PUT  /api/m05/answers/{id}/correct
"""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from pydantic import BaseModel, Field

from src.Shared.middlewares.auth_middleware import decode_and_validate_token, verify_token

from ..Models import m05_model as model
from ..Services import m05_service as service

router = APIRouter(prefix="/api/m05", tags=["M5 - Huy"])

CurrentUser = Annotated[dict, Depends(verify_token)]


class QuestionCreateRequest(BaseModel):
    tieu_de: str = Field(..., min_length=3, max_length=255, description="Tiêu đề câu hỏi")
    noi_dung: str = Field(..., min_length=5, description="Chi tiết nội dung câu hỏi")
    ma_mon_hoc: int = Field(..., gt=0, description="Mã môn học liên quan")
    ma_cong_dong: int = Field(default=1, gt=0, description="Mã cộng đồng (Khoa/Lớp/Trường)")
    the_tu_khoa: str = Field(default="", max_length=200, description="Hashtags từ khóa, ví dụ: #Socket #TCP #LTM")


class AnswerCreateRequest(BaseModel):
    noi_dung: str = Field(..., min_length=1, description="Nội dung giải đáp thắc mắc")


@router.get("/status")
def module_status():
    return {
        "ok": True,
        **model.get_module_health(),
        "endpoints": [
            "GET /api/m05/questions",
            "POST /api/m05/questions",
            "GET /api/m05/questions/{question_id}",
            "POST /api/m05/questions/{question_id}/answers",
            "POST /api/m05/answers/{answer_id}/upvote",
            "PUT /api/m05/answers/{answer_id}/correct",
        ],
    }


# =========================================================================
# QUẢN LÝ CÂU HỎI
# =========================================================================

@router.get("/questions")
def search_questions(
    keyword: str = Query(default=""),
    the_tu_khoa: str = Query(default=""),
    ma_mon_hoc: int | None = Query(default=None),
    ma_cong_dong: int | None = Query(default=None),
    da_giai_quyet: bool | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
):
    """Tìm kiếm câu hỏi học thuật theo môn, từ khóa, thẻ và trạng thái."""
    result = service.search_questions(
        keyword=keyword,
        the_tu_khoa=the_tu_khoa,
        ma_mon_hoc=ma_mon_hoc,
        ma_cong_dong=ma_cong_dong,
        da_giai_quyet=da_giai_quyet,
        limit=limit,
        offset=offset,
    )
    return {"ok": True, **result}


@router.post("/questions", status_code=201)
def create_question(payload: QuestionCreateRequest, current_user: CurrentUser):
    """Đặt câu hỏi học thuật mới (TC-15). Gắn liền với một môn học cụ thể."""
    question = service.create_question(
        user_id=current_user["user_id"],
        ma_mon_hoc=payload.ma_mon_hoc,
        ma_cong_dong=payload.ma_cong_dong,
        tieu_de=payload.tieu_de,
        noi_dung=payload.noi_dung,
        the_tu_khoa=payload.the_tu_khoa,
    )
    return {"ok": True, "question": question}


@router.get("/questions/{question_id}")
def get_question_detail(
    question_id: int,
    user_id: int | None = Query(default=None),
    authorization: str = Header(default=""),
):
    """Xem chi tiết câu hỏi kèm danh sách câu trả lời (sắp xếp ưu tiên đáp án đúng & upvote)."""
    resolved_uid = user_id
    if authorization and authorization[:7].lower() == "bearer ":
        tok = authorization[7:].strip()
        if tok:
            try:
                resolved_uid = int(decode_and_validate_token(tok)["user_id"])
            except Exception:
                pass
    data = service.get_question_detail(question_id, current_user_id=resolved_uid)
    return {"ok": True, **data}


# =========================================================================
# QUẢN LÝ CÂU TRẢ LỜI & UPVOTE & CHỐT ĐÁP ÁN
# =========================================================================

@router.post("/questions/{question_id}/answers", status_code=201)
async def post_answer(
    question_id: int,
    payload: AnswerCreateRequest,
    current_user: CurrentUser,
):
    """
    Gửi câu trả lời cho câu hỏi (TC-15).
    Hệ thống tự động phát thông báo tới tác giả câu hỏi.
    """
    user_name = current_user.get("full_name") or current_user.get("email", "Sinh viên")
    answer = service.post_answer(
        question_id=question_id,
        user_id=current_user["user_id"],
        user_name=user_name,
        noi_dung=payload.noi_dung,
    )
    return {"ok": True, "answer": answer}


@router.post("/answers/{answer_id}/upvote")
def upvote_answer(answer_id: int, current_user: CurrentUser):
    """
    Upvote câu trả lời hữu ích (TC-16).
    Ràng buộc UNIQUE(answer_id, user_id): chặn một người vote 2 lần.
    """
    result = service.upvote_answer(
        answer_id=answer_id,
        user_id=current_user["user_id"],
    )
    return {"ok": True, **result}


@router.put("/answers/{answer_id}/correct")
async def mark_correct_answer(answer_id: int, current_user: CurrentUser):
    """
    Chốt đáp án đúng cho câu hỏi (TC-17).
    Chỉ tác giả câu hỏi hoặc Quản trị viên mới có quyền thực hiện.
    """
    role = current_user.get("role", "SinhVien")
    user_name = current_user.get("full_name") or current_user.get("email", "Tác giả")
    result = service.mark_correct_answer(
        answer_id=answer_id,
        user_id=current_user["user_id"],
        user_role=role,
        user_name=user_name,
    )
    return {"ok": True, **result}
