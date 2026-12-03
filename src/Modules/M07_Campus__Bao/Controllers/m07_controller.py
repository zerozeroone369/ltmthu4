"""TCP Command Controller cho M07: Campus (Tin tức, Học bổng, Sự kiện) và ủy quyền chuyên mục (Bảo)."""
from __future__ import annotations

from typing import Any

from src.Shared.errors import AppError
from src.Shared.middlewares.auth_middleware import require_admin, verify_token
from src.Shared.validation import opt_bool, opt_datetime, opt_int, opt_str, req_int, req_str

from ..Models import m07_model as model
from ..Services import m07_service as service

ACTIONS = [
    "STATUS",
    "META",
    "MY_PERMISSIONS",
    "CAMPUS_LIST",
    "ADMIN_CAMPUS_LIST",
    "ADMIN_CAMPUS_CREATE",
    "ADMIN_CAMPUS_UPDATE",
    "ADMIN_CAMPUS_DELETE",
    "ADMIN_PERMISSIONS_LIST",
    "ADMIN_PERMISSIONS_ASSIGN",
]


def handle_command(action: str, payload: dict[str, Any], token: str = "") -> tuple[int, dict[str, Any]]:
    act = action.upper()

    if act == "STATUS":
        return 200, {"ok": True, **model.get_module_health(), "actions": ACTIONS}

    if act == "META":
        return 200, service.get_campus_meta()

    if act == "MY_PERMISSIONS":
        current_user = verify_token(token)
        return 200, service.get_my_campus_permissions(current_user)

    if act == "CAMPUS_LIST":
        return 200, service.list_student_campus_news(
            danh_muc=opt_str(payload, "danh_muc"),
            ma_cong_dong=opt_int(payload, "ma_cong_dong", min_val=1),
            search=opt_str(payload, "search", default="") or "",
            include_expired=bool(opt_bool(payload, "include_expired", default=False)),
            exact_scope=bool(opt_bool(payload, "exact_scope", default=False)),
            limit=opt_int(payload, "limit", default=20, min_val=1, max_val=100) or 20,
            offset=opt_int(payload, "offset", default=0, min_val=0) or 0,
        )

    if act == "ADMIN_CAMPUS_LIST":
        current_user = verify_token(token)
        return 200, service.list_admin_campus_news(
            actor=current_user,
            danh_muc=opt_str(payload, "danh_muc"),
            ma_cong_dong=opt_int(payload, "ma_cong_dong", min_val=1),
            trang_thai=opt_str(payload, "trang_thai"),
            search=opt_str(payload, "search", default="") or "",
            limit=opt_int(payload, "limit", default=30, min_val=1, max_val=100) or 30,
            offset=opt_int(payload, "offset", default=0, min_val=0) or 0,
        )

    if act == "ADMIN_CAMPUS_CREATE":
        current_user = verify_token(token)
        res = service.create_campus_news(
            actor=current_user,
            ma_cong_dong=req_int(payload, "ma_cong_dong", min_val=1),
            danh_muc=req_str(payload, "danh_muc", min_len=1, max_len=30),
            tieu_de=req_str(payload, "tieu_de", min_len=1, max_len=255),
            noi_dung=req_str(payload, "noi_dung", min_len=1),
            ngay_het_han=opt_datetime(payload, "ngay_het_han"),
            trang_thai=opt_str(payload, "trang_thai", default="CongBo", max_len=20) or "CongBo",
        )
        return 201, res

    if act == "ADMIN_CAMPUS_UPDATE":
        current_user = verify_token(token)
        news_id = req_int(payload, "news_id", min_val=1)
        return 200, service.update_campus_news(
            actor=current_user,
            news_id=news_id,
            ma_cong_dong=opt_int(payload, "ma_cong_dong", min_val=1),
            danh_muc=opt_str(payload, "danh_muc", max_len=30),
            tieu_de=opt_str(payload, "tieu_de", max_len=255),
            noi_dung=opt_str(payload, "noi_dung"),
            ngay_het_han=opt_datetime(payload, "ngay_het_han"),
            trang_thai=opt_str(payload, "trang_thai", max_len=20),
        )

    if act == "ADMIN_CAMPUS_DELETE":
        current_user = verify_token(token)
        news_id = req_int(payload, "news_id", min_val=1)
        hard_delete = bool(opt_bool(payload, "hard_delete", default=False))
        return 200, service.delete_campus_news(actor=current_user, news_id=news_id, hard_delete=hard_delete)

    if act == "ADMIN_PERMISSIONS_LIST":
        require_admin(verify_token(token))
        return 200, service.list_category_permissions()

    if act == "ADMIN_PERMISSIONS_ASSIGN":
        require_admin(verify_token(token))
        user_id = req_int(payload, "user_id", min_val=1)
        cats = payload.get("categories")
        if not isinstance(cats, list):
            raise AppError(422, "Trường 'categories' phải là danh sách chuyên mục.")
        return 200, service.assign_user_categories(user_id=user_id, categories=[str(c) for c in cats])

    raise AppError(404, f"Không tìm thấy lệnh M07.{act}.")
