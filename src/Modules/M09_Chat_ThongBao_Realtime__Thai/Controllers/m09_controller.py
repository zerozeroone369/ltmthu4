"""FastAPI routes and WebSocket message handlers for M09."""
from __future__ import annotations

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, ConfigDict, Field

from src.Modules.M09_Chat_ThongBao_Realtime__Thai.Models import m09_model as model
from src.Shared.middlewares.auth_middleware import verify_token
from src.Shared.middlewares.realtime_helper import send_notification as push_event

router = APIRouter(prefix="/api/m09", tags=["M9 - Thái"])


class ChatSendRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    recipient_id: int | None = Field(default=None, gt=0)
    group_id: int | None = Field(default=None, gt=0)
    content: str = Field(min_length=1, max_length=5000)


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


def _validate_chat_request(payload: ChatSendRequest) -> None:
    if (payload.recipient_id is None) == (payload.group_id is None):
        raise HTTPException(
            status_code=422,
            detail="Tin nhắn phải có đúng một recipient_id hoặc group_id.",
        )
    if not payload.content.strip():
        raise HTTPException(status_code=422, detail="Nội dung tin nhắn không được để trống.")


def _create_message(user_id: int, payload: ChatSendRequest):
    _validate_chat_request(payload)
    try:
        return model.create_message(
            user_id,
            payload.content,
            recipient_id=payload.recipient_id,
            group_id=payload.group_id,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


async def _deliver_message(message: dict, member_ids: list[int], sender_id: int) -> None:
    for recipient_id in member_ids:
        if recipient_id != sender_id:
            await push_event(recipient_id, "chat_message", message)


async def send_notification(
    recipient_id: int,
    actor_id: int | None,
    notification_type: str,
    content: str,
    link: str | None = None,
) -> dict | None:
    """Persist a notification before pushing it, so offline users can retrieve it later."""
    if not notification_type.strip() or len(notification_type) > 30:
        raise ValueError("Loại thông báo phải có từ 1 đến 30 ký tự.")
    if not content.strip() or len(content) > 500:
        raise ValueError("Nội dung thông báo phải có từ 1 đến 500 ký tự.")
    if link is not None and len(link) > 255:
        raise ValueError("Liên kết thông báo không được vượt quá 255 ký tự.")
    notification = await run_in_threadpool(
        _database_call,
        model.create_notification,
        recipient_id,
        actor_id,
        notification_type,
        content,
        link,
    )
    if notification is not None:
        await push_event(recipient_id, "notification", notification)
    return notification


create_and_send_notification = send_notification


@router.get("/status")
def module_status():
    return {
        "ok": True,
        **model.get_module_health(),
        "endpoints": [
            "GET /api/m09/chat/history",
            "POST /api/m09/chat/send",
            "GET /api/m09/notifications",
            "PUT /api/m09/notifications/{notification_id}/read",
            "WS /ws (authenticated chat_message and notification events)",
        ],
    }


@router.get("/chat/history")
def chat_history(
    recipient_id: int | None = Query(default=None, gt=0),
    group_id: int | None = Query(default=None, gt=0),
    limit: int = Query(default=50, ge=1, le=100),
    before_id: int | None = Query(default=None, gt=0),
    user: dict = Depends(verify_token),
):
    try:
        messages = _database_call(
            model.get_chat_history,
            _user_id(user),
            recipient_id,
            group_id,
            limit,
            before_id,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"items": messages}


@router.post("/chat/send")
async def send_chat_message(payload: ChatSendRequest, user: dict = Depends(verify_token)):
    sender_id = _user_id(user)
    message, recipients = await run_in_threadpool(
        _database_call,
        _create_message,
        sender_id,
        payload,
    )
    await _deliver_message(message, recipients, sender_id)
    return {"message": message}


@router.get("/notifications")
def get_notifications(
    unread_only: bool = False,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user: dict = Depends(verify_token),
):
    items = _database_call(
        model.list_notifications,
        _user_id(user),
        unread_only,
        limit,
        offset,
    )
    return {"items": items, "limit": limit, "offset": offset}


@router.put("/notifications/{notification_id}/read")
def read_notification(
    notification_id: int,
    user: dict = Depends(verify_token),
):
    notification = _database_call(
        model.mark_notification_read,
        _user_id(user),
        notification_id,
    )
    if notification is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy thông báo của tài khoản.")
    return {"notification": notification}


async def handle_websocket_message(user_id: int, data: object) -> dict:
    if not isinstance(data, dict) or data.get("event") != "chat_message":
        raise HTTPException(status_code=400, detail="WebSocket chỉ nhận event chat_message.")
    try:
        payload = ChatSendRequest.model_validate(data.get("payload", data))
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=422, detail="Dữ liệu tin nhắn không hợp lệ.") from exc
    message, recipients = await run_in_threadpool(_create_message, user_id, payload)
    await _deliver_message(message, recipients, user_id)
    return message
