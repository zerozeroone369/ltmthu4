"""TCP Command Controller cho M06: Nhóm học Tập (Study Groups) (Bảo)."""
from __future__ import annotations

from typing import Any

from src.Shared.errors import AppError
from src.Shared.middlewares.auth_middleware import optional_user, verify_token
from src.Shared.validation import opt_bool, opt_int, opt_str, req_int, req_str

from ..Models import m06_model as model
from ..Services import m06_service as service

ACTIONS = [
    "STATUS",
    "META",
    "GROUP_CREATE",
    "GROUP_SEARCH",
    "GROUP_DETAIL",
    "GROUP_JOIN",
    "GROUP_REVIEW_REQUEST",
    "GROUP_UPDATE_CAPACITY",
    "GROUP_TRANSFER_LEAVE",
    "GROUP_REMOVE_MEMBER",
    "GROUP_DISBAND",
]


def handle_command(action: str, payload: dict[str, Any], token: str = "") -> tuple[int, dict[str, Any]]:
    act = action.upper()

    if act == "STATUS":
        return 200, {"ok": True, **model.get_module_health(), "actions": ACTIONS}

    if act == "META":
        return 200, service.get_meta_options()

    if act == "GROUP_CREATE":
        current_user = verify_token(token)
        res = service.create_study_group(
            creator_id=current_user["user_id"],
            ma_mon_hoc=req_int(payload, "ma_mon_hoc", min_val=1),
            ma_cong_dong=req_int(payload, "ma_cong_dong", min_val=1),
            ten_nhom=req_str(payload, "ten_nhom", min_len=1, max_len=200),
            muc_tieu=opt_str(payload, "muc_tieu", default="", max_len=500) or "",
            so_thanh_vien_toi_da=opt_int(payload, "so_thanh_vien_toi_da", default=10, min_val=2, max_val=200) or 10,
        )
        return 201, res

    if act == "GROUP_SEARCH":
        current_user = optional_user(token)
        res = service.search_study_groups(
            q=opt_str(payload, "q", default="") or "",
            ma_mon_hoc=opt_int(payload, "ma_mon_hoc", min_val=1),
            ma_cong_dong=opt_int(payload, "ma_cong_dong", min_val=1),
            trang_thai=opt_str(payload, "trang_thai"),
            only_mine=bool(opt_bool(payload, "only_mine", default=False)),
            viewer_id=current_user["user_id"] if current_user else None,
            limit=opt_int(payload, "limit", default=30, min_val=1, max_val=100) or 30,
            offset=opt_int(payload, "offset", default=0, min_val=0) or 0,
        )
        return 200, res

    if act == "GROUP_DETAIL":
        current_user = optional_user(token)
        gid = req_int(payload, "group_id", min_val=1)
        return 200, service.get_study_group_detail(
            group_id=gid,
            viewer_id=current_user["user_id"] if current_user else None,
        )

    if act == "GROUP_JOIN":
        current_user = verify_token(token)
        gid = req_int(payload, "group_id", min_val=1)
        res = service.request_to_join_group(
            group_id=gid,
            user_id=current_user["user_id"],
            loi_nhan=opt_str(payload, "loi_nhan", max_len=500),
        )
        return 201, res

    if act == "GROUP_REVIEW_REQUEST":
        current_user = verify_token(token)
        gid = req_int(payload, "group_id", min_val=1)
        uid = req_int(payload, "uid", min_val=1)
        raw_decision = opt_str(payload, "trang_thai", max_len=20) or opt_str(payload, "decision", max_len=20)
        approve = opt_bool(payload, "approve")
        if raw_decision is None and approve is not None:
            raw_decision = "DaThamGia" if approve else "TuChoi"
        return 200, service.review_join_request(
            group_id=gid,
            leader_id=current_user["user_id"],
            target_user_id=uid,
            raw_decision=raw_decision or "",
        )

    if act == "GROUP_UPDATE_CAPACITY":
        current_user = verify_token(token)
        gid = req_int(payload, "group_id", min_val=1)
        return 200, service.update_group_capacity(
            group_id=gid,
            leader_id=current_user["user_id"],
            so_thanh_vien_toi_da=req_int(payload, "so_thanh_vien_toi_da", min_val=2, max_val=200),
        )

    if act == "GROUP_TRANSFER_LEAVE":
        current_user = verify_token(token)
        gid = req_int(payload, "group_id", min_val=1)
        return 200, service.transfer_and_leave_group(
            group_id=gid,
            user_id=current_user["user_id"],
            new_leader_id=opt_int(payload, "new_leader_id", min_val=1),
        )

    if act == "GROUP_REMOVE_MEMBER":
        current_user = verify_token(token)
        gid = req_int(payload, "group_id", min_val=1)
        member_id = req_int(payload, "member_id", min_val=1)
        return 200, service.remove_group_member(
            group_id=gid,
            leader_id=current_user["user_id"],
            target_user_id=member_id,
        )

    if act == "GROUP_DISBAND":
        current_user = verify_token(token)
        gid = req_int(payload, "group_id", min_val=1)
        return 200, service.disband_group(group_id=gid, leader_id=current_user["user_id"])

    raise AppError(404, f"Không tìm thấy lệnh M06.{act}.")
