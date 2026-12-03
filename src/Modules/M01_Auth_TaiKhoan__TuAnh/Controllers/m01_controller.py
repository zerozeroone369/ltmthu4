"""TCP Command Controller cho M01: Tài khoản, Hồ sơ & Quên mật khẩu (OTP) (Nguyễn Ngô Tú Anh)."""
from __future__ import annotations

from typing import Any

from src.Shared.errors import AppError
from src.Shared.middlewares.auth_middleware import verify_token
from src.Shared.validation import opt_int, opt_str, req_int, req_str

from ..Models import m01_model as model
from ..Services import m01_service as service

ACTIONS = [
    "STATUS",
    "COMMUNITIES_CHILDREN",
    "COMMUNITIES_CHAIN",
    "AUTH_REGISTER",
    "AUTH_LOGIN",
    "AUTH_LOGOUT",
    "USER_ME",
    "USER_PASSWORD",
    "AUTH_FORGOT_OTP",
    "AUTH_RESET_PW",
    "USER_PROFILE_UPDATE",
    "USER_PRIVACY_UPDATE",
]


def handle_command(action: str, payload: dict[str, Any], token: str = "") -> tuple[int, dict[str, Any]]:
    act = action.upper()

    if act == "STATUS":
        return 200, {"ok": True, **model.get_module_health(), "actions": ACTIONS}

    if act == "COMMUNITIES_CHILDREN":
        parent_id = opt_int(payload, "parent_id")
        return 200, {"ok": True, "items": service.list_community_children(parent_id)}

    if act == "COMMUNITIES_CHAIN":
        lop_id = req_int(payload, "lop_id", min_val=1)
        return 200, {"ok": True, "chain": service.fetch_community_chain(lop_id)}

    if act == "AUTH_REGISTER":
        res = service.register_student(
            email=req_str(payload, "email", min_len=1, max_len=254),
            password=req_str(payload, "password", min_len=6, max_len=72),
            ho_ten=req_str(payload, "ho_ten", min_len=1, max_len=100),
            ma_lop=opt_int(payload, "ma_lop"),
            ma_sinh_vien=opt_str(payload, "ma_sinh_vien", max_len=30),
            so_dien_thoai=opt_str(payload, "so_dien_thoai", max_len=20),
            gioi_thieu=opt_str(payload, "gioi_thieu", max_len=500),
        )
        return 201, res

    if act == "AUTH_LOGIN":
        res = service.login_user(
            email=req_str(payload, "email", min_len=1, max_len=254),
            password=req_str(payload, "password", min_len=1, max_len=72),
        )
        return 200, res

    if act == "AUTH_LOGOUT":
        current_user = verify_token(token)
        return 200, service.logout_user(current_user)

    if act == "USER_ME":
        current_user = verify_token(token)
        return 200, service.get_my_profile(current_user["user_id"])

    if act == "USER_PASSWORD":
        current_user = verify_token(token)
        res = service.change_password(
            user_id=current_user["user_id"],
            old_password=req_str(payload, "old_password", min_len=1, max_len=72),
            new_password=req_str(payload, "new_password", min_len=6, max_len=72),
        )
        return 200, res

    if act == "AUTH_FORGOT_OTP":
        return 200, service.request_forgot_otp(email=req_str(payload, "email", min_len=1, max_len=254))

    if act == "AUTH_RESET_PW":
        res = service.reset_password_with_otp(
            email=req_str(payload, "email", min_len=1, max_len=254),
            otp=req_str(payload, "otp", min_len=4, max_len=10),
            new_password=req_str(payload, "new_password", min_len=6, max_len=72),
        )
        return 200, res

    if act == "USER_PROFILE_UPDATE":
        current_user = verify_token(token)
        privacy = payload.get("cai_dat_rieng_tu")
        if privacy is not None and not isinstance(privacy, dict):
            raise AppError(422, "Trường 'cai_dat_rieng_tu' phải là đối tượng dict.")
        res = service.update_profile_and_privacy(
            user_id=current_user["user_id"],
            ho_ten=opt_str(payload, "ho_ten", max_len=100),
            so_dien_thoai=opt_str(payload, "so_dien_thoai", max_len=20),
            anh_dai_dien=opt_str(payload, "anh_dai_dien", max_len=255),
            gioi_thieu=opt_str(payload, "gioi_thieu", max_len=500),
            ma_sinh_vien=opt_str(payload, "ma_sinh_vien", max_len=30),
            ma_lop=opt_int(payload, "ma_lop"),
            cai_dat_rieng_tu=privacy,
        )
        return 200, res

    if act == "USER_PRIVACY_UPDATE":
        current_user = verify_token(token)
        privacy = payload.get("cai_dat_rieng_tu")
        if not isinstance(privacy, dict):
            raise AppError(422, "Thiếu đối tượng 'cai_dat_rieng_tu'.")
        res = service.update_profile_and_privacy(
            user_id=current_user["user_id"],
            cai_dat_rieng_tu=privacy,
        )
        return 200, res

    raise AppError(404, f"Không tìm thấy lệnh M01.{act}.")
