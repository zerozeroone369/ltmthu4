"""Business logic cho M6: Nhóm học Tập (Study Groups) (Bảo)."""
from __future__ import annotations

from src.Shared.errors import AppError
from src.Shared.middlewares.realtime_helper import manager

from ..Models import m06_model as model
from ..Models.m06_model import DomainError

_VALID_GROUP_FILTER_STATUSES = {"DangTuyen", "DaDay", "DaDong"}
_APPROVE_VALUES = {"DaThamGia", "ChapNhan"}
_REJECT_VALUES = {"TuChoi"}


def _push_tcp_notification(notification: dict | None, event_type: str = "notification") -> None:
    if not notification:
        return
    try:
        manager.send_notification(
            str(notification["MaNguoiNhan"]),
            event_type,
            {
                "type": notification["LoaiThongBao"],
                "content": notification["NoiDung"],
                "link": notification.get("LienKet"),
            },
        )
    except Exception:
        pass


def _schedule_notification(
    _background_tasks: object | None,
    notification: dict | None,
    event_type: str = "notification",
) -> None:
    if notification:
        _push_tcp_notification(notification, event_type)


def _raise_for_domain_error(exc: DomainError) -> None:
    code = exc.code
    if code == "SUBJECT_NOT_FOUND":
        raise AppError(status_code=404, detail="Môn học không tồn tại hoặc đã ngừng mở.") from exc
    if code == "COMMUNITY_NOT_FOUND":
        raise AppError(status_code=404, detail="Cộng đồng không tồn tại hoặc đã ngừng hoạt động.") from exc
    if code == "GROUP_NOT_FOUND":
        raise AppError(status_code=404, detail="Không tìm thấy nhóm học tập.") from exc
    if code == "GROUP_CLOSED":
        raise AppError(status_code=400, detail="Nhóm học này đã đóng hoặc không còn hoạt động.") from exc
    if code == "GROUP_FULL":
        raise AppError(status_code=409, detail="Nhóm học đã đạt sĩ số tối đa.") from exc
    if code == "ALREADY_MEMBER":
        raise AppError(status_code=409, detail="Bạn đã là thành viên chính thức của nhóm này.") from exc
    if code == "ALREADY_PENDING":
        raise AppError(status_code=409, detail="Bạn đã gửi yêu cầu tham gia và đang chờ Trưởng nhóm duyệt.") from exc
    if code == "NOT_LEADER":
        raise AppError(status_code=403, detail="Chỉ Trưởng nhóm mới có quyền thực hiện thao tác này.") from exc
    if code == "REQUEST_NOT_FOUND":
        raise AppError(status_code=404, detail="Không tìm thấy yêu cầu tham gia của sinh viên này.") from exc
    if code == "REQUEST_NOT_PENDING":
        raise AppError(status_code=409, detail="Yêu cầu tham gia này đã được xử lý trước đó.") from exc
    if code == "CAPACITY_BELOW_CURRENT":
        cur_cnt = exc.extra.get("current_count", 0)
        raise AppError(
            status_code=400,
            detail=f"Sức chứa tối đa mới không được nhỏ hơn sĩ số hiện tại ({cur_cnt} thành viên).",
        ) from exc
    if code == "NOT_MEMBER":
        raise AppError(status_code=400, detail="Bạn không phải là thành viên chính thức của nhóm này.") from exc
    if code == "TARGET_NOT_MEMBER":
        raise AppError(status_code=404, detail="Sinh viên này không phải là thành viên chính thức của nhóm.") from exc
    if code == "NEW_LEADER_REQUIRED":
        raise AppError(
            status_code=400,
            detail="Bạn là Trưởng nhóm và nhóm vẫn còn thành viên khác; vui lòng chọn người kế nhiệm trước khi rời nhóm.",
        ) from exc
    if code == "INVALID_SUCCESSOR":
        raise AppError(
            status_code=400,
            detail="Người được bàn giao quyền phải là một thành viên chính thức khác đang ở trong nhóm.",
        ) from exc
    raise AppError(status_code=400, detail=f"Thao tác nhóm thất bại: {code}") from exc


