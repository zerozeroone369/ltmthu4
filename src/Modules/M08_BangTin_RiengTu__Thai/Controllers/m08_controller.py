"""FastAPI routes for the M08 feed, privacy, and blocking workflows."""
from __future__ import annotations

from json import JSONDecodeError

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Path, Query
from pydantic import BaseModel, ConfigDict, Field

from src.Modules.M08_BangTin_RiengTu__Thai.Models import m08_model as model
from src.Shared.middlewares.auth_middleware import verify_token

router = APIRouter(prefix="/api/m08", tags=["M8 - Thái"])


class PrivacyUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    hienSdt: str | None = None
    hienEmail: str | None = None
    hienBaiViet: str | None = None


def _database_call(function, *args):
    try:
        return function(*args)
    except PermissionError:
        raise
    except (psycopg.Error, OSError, RuntimeError) as exc:
        raise HTTPException(status_code=503, detail="Không thể truy cập PostgreSQL.") from exc


def _user_id(user: dict) -> int:
    value = user.get("user_id")
    if value is None:
        raise HTTPException(status_code=401, detail="Token không có mã người dùng hợp lệ.")
    return int(value)


@router.get("/status")
def module_status():
    return {
        "ok": True,
        **model.get_module_health(),
        "endpoints": [
            "GET /api/m08/feed",
            "GET /api/m08/privacy",
            "PUT /api/m08/privacy",
            "GET /api/m08/users/{target_id}/profile",
            "GET /api/m08/blocks",
            "POST /api/m08/block/{target_id}",
            "DELETE /api/m08/block/{target_id}",
        ],
    }


@router.get("/feed")
def get_feed(
    category: str | None = Query(default=None, max_length=30),
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user: dict = Depends(verify_token),
):
    if category is not None:
        category = category.strip() or None
    items = _database_call(model.get_feed, _user_id(user), category, limit, offset)
    return {"items": items, "limit": limit, "offset": offset}


@router.get("/privacy")
def get_privacy(user: dict = Depends(verify_token)):
    try:
        settings = _database_call(model.get_privacy_settings, _user_id(user))
    except (JSONDecodeError, ValueError) as exc:
        raise HTTPException(
            status_code=500,
            detail='Cài đặt quyền riêng tư trong CSDL không hợp lệ.',
        ) from exc
    if not settings:
        raise HTTPException(status_code=404, detail="Không tìm thấy tài khoản.")
    return {"settings": settings}


@router.put("/privacy")
def update_privacy(payload: PrivacyUpdate, user: dict = Depends(verify_token)):
    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(status_code=422, detail="Cần cung cấp ít nhất một cài đặt.")
    invalid = {
        key: value
        for key, value in updates.items()
        if value not in model.PRIVACY_AUDIENCES
    }
    if invalid:
        raise HTTPException(
            status_code=422,
            detail="Giá trị quyền riêng tư phải là ChiMinhToi, BanBe hoặc CongDong.",
        )
    try:
        settings = _database_call(model.update_privacy_settings, _user_id(user), updates)
    except (JSONDecodeError, ValueError) as exc:
        raise HTTPException(
            status_code=500,
            detail='Cài đặt quyền riêng tư trong CSDL không hợp lệ.',
        ) from exc
    if settings is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy tài khoản.")
    return {"settings": settings}


@router.get("/users/{target_id}/profile")
def get_profile(target_id: int = Path(ge=1), user: dict = Depends(verify_token)):
    try:
        profile = _database_call(model.get_public_profile, _user_id(user), target_id)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=500, detail="Cài đặt quyền riêng tư trong CSDL không hợp lệ.") from exc
    if profile is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy người dùng.")
    return profile


@router.get("/blocks")
def get_blocks(user: dict = Depends(verify_token)):
    items = _database_call(model.list_blocked_users, _user_id(user))
    return {"items": items}


@router.post("/block/{target_id}")
def block_user(target_id: int, user: dict = Depends(verify_token)):
    try:
        blocked = _database_call(model.block_user, _user_id(user), target_id)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if not blocked:
        raise HTTPException(status_code=404, detail="Không tìm thấy tài khoản cần chặn.")
    return {"ok": True, "target_id": target_id, "status": "DaChan"}


@router.delete("/block/{target_id}")
def unblock_user(target_id: int, user: dict = Depends(verify_token)):
    removed = _database_call(model.unblock_user, _user_id(user), target_id)
    if not removed:
        raise HTTPException(status_code=404, detail="Không tìm thấy quan hệ chặn.")
    return {"ok": True, "target_id": target_id, "status": "DaGoChan"}
