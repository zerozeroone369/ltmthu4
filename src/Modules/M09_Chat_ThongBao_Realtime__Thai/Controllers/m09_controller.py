"""TCP Command & Realtime Stream Controller cho M09: Nhắn tin Realtime & Thông báo (Thái)."""
from __future__ import annotations

from typing import Any

import psycopg

from src.Modules.M09_Chat_ThongBao_Realtime__Thai.Models import m09_model as model
from src.Shared.errors import AppError
from src.Shared.middlewares.auth_middleware import verify_token
from src.Shared.middlewares.realtime_helper import send_notification as push_event
from src.Shared.validation import opt_bool, opt_int, req_int, req_str

ACTIONS = [
    "STATUS",
    "CHAT_HISTORY",
    "CHAT_SEND",
    "NOTIF_LIST",
    "NOTIF_READ",
]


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


def _create_message(user_id: int, raw: dict[str, Any]):
    recipient_id = opt_int(raw, "recipient_id", min_val=1)
    group_id = opt_int(raw, "group_id", min_val=1)
    content = req_str(raw, "content", min_len=1, max_len=5000)
    if (recipient_id is None) == (group_id is None):
        raise AppError(422, "Tin nhắn phải có đúng một recipient_id hoặc group_id.")
    if not content.strip():
        raise AppError(422, "Nội dung tin nhắn không được để trống.")
    try:
        return model.create_message(user_id, content, recipient_id=recipient_id, group_id=group_id)
    except PermissionError as exc:
        raise AppError(403, str(exc)) from exc
    except LookupError as exc:
        raise AppError(404, str(exc)) from exc
    except ValueError as exc:
        raise AppError(422, str(exc)) from exc


def _deliver_message(message: dict, member_ids: list[int], sender_id: int) -> None:
    for recipient_id in member_ids:
        if recipient_id != sender_id:
            push_event(recipient_id, "chat_message", message)


def send_notification(
    recipient_id: int,
    actor_id: int | None,
    notification_type: str,
    content: str,
    link: str | None = None,
) -> dict | None:
    """Lưu thông báo vào bảng ThongBao rồi đẩy trực tiếp qua kênh TCP Realtime."""
    if not notification_type.strip() or len(notification_type) > 30:
        raise ValueError("Loại thông báo phải có từ 1 đến 30 ký tự.")
    if not content.strip() or len(content) > 500:
        raise ValueError("Nội dung thông báo phải có từ 1 đến 500 ký tự.")
    if link is not None and len(link) > 255:
        raise ValueError("Liên kết thông báo không được vượt quá 255 ký tự.")
    notification = _database_call(
        model.create_notification,
        recipient_id,
        actor_id,
        notification_type,
        content,
        link,
    )
    if notification is not None:
        push_event(recipient_id, "notification", notification)
    return notification


create_and_send_notification = send_notification


def _handle_typing_event(user_id: int, raw_payload: object) -> None:
    if not isinstance(raw_payload, dict):
        return
    is_typing = bool(raw_payload.get("is_typing", True))
    recipient_id = raw_payload.get("recipient_id")
    group_id = raw_payload.get("group_id")
    sender_name = str(raw_payload.get("sender_name") or "").strip()[:100]

    if recipient_id is not None and group_id is None:
        try:
            target_uid = int(recipient_id)
        except (TypeError, ValueError):
            return
        if target_uid > 0 and target_uid != user_id:
            push_event(
                target_uid,
                "typing",
                {
                    "user_id": user_id,
                    "recipient_id": target_uid,
                    "group_id": None,
                    "sender_name": sender_name,
                    "is_typing": is_typing,
                },
            )
    elif group_id is not None and recipient_id is None:
        try:
            gid = int(group_id)
        except (TypeError, ValueError):
            return
        if gid <= 0:
            return
        get_members = getattr(model, "get_group_member_ids", None)
        if callable(get_members):
            try:
                members = get_members(gid)
            except Exception:
                members = []
            if user_id in members:
                for mid in members:
                    if mid != user_id:
                        push_event(
                            mid,
                            "typing",
                            {
                                "user_id": user_id,
                                "recipient_id": None,
                                "group_id": gid,
                                "sender_name": sender_name,
                                "is_typing": is_typing,
                            },
                        )


def handle_realtime_message(user_id: int, data: object) -> dict | None:
    """Xử lý gói tin gửi qua kênh TCP Realtime (`chat_message` hoặc `typing`)."""
    if not isinstance(data, dict):
        raise AppError(400, "Kênh TCP Realtime chỉ nhận dữ liệu JSON hợp lệ.")
    event_name = data.get("event")
    if event_name == "typing":
        _handle_typing_event(user_id, data.get("payload", {}))
        return None
    if event_name != "chat_message":
        raise AppError(400, "Kênh TCP Realtime chỉ nhận sự kiện chat_message hoặc typing.")
    raw_payload = data.get("payload", data)
    if not isinstance(raw_payload, dict):
        raise AppError(422, "Dữ liệu tin nhắn không hợp lệ.")
    message, recipients = _database_call(_create_message, user_id, raw_payload)
    _deliver_message(message, recipients, user_id)
    return message


def handle_command(action: str, payload: dict[str, Any], token: str = "") -> tuple[int, dict[str, Any]]:
    act = action.upper()

    if act == "STATUS":
        return 200, {"ok": True, **model.get_module_health(), "actions": ACTIONS}

    user = verify_token(token)
    uid = _user_id(user)

    if act == "CHAT_HISTORY":
        recipient_id = opt_int(payload, "recipient_id", min_val=1)
        group_id = opt_int(payload, "group_id", min_val=1)
        limit = opt_int(payload, "limit", default=50, min_val=1, max_val=100) or 50
        before_id = opt_int(payload, "before_id", min_val=1)
        try:
            messages = _database_call(model.get_chat_history, uid, recipient_id, group_id, limit, before_id)
        except PermissionError as exc:
            raise AppError(403, str(exc)) from exc
        except LookupError as exc:
            raise AppError(404, str(exc)) from exc
        except ValueError as exc:
            raise AppError(422, str(exc)) from exc
        return 200, {"items": messages}

    if act == "CHAT_SEND":
        message, recipients = _database_call(_create_message, uid, payload)
        _deliver_message(message, recipients, uid)
        return 200, {"message": message}

    if act == "NOTIF_LIST":
        unread_only = bool(opt_bool(payload, "unread_only", default=False))
        limit = opt_int(payload, "limit", default=50, min_val=1, max_val=100) or 50
        offset = opt_int(payload, "offset", default=0, min_val=0) or 0
        items = _database_call(model.list_notifications, uid, unread_only, limit, offset)
        return 200, {"items": items, "limit": limit, "offset": offset}

    if act == "NOTIF_READ":
        notification_id = req_int(payload, "notification_id", min_val=1)
        notification = _database_call(model.mark_notification_read, uid, notification_id)
        if notification is None:
            raise AppError(404, "Không tìm thấy thông báo của tài khoản.")
        return 200, {"notification": notification}

    raise AppError(404, f"Không tìm thấy lệnh M09.{act}.")
