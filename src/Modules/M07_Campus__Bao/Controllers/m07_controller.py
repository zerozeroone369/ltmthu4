"""FastAPI Controller cho M7: Campus (Tin tức, Học bổng, Sự kiện) và ủy quyền chuyên mục (Bảo)."""
from __future__ import annotations

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Query
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from src.Shared.middlewares.auth_middleware import require_admin, verify_token

from ..Models import m07_model as model
from ..Services import m07_service as service

router = APIRouter(prefix="/api/m07", tags=["M7 - Bảo"])

CurrentUser = Annotated[dict, Depends(verify_token)]
AdminUser = Annotated[dict, Depends(require_admin)]


class CampusCreateRequest(BaseModel):
    ma_cong_dong: int = Field(..., gt=0)
    danh_muc: str = Field(..., min_length=1, max_length=30)
    tieu_de: str = Field(..., min_length=1, max_length=255)
    noi_dung: str = Field(..., min_length=1)
    ngay_het_han: datetime | None = None
    trang_thai: str = Field(default="CongBo", max_length=20)


class CampusUpdateRequest(BaseModel):
    ma_cong_dong: int | None = Field(default=None, gt=0)
    danh_muc: str | None = Field(default=None, max_length=30)
    tieu_de: str | None = Field(default=None, max_length=255)
    noi_dung: str | None = None
    ngay_het_han: datetime | None = None
    trang_thai: str | None = Field(default=None, max_length=20)


class CategoryPermissionsRequest(BaseModel):
    categories: list[str] = Field(default_factory=list)


@router.get("/status")
def module_status():
    return {
        "ok": True,
        **model.get_module_health(),
        "endpoints": [
            "GET /api/m07/meta",
            "GET /api/m07/my-permissions",
            "GET /api/m07/campus",
            "GET /api/m07/admin/campus",
            "POST /api/m07/admin/campus",
            "PUT /api/m07/admin/campus/{id}",
            "DELETE /api/m07/admin/campus/{id}",
            "GET /api/m07/admin/permissions",
            "PUT /api/m07/admin/permissions/{user_id}",
        ],
    }


@router.get("/meta")
def campus_meta():
    return service.get_campus_meta()


@router.get("/my-permissions")
def my_campus_permissions(current_user: CurrentUser):
    return service.get_my_campus_permissions(current_user)


@router.get("/campus")
def list_campus_news(
    danh_muc: str | None = Query(default=None),
    ma_cong_dong: int | None = Query(default=None, gt=0),
    search: str = Query(default=""),
    include_expired: bool = Query(default=False),
    exact_scope: bool = Query(default=False),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
):
    return service.list_student_campus_news(
        danh_muc=danh_muc,
        ma_cong_dong=ma_cong_dong,
        search=search,
        include_expired=include_expired,
        exact_scope=exact_scope,
        limit=limit,
        offset=offset,
    )


@router.get("/admin/campus")
def admin_list_campus_news(
    current_user: CurrentUser,
    danh_muc: str | None = Query(default=None),
    ma_cong_dong: int | None = Query(default=None, gt=0),
    trang_thai: str | None = Query(default=None),
    search: str = Query(default=""),
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
):
    return service.list_admin_campus_news(
        actor=current_user,
        danh_muc=danh_muc,
        ma_cong_dong=ma_cong_dong,
        trang_thai=trang_thai,
        search=search,
        limit=limit,
        offset=offset,
    )


@router.post("/admin/campus", status_code=201)
async def admin_create_campus_news(
    payload: CampusCreateRequest,
    current_user: CurrentUser,
    background_tasks: BackgroundTasks,
):
    return await run_in_threadpool(
        service.create_campus_news,
        actor=current_user,
        ma_cong_dong=payload.ma_cong_dong,
        danh_muc=payload.danh_muc,
        tieu_de=payload.tieu_de,
        noi_dung=payload.noi_dung,
        ngay_het_han=payload.ngay_het_han,
        trang_thai=payload.trang_thai,
        background_tasks=background_tasks,
    )


@router.put("/admin/campus/{news_id}")
def admin_update_campus_news(
    news_id: int,
    payload: CampusUpdateRequest,
    current_user: CurrentUser,
):
    return service.update_campus_news(
        actor=current_user,
        news_id=news_id,
        ma_cong_dong=payload.ma_cong_dong,
        danh_muc=payload.danh_muc,
        tieu_de=payload.tieu_de,
        noi_dung=payload.noi_dung,
        ngay_het_han=payload.ngay_het_han,
        trang_thai=payload.trang_thai,
    )


@router.delete("/admin/campus/{news_id}")
def admin_delete_campus_news(
    news_id: int,
    current_user: CurrentUser,
    hard_delete: bool = Query(default=False),
):
    return service.delete_campus_news(
        actor=current_user,
        news_id=news_id,
        hard_delete=hard_delete,
    )


@router.get("/admin/permissions")
def admin_list_permissions(_admin: AdminUser):
    return service.list_category_permissions()


@router.put("/admin/permissions/{user_id}")
def admin_assign_permissions(
    user_id: int,
    payload: CategoryPermissionsRequest,
    _admin: AdminUser,
):
    return service.assign_user_categories(user_id=user_id, categories=payload.categories)
