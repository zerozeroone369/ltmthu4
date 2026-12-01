"""FastAPI Controller cho M4: Tài liệu Học tập & Truyền tệp (Huy).
Xử lý các endpoint REST API:
- GET  /api/m04/subjects
- POST /api/m04/subjects
- POST /api/m04/documents/upload (multipart/form-data <= 20MB)
- GET  /api/m04/documents/search
- GET  /api/m04/documents/{id}
- GET  /api/m04/documents/{id}/download (FileResponse & tăng SoLuotTai)
- POST /api/m04/documents/{id}/rate (Đánh giá 1-5 sao, chống trùng)
"""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from src.Shared.middlewares.auth_middleware import decode_and_validate_token, verify_token

from ..Models import m04_model as model
from ..Services import m04_service as service

router = APIRouter(prefix="/api/m04", tags=["M4 - Huy"])

CurrentUser = Annotated[dict, Depends(verify_token)]


class SubjectCreateRequest(BaseModel):
    ma_truong: int = Field(..., gt=0)
    ky_hieu: str = Field(..., min_length=2, max_length=30)
    ten_mon_hoc: str = Field(..., min_length=2, max_length=200)
    so_tin_chi: int = Field(default=3, ge=1, le=10)


class RateDocumentRequest(BaseModel):
    diem: int = Field(..., ge=1, le=5, description="Điểm đánh giá từ 1 đến 5 sao")
    nhan_xet: str = Field(default="", max_length=500, description="Nhận xét chất lượng tài liệu")


@router.get("/status")
def module_status():
    return {
        "ok": True,
        **model.get_module_health(),
        "endpoints": [
            "GET /api/m04/subjects",
            "POST /api/m04/subjects",
            "POST /api/m04/documents/upload",
            "GET /api/m04/documents/search",
            "GET /api/m04/documents",
            "GET /api/m04/documents/{document_id}",
            "GET /api/m04/documents/{document_id}/download",
            "POST /api/m04/documents/{document_id}/rate",
        ],
    }


# =========================================================================
# QUẢN LÝ MÔN HỌC
# =========================================================================

@router.get("/subjects")
def get_subjects(
    ma_truong: int | None = Query(default=None),
    search: str = Query(default=""),
):
    """Lấy danh sách môn học phục vụ chọn môn khi tải lên hoặc tra cứu tài liệu."""
    items = service.list_subjects(ma_truong=ma_truong, search=search)
    return {"ok": True, "items": items, "total": len(items)}


@router.post("/subjects", status_code=201)
def add_subject(payload: SubjectCreateRequest, current_user: CurrentUser):
    """Thêm môn học mới (dành cho Admin hoặc sinh viên đóng góp)."""
    item = service.create_subject(
        ma_truong=payload.ma_truong,
        ky_hieu=payload.ky_hieu,
        ten_mon_hoc=payload.ten_mon_hoc,
        so_tin_chi=payload.so_tin_chi,
    )
    return {"ok": True, "subject": item}


# =========================================================================
# QUẢN LÝ TÀI LIỆU
# =========================================================================

@router.post("/documents/upload", status_code=201)
def upload_document(
    current_user: CurrentUser,
    tieu_de: str = Form(..., min_length=2, max_length=255),
    ma_mon_hoc: int = Form(..., gt=0),
    ma_cong_dong: int = Form(..., gt=0),
    mo_ta: str = Form(default="", max_length=1000),
    file: UploadFile = File(...),
):
    """
    Tải lên tài liệu học tập (multipart/form-data).
    Kiểm tra định dạng (PDF/DOCX/...) và dung lượng <= 20 MB (TC-12, TC-13).
    """
    if not file.filename:
        raise HTTPException(status_code=400, detail="Vui lòng đính kèm tệp tin tài liệu.")

    doc = service.upload_document(
        user_id=current_user["user_id"],
        ma_mon_hoc=ma_mon_hoc,
        ma_cong_dong=ma_cong_dong,
        tieu_de=tieu_de,
        mo_ta=mo_ta,
        file_obj=file.file,
        filename=file.filename,
    )
    return {"ok": True, "document": doc}


@router.get("/documents/search")
@router.get("/documents")
def search_documents(
    keyword: str = Query(default=""),
    ma_mon_hoc: int | None = Query(default=None),
    ma_cong_dong: int | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
):
    """Tìm kiếm và lọc tài liệu theo từ khóa, môn học, phạm vi cộng đồng."""
    result = service.search_documents(
        keyword=keyword,
        ma_mon_hoc=ma_mon_hoc,
        ma_cong_dong=ma_cong_dong,
        limit=limit,
        offset=offset,
    )
    return {"ok": True, **result}


@router.get("/documents/{document_id}")
def get_document(document_id: int, authorization: str = Header(default="")):
    """Xem chi tiết thông tin tài liệu kèm danh sách đánh giá nhận xét."""
    uid = None
    if authorization and authorization[:7].lower() == "bearer ":
        tok = authorization[7:].strip()
        if tok:
            try:
                uid = int(decode_and_validate_token(tok)["user_id"])
            except Exception:
                uid = None
    data = service.get_document_detail(document_id, user_id=uid)
    return {"ok": True, **data}


@router.get("/documents/{document_id}/download")
def download_document(document_id: int):
    """
    Tải tệp tin tài liệu về máy khách (FileResponse).
    Tự động tăng số lượt tải (SoLuotTai) trong CSDL.
    """
    file_path, original_filename, download_count = service.prepare_download(document_id)
    return FileResponse(
        path=file_path,
        filename=original_filename,
        headers={"X-Download-Count": str(download_count)},
    )


@router.post("/documents/{document_id}/rate")
def rate_document(
    document_id: int,
    payload: RateDocumentRequest,
    current_user: CurrentUser,
):
    """
    Đánh giá tài liệu từ 1 đến 5 sao và để lại nhận xét.
    Ràng buộc UNIQUE: mỗi sinh viên chỉ được đánh giá 1 lần (TC-14).
    """
    result = service.rate_document(
        document_id=document_id,
        user_id=current_user["user_id"],
        score=payload.diem,
        comment=payload.nhan_xet,
    )
    return {"ok": True, **result}
