"""TCP Command Controller cho M08: Bảng tin, Quyền riêng tư & Chặn người dùng (Thái)."""
from __future__ import annotations

from json import JSONDecodeError
from typing import Any

import psycopg

from src.Modules.M08_BangTin_RiengTu__Thai.Models import m08_model as model
from src.Shared.errors import AppError
from src.Shared.middlewares.auth_middleware import verify_token
from src.Shared.validation import opt_int, opt_str, req_int

ACTIONS = [
    "STATUS",
    "FEED",
    "PRIVACY_GET",
    "PRIVACY_UPDATE",
    "USER_PROFILE",
    "BLOCK_LIST",
    "BLOCK_ADD",
    "BLOCK_REMOVE",
]

_PRIVACY_ALLOWED_KEYS = {"hienSdt", "hienEmail", "hienBaiViet"}


def _database_call(function, *args):
    try:
        return function(*args)
    except PermissionError:
        raise
    except (psycopg.Error, OSError, RuntimeError) as exc:
        raise AppError(503, "Không thể truy cập PostgreSQL.") from exc


def _user_id(user: dict) -> int:
    value = user.get("user_id")
    if value is None:
        raise AppError(401, "Token không có mã người dùng hợp lệ.")
    return int(value)


def handle_command(action: str, payload: dict[str, Any], token: str = "") -> tuple[int, dict[str, Any]]:
    act = action.upper()

    if act == "STATUS":
        return 200, {"ok": True, **model.get_module_health(), "actions": ACTIONS}

    user = verify_token(token)
    uid = _user_id(user)

    if act == "FEED":
        category = opt_str(payload, "category", max_len=30)
        if category is not None:
            category = category.strip() or None
        limit = opt_int(payload, "limit", default=30, min_val=1, max_val=100) or 30
        offset = opt_int(payload, "offset", default=0, min_val=0) or 0
        items = _database_call(model.get_feed, uid, category, limit, offset)
        return 200, {"items": items, "limit": limit, "offset": offset}

    if act == "PRIVACY_GET":
        try:
            settings = _database_call(model.get_privacy_settings, uid)
        except (JSONDecodeError, ValueError) as exc:
            raise AppError(500, "Cài đặt quyền riêng tư trong CSDL không hợp lệ.") from exc
        if not settings:
            raise AppError(404, "Không tìm thấy tài khoản.")
        return 200, {"settings": settings}

    if act == "PRIVACY_UPDATE":
        extra = set(payload.keys()) - _PRIVACY_ALLOWED_KEYS
        if extra:
            raise AppError(422, f"Trường quyền riêng tư không hợp lệ: {sorted(extra)}")
        updates = {k: v for k, v in payload.items() if k in _PRIVACY_ALLOWED_KEYS and v is not None}
        if not updates:
            raise AppError(422, "Cần cung cấp ít nhất một cài đặt.")
        invalid = {k: v for k, v in updates.items() if v not in model.PRIVACY_AUDIENCES}
        if invalid:
            raise AppError(422, "Giá trị quyền riêng tư phải là ChiMinhToi, BanBe hoặc CongDong.")
        try:
            settings = _database_call(model.update_privacy_settings, uid, updates)
        except (JSONDecodeError, ValueError) as exc:
            raise AppError(500, "Cài đặt quyền riêng tư trong CSDL không hợp lệ.") from exc
        if settings is None:
            raise AppError(404, "Không tìm thấy tài khoản.")
        return 200, {"settings": settings}

    if act == "USER_PROFILE":
        target_id = req_int(payload, "target_id", min_val=1)
        try:
            profile = _database_call(model.get_public_profile, uid, target_id)
        except PermissionError as exc:
            raise AppError(403, str(exc)) from exc
        except ValueError as exc:
            raise AppError(500, "Cài đặt quyền riêng tư trong CSDL không hợp lệ.") from exc
        if profile is None:
            raise AppError(404, "Không tìm thấy người dùng.")
        return 200, profile

    if act == "BLOCK_LIST":
        items = _database_call(model.list_blocked_users, uid)
        return 200, {"items": items}

    if act == "BLOCK_ADD":
        target_id = req_int(payload, "target_id", min_val=1)
        try:
            blocked = _database_call(model.block_user, uid, target_id)
        except ValueError as exc:
            raise AppError(422, str(exc)) from exc
        if not blocked:
            raise AppError(404, "Không tìm thấy tài khoản cần chặn.")
        return 200, {"ok": True, "target_id": target_id, "status": "DaChan"}

    if act == "BLOCK_REMOVE":
        target_id = req_int(payload, "target_id", min_val=1)
        removed = _database_call(model.unblock_user, uid, target_id)
        if not removed:
            raise AppError(404, "Không tìm thấy quan hệ chặn.")
        return 200, {"ok": True, "target_id": target_id, "status": "DaGoChan"}

    raise AppError(404, f"Không tìm thấy lệnh M08.{act}.")
