"""TCP Command Controller cho M10: Quản trị Hệ thống & Kiểm duyệt (Admin) (Nguyễn Ngô Tú Anh)."""
from __future__ import annotations

from typing import Any

from src.Shared.errors import AppError
from src.Shared.middlewares.auth_middleware import require_admin, verify_token
from src.Shared.validation import opt_bool, opt_int, opt_str, req_int, req_str

from ..Models import m10_model as model
from ..Services import m10_service as service

ACTIONS = [
    "STATUS",
    "REPORT_CREATE",
    "ADMIN_USERS_LIST",
    "ADMIN_USER_LOCK",
    "ADMIN_USER_ROLE",
    "ADMIN_REPORTS_LIST",
    "ADMIN_REPORT_MODERATE",
]


def handle_command(action: str, payload: dict[str, Any], token: str = "") -> tuple[int, dict[str, Any]]:
    act = action.upper()

    if act == "STATUS":
        return 200, {"ok": True, **model.get_module_health(), "actions": ACTIONS}

    if act == "REPORT_CREATE":
        current_user = verify_token(token)
        res = service.submit_report(
            reporter_id=current_user["user_id"],
            loai_noi_dung=req_str(payload, "loai_noi_dung", min_len=1, max_len=30),
            id_noi_dung=req_int(payload, "id_noi_dung", min_val=1),
            ly_do=req_str(payload, "ly_do", min_len=1, max_len=100),
            chi_tiet=opt_str(payload, "chi_tiet", max_len=1000),
        )
        return 201, res

    admin = require_admin(verify_token(token))

    if act == "ADMIN_USERS_LIST":
        return 200, service.list_admin_users(
            search=opt_str(payload, "search", default="") or "",
            vai_tro=opt_str(payload, "vai_tro"),
            trang_thai=opt_str(payload, "trang_thai"),
            limit=opt_int(payload, "limit", default=50, min_val=1, max_val=200) or 50,
            offset=opt_int(payload, "offset", default=0, min_val=0) or 0,
        )

    if act == "ADMIN_USER_LOCK":
        user_id = req_int(payload, "user_id", min_val=1)
        target_status = opt_str(payload, "trang_thai")
        locked = opt_bool(payload, "locked")
        if target_status is None and locked is not None:
            target_status = "BiKhoa" if locked else "HoatDong"
        if not target_status:
            raise AppError(400, "Cần truyền 'trang_thai' hoặc 'locked'.")
        return 200, service.set_user_lock_status(
            admin_id=admin["user_id"],
            target_user_id=user_id,
            trang_thai=target_status,
        )

    if act == "ADMIN_USER_ROLE":
        user_id = req_int(payload, "user_id", min_val=1)
        return 200, service.change_user_role(
            admin_id=admin["user_id"],
            target_user_id=user_id,
            vai_tro=req_str(payload, "vai_tro", min_len=1, max_len=30),
        )

    if act == "ADMIN_REPORTS_LIST":
        return 200, service.list_admin_reports(
            trang_thai=opt_str(payload, "trang_thai"),
            loai_noi_dung=opt_str(payload, "loai_noi_dung"),
            limit=opt_int(payload, "limit", default=50, min_val=1, max_val=200) or 50,
            offset=opt_int(payload, "offset", default=0, min_val=0) or 0,
        )

    if act == "ADMIN_REPORT_MODERATE":
        report_id = req_int(payload, "report_id", min_val=1)
        return 200, service.moderate_report(
            admin_id=admin["user_id"],
            report_id=report_id,
            quyet_dinh=req_str(payload, "quyet_dinh", min_len=1, max_len=30),
            ghi_chu_xu_ly=opt_str(payload, "ghi_chu_xu_ly", max_len=500),
        )

    raise AppError(404, f"Không tìm thấy lệnh M10.{act}.")
