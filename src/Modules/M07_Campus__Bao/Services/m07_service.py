"""Business logic cho M7: Campus (Tin tức, Học bổng, Sự kiện) và phân quyền chuyên mục (Bảo)."""
from __future__ import annotations

from datetime import datetime

from fastapi import BackgroundTasks, HTTPException

from src.Shared.middlewares.realtime_helper import manager

from ..Models import m07_model as model
from ..Models import m07_permissions as permissions
from ..Models.m07_model import CampusDomainError


async def _push_campus_notifications(notifications: list[dict]) -> None:
    for item in notifications:
        try:
            await manager.send_notification(
                str(item["MaNguoiNhan"]),
                "campus_post",
                {
                    "type": item["LoaiThongBao"],
                    "content": item["NoiDung"],
                    "link": item.get("LienKet"),
                },
            )
        except Exception:
            pass


def _validate_category(danh_muc: str) -> str:
    val = danh_muc.strip()
    if val not in model.CAMPUS_CATEGORIES:
        raise HTTPException(
            status_code=400,
            detail=f"Danh mục tin Campus phải thuộc {list(model.CAMPUS_CATEGORIES)}.",
        )
    return val


def _validate_status(trang_thai: str) -> str:
    val = trang_thai.strip()
    if val not in model.CAMPUS_STATUSES:
        raise HTTPException(
            status_code=400,
            detail=f"Trạng thái tin Campus phải thuộc {list(model.CAMPUS_STATUSES)}.",
        )
    return val


def resolve_user_permissions(user: dict) -> dict:
    """Resolve effective M7 category permissions; QuanTriVien retains full authority."""
    user_id = int(user["user_id"])
    role = str(user.get("role") or "SinhVien")
    is_super_admin = role == "QuanTriVien"
    allowed = list(model.CAMPUS_CATEGORIES) if is_super_admin else permissions.get_user_categories(user_id)
    return {
        "user_id": user_id,
        "role": role,
        "is_super_admin": is_super_admin,
        "allowed_categories": allowed,
        "can_manage_any": bool(allowed),
        "can_delegate": is_super_admin,
    }


def _require_category_access(user: dict, danh_muc: str | None = None) -> dict:
    perms = resolve_user_permissions(user)
    if not perms["can_manage_any"]:
        raise HTTPException(
            status_code=403,
            detail=(
                "Bạn không có quyền quản trị chuyên mục Campus nào. "
                "Chỉ QuanTriVien hoặc SinhVien được QuanTriVien ủy quyền mới thực hiện được."
            ),
        )
    if danh_muc is not None and danh_muc not in perms["allowed_categories"]:
        allowed_txt = ", ".join(perms["allowed_categories"])
        raise HTTPException(
            status_code=403,
            detail=f"Bạn chỉ được phép quản trị chuyên mục [{allowed_txt}], không có quyền trên '{danh_muc}'.",
        )
    return perms


def get_campus_meta() -> dict:
    return {
        "ok": True,
        "categories": list(model.CAMPUS_CATEGORIES),
        "statuses": list(model.CAMPUS_STATUSES),
        "communities": model.list_communities(),
    }


def get_my_campus_permissions(user: dict) -> dict:
    return {"ok": True, **resolve_user_permissions(user)}


def list_student_campus_news(
    *,
    danh_muc: str | None = None,
    ma_cong_dong: int | None = None,
    search: str = "",
    include_expired: bool = False,
    exact_scope: bool = False,
    limit: int = 20,
    offset: int = 0,
) -> dict:
    cat = _validate_category(danh_muc) if danh_muc else None
    data = model.list_campus_news(
        danh_muc=cat,
        ma_cong_dong=ma_cong_dong,
        search=search,
        include_expired=include_expired,
        exact_scope=exact_scope,
        admin_mode=False,
        limit=limit,
        offset=offset,
    )
    return {"ok": True, "limit": limit, "offset": offset, **data}


def list_admin_campus_news(
    *,
    actor: dict,
    danh_muc: str | None = None,
    ma_cong_dong: int | None = None,
    trang_thai: str | None = None,
    search: str = "",
    limit: int = 30,
    offset: int = 0,
) -> dict:
    cat = _validate_category(danh_muc) if danh_muc else None
    status = _validate_status(trang_thai) if trang_thai else None
    perms = _require_category_access(actor, cat)
    data = model.list_campus_news(
        danh_muc=cat,
        allowed_categories=None if perms["is_super_admin"] else perms["allowed_categories"],
        ma_cong_dong=ma_cong_dong,
        trang_thai=status,
        search=search,
        admin_mode=True,
        limit=limit,
        offset=offset,
    )
    return {"ok": True, "limit": limit, "offset": offset, **data}


