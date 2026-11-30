"""FastAPI Controller cho M6: Nhóm học Tập (Study Groups) (Bảo)."""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Body, Depends, Header, HTTPException, Query
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from src.Shared.middlewares.auth_middleware import decode_and_validate_token, verify_token

from ..Models import m06_model as model
from ..Services import m06_service as service

router = APIRouter(prefix="/api/m06", tags=["M6 - Bảo"])

CurrentUser = Annotated[dict, Depends(verify_token)]


def optional_user(authorization: str = Header(default="")) -> dict | None:
    """Resolve authenticated user when Bearer header is supplied; allow anonymous reads otherwise."""
    if not authorization:
        return None
    if not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Thiếu Bearer Token xác thực.")
    token = authorization[7:].strip()
    if not token:
        raise HTTPException(status_code=401, detail="Bearer Token rỗng.")
    return decode_and_validate_token(token)


OptionalUser = Annotated[dict | None, Depends(optional_user)]


class CreateGroupRequest(BaseModel):
    ma_mon_hoc: int = Field(..., gt=0)
    ma_cong_dong: int = Field(..., gt=0)
    ten_nhom: str = Field(..., min_length=1, max_length=200)
    muc_tieu: str = Field(default="", max_length=500)
    so_thanh_vien_toi_da: int = Field(default=10, ge=2, le=200)


class JoinGroupRequest(BaseModel):
    loi_nhan: str | None = Field(default=None, max_length=500)


class ReviewJoinRequest(BaseModel):
    trang_thai: str | None = Field(default=None, max_length=20)
    decision: str | None = Field(default=None, max_length=20)
    approve: bool | None = None


class CapacityUpdateRequest(BaseModel):
    so_thanh_vien_toi_da: int = Field(..., ge=2, le=200)


class TransferLeaveRequest(BaseModel):
    new_leader_id: int | None = Field(default=None, gt=0)


@router.get("/status")
def module_status():
    return {
        "ok": True,
        **model.get_module_health(),
        "endpoints": [
            "GET /api/m06/meta",
            "POST /api/m06/groups",
            "GET /api/m06/groups/search",
            "GET /api/m06/groups/{id}",
            "POST /api/m06/groups/{id}/join",
            "PUT /api/m06/groups/{id}/requests/{uid}",
            "PUT /api/m06/groups/{id}/capacity",
            "POST /api/m06/groups/{id}/transfer-leave",
        ],
    }


@router.get("/meta")
def get_meta():
    return service.get_meta_options()


@router.post("/groups", status_code=201)
def create_group(payload: CreateGroupRequest, current_user: CurrentUser):
    return service.create_study_group(
        creator_id=current_user["user_id"],
        ma_mon_hoc=payload.ma_mon_hoc,
        ma_cong_dong=payload.ma_cong_dong,
        ten_nhom=payload.ten_nhom,
        muc_tieu=payload.muc_tieu,
        so_thanh_vien_toi_da=payload.so_thanh_vien_toi_da,
    )


@router.get("/groups/search")
def search_groups(
    current_user: OptionalUser,
    q: str = Query(default=""),
    ma_mon_hoc: int | None = Query(default=None, gt=0),
    ma_cong_dong: int | None = Query(default=None, gt=0),
    trang_thai: str | None = Query(default=None),
    only_mine: bool = Query(default=False),
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
):
    return service.search_study_groups(
        q=q,
        ma_mon_hoc=ma_mon_hoc,
        ma_cong_dong=ma_cong_dong,
        trang_thai=trang_thai,
        only_mine=only_mine,
        viewer_id=current_user["user_id"] if current_user else None,
        limit=limit,
        offset=offset,
    )


@router.get("/groups/{group_id}")
def get_group_detail(group_id: int, current_user: OptionalUser):
    return service.get_study_group_detail(
        group_id=group_id,
        viewer_id=current_user["user_id"] if current_user else None,
    )


@router.post("/groups/{group_id}/join", status_code=201)
async def join_group(
    group_id: int,
    current_user: CurrentUser,
    background_tasks: BackgroundTasks,
    payload: JoinGroupRequest = Body(default_factory=JoinGroupRequest),
):
    return await run_in_threadpool(
        service.request_to_join_group,
        group_id=group_id,
        user_id=current_user["user_id"],
        loi_nhan=payload.loi_nhan,
        background_tasks=background_tasks,
    )


@router.put("/groups/{group_id}/requests/{uid}")
async def review_join_request(
    group_id: int,
    uid: int,
    payload: ReviewJoinRequest,
    current_user: CurrentUser,
    background_tasks: BackgroundTasks,
):
    raw_decision = payload.trang_thai or payload.decision
    if raw_decision is None and payload.approve is not None:
        raw_decision = "DaThamGia" if payload.approve else "TuChoi"
    if not raw_decision:
        raw_decision = ""
    return await run_in_threadpool(
        service.review_join_request,
        group_id=group_id,
        leader_id=current_user["user_id"],
        target_user_id=uid,
        raw_decision=raw_decision,
        background_tasks=background_tasks,
    )


@router.put("/groups/{group_id}/capacity")
def update_capacity(
    group_id: int,
    payload: CapacityUpdateRequest,
    current_user: CurrentUser,
):
    return service.update_group_capacity(
        group_id=group_id,
        leader_id=current_user["user_id"],
        so_thanh_vien_toi_da=payload.so_thanh_vien_toi_da,
    )


@router.post("/groups/{group_id}/transfer-leave")
async def transfer_and_leave(
    group_id: int,
    current_user: CurrentUser,
    background_tasks: BackgroundTasks,
    payload: TransferLeaveRequest = Body(default_factory=TransferLeaveRequest),
):
    return await run_in_threadpool(
        service.transfer_and_leave_group,
        group_id=group_id,
        user_id=current_user["user_id"],
        new_leader_id=payload.new_leader_id,
        background_tasks=background_tasks,
    )
