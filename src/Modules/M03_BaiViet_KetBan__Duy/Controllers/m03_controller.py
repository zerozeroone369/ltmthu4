"""TCP Command Controller cho M03: Bài viết, Tương tác & Kết bạn (Duy)."""
from __future__ import annotations

from typing import Any

from src.Shared.errors import AppError
from src.Shared.middlewares.auth_middleware import verify_token
from src.Shared.validation import opt_bool, opt_int, opt_str, req_int, req_str

from ..Models import m03_model as model
from ..Services import m03_service as service

ACTIONS = [
    "STATUS",
    "POST_LIST",
    "POST_DETAIL",
    "POST_CREATE",
    "POST_UPDATE",
    "POST_DELETE",
    "COMMENT_LIST",
    "COMMENT_CREATE",
    "COMMENT_DELETE",
    "POST_LIKE",
    "FRIEND_SEARCH",
    "FRIEND_LIST",
    "FRIEND_REQUEST",
    "FRIEND_RESPOND",
    "FRIEND_REMOVE",
]


def handle_command(action: str, payload: dict[str, Any], token: str = "") -> tuple[int, dict[str, Any]]:
    act = action.upper()

    if act == "STATUS":
        return 200, {"ok": True, **model.get_module_health(), "actions": ACTIONS}

    current_user = verify_token(token)
    uid = current_user["user_id"]
    actor_name = current_user.get("full_name") or current_user.get("email") or "Sinh viên"

    if act == "POST_LIST":
        data = service.list_posts(
            viewer_id=uid,
            cong_dong_id=opt_int(payload, "cong_dong_id"),
            danh_muc=opt_str(payload, "danh_muc"),
            search=opt_str(payload, "search", default="") or "",
            mine=bool(opt_bool(payload, "mine", default=False)),
            limit=opt_int(payload, "limit", default=30, min_val=1, max_val=100) or 30,
            offset=opt_int(payload, "offset", default=0, min_val=0) or 0,
        )
        return 200, {"ok": True, **data}

    if act == "POST_DETAIL":
        post_id = req_int(payload, "post_id", min_val=1)
        return 200, {"ok": True, **service.get_post_detail(post_id=post_id, viewer_id=uid)}

    if act == "POST_CREATE":
        res = service.create_post(
            user_id=uid,
            cong_dong_id=req_int(payload, "cong_dong_id", min_val=1),
            noi_dung=req_str(payload, "noi_dung", min_len=1),
            danh_muc=opt_str(payload, "danh_muc", default="HocTap", max_len=30) or "HocTap",
            tep_dinh_kem=opt_str(payload, "tep_dinh_kem", max_len=500),
        )
        return 201, res

    if act == "POST_UPDATE":
        post_id = req_int(payload, "post_id", min_val=1)
        res = service.update_post(
            post_id=post_id,
            user_id=uid,
            noi_dung=opt_str(payload, "noi_dung"),
            danh_muc=opt_str(payload, "danh_muc", max_len=30),
            cong_dong_id=opt_int(payload, "cong_dong_id", min_val=1),
            tep_dinh_kem=opt_str(payload, "tep_dinh_kem", max_len=500),
            tep_dinh_kem_provided="tep_dinh_kem" in payload,
        )
        return 200, res

    if act == "POST_DELETE":
        post_id = req_int(payload, "post_id", min_val=1)
        return 200, service.delete_post(post_id=post_id, user_id=uid)

    if act == "COMMENT_LIST":
        post_id = req_int(payload, "post_id", min_val=1)
        return 200, {"ok": True, **service.list_post_comments(post_id=post_id, viewer_id=uid)}

    if act == "COMMENT_CREATE":
        post_id = req_int(payload, "post_id", min_val=1)
        res = service.add_comment(
            post_id=post_id,
            user_id=uid,
            actor_name=actor_name,
            noi_dung=req_str(payload, "noi_dung", min_len=1, max_len=2000),
        )
        return 201, res

    if act == "COMMENT_DELETE":
        post_id = req_int(payload, "post_id", min_val=1)
        comment_id = req_int(payload, "comment_id", min_val=1)
        return 200, service.delete_comment(post_id=post_id, comment_id=comment_id, user_id=uid)

    if act == "POST_LIKE":
        post_id = req_int(payload, "post_id", min_val=1)
        return 200, service.toggle_like(post_id=post_id, user_id=uid, actor_name=actor_name)

    if act == "FRIEND_SEARCH":
        data = service.search_students(
            viewer_id=uid,
            query=opt_str(payload, "q", default="") or "",
            lop_id=opt_int(payload, "lop_id"),
            limit=opt_int(payload, "limit", default=30, min_val=1, max_val=100) or 30,
        )
        return 200, {"ok": True, **data}

    if act == "FRIEND_LIST":
        return 200, {"ok": True, **service.list_friends_and_requests(user_id=uid)}

    if act == "FRIEND_REQUEST":
        res = service.send_friend_request(
            sender_id=uid,
            sender_name=actor_name,
            target_id=req_int(payload, "ma_nguoi_nhan", min_val=1),
        )
        return 201, res

    if act == "FRIEND_RESPOND":
        friendship_id = req_int(payload, "friendship_id", min_val=1)
        accepted = opt_bool(payload, "chap_nhan")
        trang_thai = opt_str(payload, "trang_thai", max_len=20)
        if accepted is None and trang_thai is not None:
            if trang_thai == "BanBe":
                accepted = True
            elif trang_thai == "TuChoi":
                accepted = False
            else:
                raise AppError(400, "trang_thai phải là 'BanBe' hoặc 'TuChoi'.")
        if accepted is None:
            raise AppError(400, "Cần truyền 'chap_nhan' hoặc 'trang_thai'.")
        return 200, service.respond_friend_request(
            friendship_id=friendship_id,
            user_id=uid,
            responder_name=actor_name,
            chap_nhan=accepted,
        )

    if act == "FRIEND_REMOVE":
        friendship_id = req_int(payload, "friendship_id", min_val=1)
        return 200, service.remove_friendship(friendship_id=friendship_id, user_id=uid)

    raise AppError(404, f"Không tìm thấy lệnh M03.{act}.")