def create_campus_news(
    *,
    actor: dict,
    ma_cong_dong: int,
    danh_muc: str,
    tieu_de: str,
    noi_dung: str,
    ngay_het_han: datetime | None = None,
    trang_thai: str = "CongBo",
    background_tasks: BackgroundTasks | None = None,
) -> dict:
    cat = _validate_category(danh_muc)
    _require_category_access(actor, cat)
    status = _validate_status(trang_thai)
    title = tieu_de.strip()
    body = noi_dung.strip()
    if not title:
        raise HTTPException(status_code=400, detail="Tiêu đề tin Campus không được để trống.")
    if not body:
        raise HTTPException(status_code=400, detail="Nội dung tin Campus không được để trống.")

    try:
        res = model.create_campus_news_transaction(
            admin_id=int(actor["user_id"]),
            ma_cong_dong=ma_cong_dong,
            danh_muc=cat,
            tieu_de=title,
            noi_dung=body,
            ngay_het_han=ngay_het_han,
            trang_thai=status,
        )
    except CampusDomainError as exc:
        if exc.code == "COMMUNITY_NOT_FOUND":
            raise HTTPException(status_code=404, detail="Phạm vi cộng đồng không tồn tại hoặc đã ngừng hoạt động.") from exc
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    notifications = res.get("notifications") or []
    if background_tasks is not None and notifications:
        background_tasks.add_task(_push_campus_notifications, notifications)

    return {
        "ok": True,
        "message": "Đã đăng tin Campus thành công.",
        "notified_count": len(notifications),
        "news": res["news"],
    }


def update_campus_news(
    *,
    actor: dict,
    news_id: int,
    ma_cong_dong: int | None = None,
    danh_muc: str | None = None,
    tieu_de: str | None = None,
    noi_dung: str | None = None,
    ngay_het_han: datetime | None = None,
    trang_thai: str | None = None,
) -> dict:
    _require_category_access(actor)

    fields: dict = {}
    if ma_cong_dong is not None:
        fields["MaCongDong"] = ma_cong_dong
    if danh_muc is not None:
        new_cat = _validate_category(danh_muc)
        _require_category_access(actor, new_cat)
        fields["DanhMuc"] = new_cat
    if tieu_de is not None:
        clean_title = tieu_de.strip()
        if not clean_title:
            raise HTTPException(status_code=400, detail="Tiêu đề tin Campus không được để trống.")
        fields["TieuDe"] = clean_title
    if noi_dung is not None:
        clean_body = noi_dung.strip()
        if not clean_body:
            raise HTTPException(status_code=400, detail="Nội dung tin Campus không được để trống.")
        fields["NoiDung"] = clean_body
    if ngay_het_han is not None:
        fields["NgayHetHan"] = ngay_het_han
    if trang_thai is not None:
        fields["TrangThai"] = _validate_status(trang_thai)

    if not fields:
        raise HTTPException(status_code=400, detail="Không có trường dữ liệu nào cần cập nhật.")

    existing = model.get_campus_news_by_id(news_id)
    if not existing:
        raise HTTPException(status_code=404, detail="Không tìm thấy bản tin Campus.")
    _require_category_access(actor, existing["DanhMuc"])

    try:
        updated = model.update_campus_news(news_id=news_id, fields=fields)
    except CampusDomainError as exc:
        if exc.code == "COMMUNITY_NOT_FOUND":
            raise HTTPException(status_code=404, detail="Phạm vi cộng đồng không tồn tại hoặc đã ngừng hoạt động.") from exc
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if not updated:
        raise HTTPException(status_code=404, detail="Không tìm thấy bản tin Campus.")

    return {
        "ok": True,
        "message": f"Đã cập nhật bản tin Campus #{news_id}.",
        "news": updated,
    }


def delete_campus_news(*, actor: dict, news_id: int, hard_delete: bool = False) -> dict:
    _require_category_access(actor)
    existing = model.get_campus_news_by_id(news_id)
    if not existing:
        raise HTTPException(status_code=404, detail="Không tìm thấy bản tin Campus.")
    _require_category_access(actor, existing["DanhMuc"])

    removed = model.delete_campus_news(news_id=news_id, hard_delete=hard_delete)
    if not removed:
        raise HTTPException(status_code=404, detail="Không tìm thấy bản tin Campus.")
    msg = (
        f"Đã xóa vĩnh viễn bản tin Campus #{news_id}."
        if hard_delete
        else f"Đã ẩn bản tin Campus #{news_id} ('DaAn')."
    )
    return {"ok": True, "message": msg, "news": removed}


def list_category_permissions() -> dict:
    users = model.list_assignable_users()
    assignments = permissions.list_all_assignments()
    enriched = []
    for u in users:
        uid = int(u["MaNguoiDung"])
        assigned = assignments.get(uid, [])
        effective = list(model.CAMPUS_CATEGORIES) if u["VaiTro"] == "QuanTriVien" else assigned
        enriched.append(
            {
                "MaNguoiDung": uid,
                "HoTen": u["HoTen"],
                "Email": u["Email"],
                "MaSinhVien": u.get("MaSinhVien"),
                "VaiTro": u["VaiTro"],
                "TenLop": u.get("TenLop"),
                "assigned_categories": assigned,
                "effective_categories": effective,
            }
        )
    return {"ok": True, "categories": list(model.CAMPUS_CATEGORIES), "users": enriched}


def assign_user_categories(*, user_id: int, categories: list[str]) -> dict:
    validated = [_validate_category(cat) for cat in categories]
    target = model.get_user_basic_by_id(user_id)
    if not target or target.get("TrangThai") != "HoatDong":
        raise HTTPException(status_code=404, detail="Không tìm thấy tài khoản đang hoạt động.")

    saved = permissions.set_user_categories(user_id, validated)
    label = ", ".join(saved) if saved else "(Không có chuyên mục nào)"
    return {
        "ok": True,
        "user_id": user_id,
        "ho_ten": target["HoTen"],
        "assigned_categories": saved,
        "message": f"Đã cập nhật quyền chuyên mục M7 cho {target['HoTen']}: {label}.",
    }
