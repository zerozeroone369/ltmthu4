"""Bộ điều phối gói tin lệnh TCP thuần cho 10 mô đun MVC (M01–M10) — Standalone TCP Server.

Không sử dụng bất kỳ framework Web/HTTP/API nào. Mỗi gói tin từ luồng `RequestProcessing(Thread)`
chỉ gồm `(module, action, payload, token[, file_bytes, filename])` và được chuyển thẳng tới
Controller Python thuần tương ứng để truy vấn PostgreSQL.
"""
from __future__ import annotations

import logging
import os
from typing import Any

from src.Modules.M01_Auth_TaiKhoan__TuAnh.Controllers import m01_controller
from src.Modules.M02_CongDong_5Cap__Duy.Controllers import m02_controller
from src.Modules.M03_BaiViet_KetBan__Duy.Controllers import m03_controller
from src.Modules.M04_TaiLieu_TepTin__Huy.Controllers import m04_controller
from src.Modules.M05_HoiDap_QA__Huy.Controllers import m05_controller
from src.Modules.M06_NhomHoc__Bao.Controllers import m06_controller
from src.Modules.M07_Campus__Bao.Controllers import m07_controller
from src.Modules.M08_BangTin_RiengTu__Thai.Controllers import m08_controller
from src.Modules.M09_Chat_ThongBao_Realtime__Thai.Controllers import m09_controller
from src.Modules.M10_QuanTri_KiemDuyet__TuAnh.Controllers import m10_controller
from src.Shared.config.db import check_db_health, get_database_url
from src.Shared.errors import AppError
from src.Shared.middlewares.realtime_helper import manager
from src.Shared.validation import FileDownloadResult

logger = logging.getLogger(__name__)

DEFAULT_ADMIN_EMAIL = "admin@studentlife.edu.vn"
DEFAULT_ADMIN_PASSWORD = "Admin@123"
DEFAULT_ADMIN_NAME = "Quản trị viên StudentLife"

MODULES_SUMMARY = [
    {"id": "M01", "name": "Tài khoản, Hồ sơ & Quên mật khẩu (OTP)", "owner": "Nguyễn Ngô Tú Anh", "tables": ["NguoiDung"]},
    {"id": "M02", "name": "Cây Cộng đồng 5 Cấp (Trường → Lớp)", "owner": "Duy", "tables": ["CongDong"]},
    {"id": "M03", "name": "Bài viết, Tương tác & Kết bạn", "owner": "Duy", "tables": ["BaiViet", "BinhLuan", "TuongTac", "KetBan"]},
    {"id": "M04", "name": "Tài liệu Học tập & Truyền tệp TCP", "owner": "Huy", "tables": ["MonHoc", "TaiLieu", "DanhGiaTaiLieu"]},
    {"id": "M05", "name": "Hỏi đáp Học thuật (Q&A & Upvote)", "owner": "Huy", "tables": ["CauHoi", "CauTraLoi", "BinhChonCauTraLoi"]},
    {"id": "M06", "name": "Nhóm học Tập (Study Groups)", "owner": "Bảo", "tables": ["NhomHoc", "ThanhVienNhom"]},
    {"id": "M07", "name": "Campus (Tin tức, Học bổng, Sự kiện)", "owner": "Bảo", "tables": ["TinTruong"]},
    {"id": "M08", "name": "Khung Tkinter Chung, Bảng tin & Riêng tư", "owner": "Thái", "tables": ["NguoiDung", "KetBan"]},
    {"id": "M09", "name": "Nhắn tin Realtime & Thông báo TCP", "owner": "Thái", "tables": ["TinNhan", "ThongBao"]},
    {"id": "M10", "name": "Quản trị Hệ thống & Kiểm duyệt (Admin)", "owner": "Nguyễn Ngô Tú Anh", "tables": ["BaoCaoViPham", "NguoiDung"]},
]

_CONTROLLERS = {
    "M01": m01_controller,
    "M02": m02_controller,
    "M03": m03_controller,
    "M04": m04_controller,
    "M05": m05_controller,
    "M06": m06_controller,
    "M07": m07_controller,
    "M08": m08_controller,
    "M09": m09_controller,
    "M10": m10_controller,
}


def bootstrap_admin_if_configured() -> None:
    """Đảm bảo có sẵn tài khoản Quản trị viên mặc định trong PostgreSQL khi khởi động Server."""
    if os.getenv("BOOTSTRAP_ADMIN_DISABLED", "").strip().lower() in {"1", "true", "yes"}:
        return
    email = os.getenv("BOOTSTRAP_ADMIN_EMAIL", DEFAULT_ADMIN_EMAIL).strip().lower()
    password = os.getenv("BOOTSTRAP_ADMIN_PASSWORD", DEFAULT_ADMIN_PASSWORD).strip()
    full_name = os.getenv("BOOTSTRAP_ADMIN_NAME", DEFAULT_ADMIN_NAME).strip() or DEFAULT_ADMIN_NAME
    if not email or not password or not get_database_url():
        return
    try:
        from src.Modules.M01_Auth_TaiKhoan__TuAnh.Models import m01_model
        from src.Modules.M01_Auth_TaiKhoan__TuAnh.Services.m01_service import hash_password

        if m01_model.get_user_by_email(email):
            return
        m01_model.create_user(
            {
                "MaLop": None,
                "VaiTro": "QuanTriVien",
                "MaSinhVien": None,
                "Email": email,
                "MatKhauHash": hash_password(password),
                "HoTen": full_name,
                "SoDienThoai": None,
                "GioiThieu": "Tài khoản quản trị mặc định phục vụ kiểm thử và quản trị hệ thống StudentLife.",
            }
        )
        logger.info("Đã khởi tạo tài khoản QuanTriVien mặc định: %s", email)
    except Exception as exc:
        logger.warning("Bỏ qua khởi tạo Admin mặc định: %s", exc)


def dispatch(
    module: str,
    action: str,
    payload: dict[str, Any] | None = None,
    *,
    token: str = "",
    file_bytes: bytes | None = None,
    filename: str = "",
    server_status: dict[str, Any] | None = None,
) -> tuple[int, dict[str, Any]] | FileDownloadResult:
    """Định tuyến gói tin lệnh `(module, action)` vào đúng Controller MVC Python thuần."""
    mod = (module or "").strip().upper()
    act = (action or "").strip().upper()
    body = payload if isinstance(payload, dict) else {}

    if mod == "SYS":
        if act == "HEALTH":
            db_info = check_db_health()
            return 200, {
                "ok": True,
                "status": "ok",
                "transport": "Standalone TCP Socket (AF_INET, SOCK_STREAM)",
                "language": "Python 3 (TCP Socket Server / Tkinter Desktop Client)",
                "database": "PostgreSQL (18 bảng cốt lõi)",
                "online_clients": len(manager.active_clients),
                "db_status": db_info,
                "tcp_server": server_status or {},
            }
        if act == "MODULES":
            return 200, {"ok": True, "modules": MODULES_SUMMARY}
        raise AppError(404, f"Không tìm thấy lệnh hệ thống SYS.{act}.")

    ctrl = _CONTROLLERS.get(mod)
    if ctrl is None:
        raise AppError(404, f"Không tồn tại mô đun '{mod}' (chỉ hỗ trợ SYS, M01..M10).")

    if mod == "M04":
        return m04_controller.handle_command(
            act,
            body,
            token=token,
            file_bytes=file_bytes,
            filename=filename,
        )
    return ctrl.handle_command(act, body, token=token)
