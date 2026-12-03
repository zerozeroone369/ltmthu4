"""TCP Command Controller cho M02: Cây Cộng đồng 5 Cấp (Trường → Lớp) (Duy)."""
from __future__ import annotations

from typing import Any

from src.Shared.errors import AppError
from src.Shared.middlewares.auth_middleware import require_admin, verify_token
from src.Shared.validation import opt_bool, opt_int, opt_str, req_int, req_str

from ..Models import m02_model as model
from ..Services import m02_service as service

ACTIONS = [
    "STATUS",
    "COMMUNITIES_ROOTS",
    "COMMUNITIES_TREE",
    "COMMUNITIES_CHAIN",
    "COMMUNITIES_CHILDREN",
    "COMMUNITIES_DESCENDANTS",
    "ADMIN_LIST",
    "ADMIN_CREATE",
    "ADMIN_UPDATE",
    "ADMIN_DELETE",
]


def handle_command(action: str, payload: dict[str, Any], token: str = "") -> tuple[int, dict[str, Any]]:
    act = action.upper()

    if act == "STATUS":
        return 200, {"ok": True, **model.get_module_health(), "actions": ACTIONS}

    if act == "COMMUNITIES_ROOTS":
        include_inactive = bool(opt_bool(payload, "include_inactive", default=False))
        return 200, {"ok": True, "items": service.list_roots(include_inactive=include_inactive)}

    if act == "COMMUNITIES_TREE":
        include_inactive = bool(opt_bool(payload, "include_inactive", default=False))
        return 200, {"ok": True, **service.get_community_tree(include_inactive=include_inactive)}

    if act == "COMMUNITIES_CHAIN":
        lop_id = req_int(payload, "lop_id", min_val=1)
        return 200, {"ok": True, **service.get_community_chain(lop_id)}

    if act == "COMMUNITIES_CHILDREN":
        parent_id = req_int(payload, "parent_id", min_val=1)
        include_inactive = bool(opt_bool(payload, "include_inactive", default=False))
        return 200, {"ok": True, **service.list_children(parent_id=parent_id, include_inactive=include_inactive)}

    if act == "COMMUNITIES_DESCENDANTS":
        community_id = req_int(payload, "community_id", min_val=1)
        include_inactive = bool(opt_bool(payload, "include_inactive", default=False))
        return 200, {"ok": True, **service.get_community_descendants(community_id, include_inactive=include_inactive)}

    if act == "ADMIN_LIST":
        require_admin(verify_token(token))
        data = service.admin_list_communities(
            cap_do=opt_str(payload, "cap_do"),
            trang_thai=opt_str(payload, "trang_thai"),
            parent_id=opt_int(payload, "parent_id"),
            search=opt_str(payload, "search", default="") or "",
        )
        return 200, {"ok": True, **data}

    if act == "ADMIN_CREATE":
        require_admin(verify_token(token))
        res = service.admin_create_community(
            cap_do=req_str(payload, "cap_do", min_len=1, max_len=20),
            ten_cong_dong=req_str(payload, "ten_cong_dong", min_len=1, max_len=200),
            ma_cong_dong_cha=opt_int(payload, "ma_cong_dong_cha"),
            ky_hieu=opt_str(payload, "ky_hieu", max_len=30),
            nam_bat_dau=opt_int(payload, "nam_bat_dau"),
        )
        return 201, res

    if act == "ADMIN_UPDATE":
        require_admin(verify_token(token))
        community_id = req_int(payload, "community_id", min_val=1)
        res = service.admin_update_community(
            community_id,
            ten_cong_dong=opt_str(payload, "ten_cong_dong", max_len=200),
            ky_hieu=opt_str(payload, "ky_hieu", max_len=30),
            ma_cong_dong_cha=opt_int(payload, "ma_cong_dong_cha"),
            ma_cong_dong_cha_provided="ma_cong_dong_cha" in payload,
            nam_bat_dau=opt_int(payload, "nam_bat_dau"),
            nam_bat_dau_provided="nam_bat_dau" in payload,
            trang_thai=opt_str(payload, "trang_thai", max_len=20),
        )
        return 200, res

    if act == "ADMIN_DELETE":
        require_admin(verify_token(token))
        community_id = req_int(payload, "community_id", min_val=1)
        hard = bool(opt_bool(payload, "hard", default=False))
        cascade = bool(opt_bool(payload, "cascade", default=False))
        if hard:
            return 200, service.admin_hard_delete_community(community_id)
        return 200, service.admin_deactivate_community(community_id, cascade=cascade)

    raise AppError(404, f"Không tìm thấy lệnh M02.{act}.")