def get_meta_options() -> dict:
    return {"ok": True, **model.list_meta_options()}


def create_study_group(
    *,
    creator_id: int,
    ma_mon_hoc: int,
    ma_cong_dong: int,
    ten_nhom: str,
    muc_tieu: str = "",
    so_thanh_vien_toi_da: int = 10,
) -> dict:
    clean_name = ten_nhom.strip()
    if not clean_name:
        raise AppError(status_code=400, detail="Tên nhóm học không được để trống.")
    if so_thanh_vien_toi_da < 2 or so_thanh_vien_toi_da > 200:
        raise AppError(status_code=400, detail="Sĩ số tối đa phải từ 2 đến 200 thành viên.")

    try:
        group = model.create_group_transaction(
            creator_id=creator_id,
            ma_mon_hoc=ma_mon_hoc,
            ma_cong_dong=ma_cong_dong,
            ten_nhom=clean_name,
            muc_tieu=muc_tieu.strip(),
            so_thanh_vien_toi_da=so_thanh_vien_toi_da,
        )
    except DomainError as exc:
        _raise_for_domain_error(exc)

    return {
        "ok": True,
        "message": f"Đã tạo nhóm học '{group['TenNhom']}' và gán bạn làm Trưởng nhóm.",
        "group": group,
    }


def search_study_groups(
    *,
    q: str = "",
    ma_mon_hoc: int | None = None,
    ma_cong_dong: int | None = None,
    trang_thai: str | None = None,
    only_mine: bool = False,
    viewer_id: int | None = None,
    limit: int = 30,
    offset: int = 0,
) -> dict:
    if trang_thai and trang_thai not in _VALID_GROUP_FILTER_STATUSES:
        raise AppError(status_code=400, detail="Trạng thái lọc nhóm phải là DangTuyen, DaDay hoặc DaDong.")
    if only_mine and viewer_id is None:
        raise AppError(status_code=401, detail="Cần đăng nhập để lọc các nhóm của bạn.")

    data = model.search_groups(
        q=q,
        ma_mon_hoc=ma_mon_hoc,
        ma_cong_dong=ma_cong_dong,
        trang_thai=trang_thai,
        only_mine=only_mine,
        viewer_id=viewer_id,
        limit=limit,
        offset=offset,
    )
    return {"ok": True, "limit": limit, "offset": offset, **data}


def get_study_group_detail(*, group_id: int, viewer_id: int | None = None) -> dict:
    detail = model.get_group_detail(group_id, viewer_id=viewer_id)
    if not detail:
        raise AppError(status_code=404, detail="Không tìm thấy nhóm học tập.")
    return {"ok": True, **detail}


def request_to_join_group(
    *,
    group_id: int,
    user_id: int,
    loi_nhan: str | None = None,
    background_tasks: object | None = None,
) -> dict:
    clean_msg = loi_nhan.strip() if loi_nhan and loi_nhan.strip() else None
    try:
        res = model.join_group_transaction(group_id=group_id, user_id=user_id, loi_nhan=clean_msg)
    except DomainError as exc:
        _raise_for_domain_error(exc)

    _schedule_notification(background_tasks, res["notification"], event_type="join_request")
    return {
        "ok": True,
        "message": "Đã gửi yêu cầu tham gia nhóm, vui lòng chờ Trưởng nhóm phê duyệt.",
        "membership": res["membership"],
    }


