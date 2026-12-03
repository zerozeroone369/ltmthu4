"""Các hàm kiểm tra dữ liệu đầu vào gói tin TCP thuần Python (không dùng framework Web)."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from src.Shared.errors import AppError


@dataclass
class FileDownloadResult:
    """Kết quả trả về khi lệnh TCP yêu cầu gửi gói tin Tệp tin Nhị phân (KIND_FILE) về Client."""

    file_path: str
    filename: str
    download_count: int = 0


def req_str(
    payload: dict[str, Any],
    key: str,
    *,
    min_len: int = 1,
    max_len: int = 10000,
    label: str | None = None,
) -> str:
    name = label or key
    val = payload.get(key)
    if val is None or not isinstance(val, str):
        raise AppError(422, f"Thiếu trường chuỗi bắt buộc '{name}'.")
    if len(val) < min_len:
        raise AppError(422, f"Trường '{name}' phải có ít nhất {min_len} ký tự.")
    if len(val) > max_len:
        raise AppError(422, f"Trường '{name}' không được vượt quá {max_len} ký tự.")
    return val


def opt_str(
    payload: dict[str, Any],
    key: str,
    *,
    default: str | None = None,
    max_len: int = 10000,
    label: str | None = None,
) -> str | None:
    name = label or key
    if key not in payload or payload.get(key) is None:
        return default
    val = str(payload.get(key))
    if len(val) > max_len:
        raise AppError(422, f"Trường '{name}' không được vượt quá {max_len} ký tự.")
    return val


def req_int(
    payload: dict[str, Any],
    key: str,
    *,
    min_val: int | None = None,
    max_val: int | None = None,
    label: str | None = None,
) -> int:
    name = label or key
    val = payload.get(key)
    if val is None or isinstance(val, bool):
        raise AppError(422, f"Thiếu số nguyên bắt buộc '{name}'.")
    try:
        num = int(val)
    except (TypeError, ValueError) as exc:
        raise AppError(422, f"Trường '{name}' phải là số nguyên hợp lệ.") from exc
    if min_val is not None and num < min_val:
        raise AppError(422, f"Trường '{name}' phải >= {min_val}.")
    if max_val is not None and num > max_val:
        raise AppError(422, f"Trường '{name}' phải <= {max_val}.")
    return num


def opt_int(
    payload: dict[str, Any],
    key: str,
    *,
    default: int | None = None,
    min_val: int | None = None,
    max_val: int | None = None,
    label: str | None = None,
) -> int | None:
    name = label or key
    val = payload.get(key)
    if val is None or val == "":
        return default
    if isinstance(val, bool):
        raise AppError(422, f"Trường '{name}' phải là số nguyên hợp lệ.")
    try:
        num = int(val)
    except (TypeError, ValueError) as exc:
        raise AppError(422, f"Trường '{name}' phải là số nguyên hợp lệ.") from exc
    if min_val is not None and num < min_val:
        raise AppError(422, f"Trường '{name}' phải >= {min_val}.")
    if max_val is not None and num > max_val:
        raise AppError(422, f"Trường '{name}' phải <= {max_val}.")
    return num


def opt_bool(payload: dict[str, Any], key: str, *, default: bool | None = None) -> bool | None:
    val = payload.get(key)
    if val is None or val == "":
        return default
    if isinstance(val, bool):
        return val
    if isinstance(val, str):
        low = val.strip().lower()
        if low in {"true", "1", "yes"}:
            return True
        if low in {"false", "0", "no"}:
            return False
    return bool(val)


def opt_datetime(payload: dict[str, Any], key: str) -> datetime | None:
    val = payload.get(key)
    if val is None or val == "":
        return None
    if isinstance(val, datetime):
        return val
    if isinstance(val, str):
        text = val.strip()
        if not text:
            return None
        try:
            return datetime.fromisoformat(text.replace("Z", "+00:00"))
        except ValueError as exc:
            raise AppError(422, f"Định dạng ngày giờ '{key}' không hợp lệ (ISO-8601).") from exc
    raise AppError(422, f"Định dạng ngày giờ '{key}' không hợp lệ.")
