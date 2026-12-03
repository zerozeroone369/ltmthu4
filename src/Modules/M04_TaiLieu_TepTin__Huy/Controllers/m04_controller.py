"""TCP Command & File Controller cho M04: Tài liệu Học tập & Truyền tệp nhị phân (Huy)."""
from __future__ import annotations

import io
from typing import Any

from src.Shared.errors import AppError
from src.Shared.middlewares.auth_middleware import optional_user, verify_token
from src.Shared.validation import FileDownloadResult, opt_int, opt_str, req_int, req_str

from ..Models import m04_model as model
from ..Services import m04_service as service

ACTIONS = [
    "STATUS",
    "SUBJECT_LIST",
    "SUBJECT_CREATE",
    "DOC_UPLOAD",
    "DOC_SEARCH",
    "DOC_DETAIL",
    "DOC_DOWNLOAD",
    "DOC_DELETE",
    "DOC_RATE",
]


def handle_command(
    action: str,
    payload: dict[str, Any],
    token: str = "",
    *,
    file_bytes: bytes | None = None,
    filename: str = "",
) -> tuple[int, dict[str, Any]] | FileDownloadResult:
    act = action.upper()

    if act == "STATUS":
        return 200, {"ok": True, **model.get_module_health(), "actions": ACTIONS}

    if act == "SUBJECT_LIST":
        items = service.list_subjects(
            ma_truong=opt_int(payload, "ma_truong"),
            search=opt_str(payload, "search", default="") or "",
        )
        return 200, {"ok": True, "items": items, "total": len(items)}

    if act == "SUBJECT_CREATE":
        verify_token(token)
        item = service.create_subject(
            ma_truong=req_int(payload, "ma_truong", min_val=1),
            ky_hieu=req_str(payload, "ky_hieu", min_len=2, max_len=30),
            ten_mon_hoc=req_str(payload, "ten_mon_hoc", min_len=2, max_len=200),
            so_tin_chi=opt_int(payload, "so_tin_chi", default=3, min_val=1, max_val=10) or 3,
        )
        return 201, {"ok": True, "subject": item}

    if act == "DOC_UPLOAD":
        current_user = verify_token(token)
        fname = (filename or opt_str(payload, "filename", default="") or "").strip()
        if not fname or file_bytes is None:
            raise AppError(400, "Vui lòng đính kèm tệp tin tài liệu trong gói tin FILE TCP.")
        doc = service.upload_document(
            user_id=current_user["user_id"],
            ma_mon_hoc=req_int(payload, "ma_mon_hoc", min_val=1),
            ma_cong_dong=req_int(payload, "ma_cong_dong", min_val=1),
            tieu_de=req_str(payload, "tieu_de", min_len=2, max_len=255),
            mo_ta=opt_str(payload, "mo_ta", default="", max_len=1000) or "",
            file_obj=io.BytesIO(file_bytes),
            filename=fname,
        )
        return 201, {"ok": True, "document": doc}

    if act == "DOC_SEARCH":
        result = service.search_documents(
            keyword=opt_str(payload, "keyword", default="") or "",
            ma_mon_hoc=opt_int(payload, "ma_mon_hoc"),
            ma_cong_dong=opt_int(payload, "ma_cong_dong"),
            limit=opt_int(payload, "limit", default=20, min_val=1, max_val=100) or 20,
            offset=opt_int(payload, "offset", default=0, min_val=0) or 0,
        )
        return 200, {"ok": True, **result}

    if act == "DOC_DETAIL":
        doc_id = req_int(payload, "document_id", min_val=1)
        uid = None
        if token.strip():
            try:
                user = optional_user(token)
                uid = int(user["user_id"]) if user else None
            except AppError:
                uid = None
        data = service.get_document_detail(doc_id, user_id=uid)
        return 200, {"ok": True, **data}

    if act == "DOC_DOWNLOAD":
        doc_id = req_int(payload, "document_id", min_val=1)
        file_path, original_filename, download_count = service.prepare_download(doc_id)
        return FileDownloadResult(
            file_path=file_path,
            filename=original_filename,
            download_count=download_count,
        )

    if act == "DOC_DELETE":
        current_user = verify_token(token)
        doc_id = req_int(payload, "document_id", min_val=1)
        return 200, service.delete_document(
            document_id=doc_id,
            user_id=current_user["user_id"],
            user_role=current_user.get("role", "SinhVien"),
        )

    if act == "DOC_RATE":
        current_user = verify_token(token)
        doc_id = req_int(payload, "document_id", min_val=1)
        result = service.rate_document(
            document_id=doc_id,
            user_id=current_user["user_id"],
            score=req_int(payload, "diem", min_val=1, max_val=5),
            comment=opt_str(payload, "nhan_xet", default="", max_len=500) or "",
        )
        return 200, {"ok": True, **result}

    raise AppError(404, f"Không tìm thấy lệnh M04.{act}.")