def review_join_request(
    *,
    group_id: int,
    leader_id: int,
    target_user_id: int,
    raw_decision: str,
    background_tasks: object | None = None,
) -> dict:
    token = raw_decision.strip()
    if token in _APPROVE_VALUES:
        decision = "DaThamGia"
    elif token in _REJECT_VALUES:
        decision = "TuChoi"
    else:
        raise AppError(
            status_code=400,
            detail="Trạng thái duyệt phải là 'DaThamGia' (hoặc 'ChapNhan') hoặc 'TuChoi'.",
        )

    try:
        res = model.review_join_request_transaction(
            group_id=group_id,
            leader_id=leader_id,
            target_user_id=target_user_id,
            decision=decision,
        )
    except DomainError as exc:
        _raise_for_domain_error(exc)

    _schedule_notification(background_tasks, res["notification"], event_type="notification")
    msg = (
        "Đã duyệt sinh viên vào nhóm học tập."
        if decision == "DaThamGia"
        else "Đã từ chối yêu cầu tham gia nhóm."
    )
    return {"ok": True, "message": msg, "group": res["group"]}


def update_group_capacity(
    *,
    group_id: int,
    leader_id: int,
    so_thanh_vien_toi_da: int,
) -> dict:
    if so_thanh_vien_toi_da < 2 or so_thanh_vien_toi_da > 200:
        raise AppError(status_code=400, detail="Sức chứa tối đa phải từ 2 đến 200 thành viên.")

    try:
        group = model.update_capacity_transaction(
            group_id=group_id,
            leader_id=leader_id,
            new_max=so_thanh_vien_toi_da,
        )
    except DomainError as exc:
        _raise_for_domain_error(exc)

    return {
        "ok": True,
        "message": f"Đã cập nhật sức chứa tối đa của nhóm thành {so_thanh_vien_toi_da} thành viên.",
        "group": group,
    }


def transfer_and_leave_group(
    *,
    group_id: int,
    user_id: int,
    new_leader_id: int | None = None,
    background_tasks: object | None = None,
) -> dict:
    try:
        res = model.transfer_and_leave_transaction(
            group_id=group_id,
            user_id=user_id,
            new_leader_id=new_leader_id,
        )
    except DomainError as exc:
        _raise_for_domain_error(exc)

    _schedule_notification(background_tasks, res["notification"], event_type="notification")

    action = res["action"]
    if action == "group_closed":
        msg = "Bạn là thành viên cuối cùng rời đi nên nhóm học đã được đóng ('DaDong')."
    elif action == "leader_transferred_and_left":
        msg = f"Đã bàn giao quyền Trưởng nhóm cho thành viên #{new_leader_id} và rời nhóm thành công."
    else:
        msg = "Bạn đã rời khỏi nhóm học tập."

    return {
        "ok": True,
        "action": action,
        "message": msg,
        "group": res["group"],
    }


def remove_group_member(
    *,
    group_id: int,
    leader_id: int,
    target_user_id: int,
    background_tasks: object | None = None,
) -> dict:
    try:
        res = model.remove_member_transaction(
            group_id=group_id,
            leader_id=leader_id,
            target_user_id=target_user_id,
        )
    except DomainError as exc:
        if exc.code == "CANNOT_REMOVE_SELF":
            raise AppError(status_code=400, detail="Trưởng nhóm không thể tự xóa chính mình; hãy dùng Bàn giao & Rời nhóm.") from exc
        _raise_for_domain_error(exc)

    _schedule_notification(background_tasks, res.get("notification"), event_type="notification")
    return {
        "ok": True,
        "message": f"Đã xóa thành viên #{target_user_id} khỏi nhóm học.",
        "group": res["group"],
    }


def disband_group(
    *,
    group_id: int,
    leader_id: int,
    background_tasks: object | None = None,
) -> dict:
    try:
        res = model.disband_group_transaction(group_id=group_id, leader_id=leader_id)
    except DomainError as exc:
        _raise_for_domain_error(exc)

    for notif in res.get("notifications") or []:
        _schedule_notification(background_tasks, notif, event_type="notification")
    return {
        "ok": True,
        "message": f"Đã giải tán nhóm học #{group_id}.",
        "group": res["group"],
    }
