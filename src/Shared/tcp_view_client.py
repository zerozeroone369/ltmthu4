"""Bộ trợ giúp gửi gói tin lệnh TCP thuần & chạy bất đồng bộ cho toàn bộ giao diện Tkinter.

Hoàn toàn sử dụng TCP Socket (`AF_INET, SOCK_STREAM`) thông qua `tcp_send_command`.
Tuyệt đối không dùng HTTP, HTTPS, REST API hay WebSocket.
"""
from __future__ import annotations

import threading
import tkinter as tk
from typing import Any

from src.Shared.tcp_client import tcp_send_command
from src.Shared.tcp_protocol import parse_server_addr


class TCPClientError(Exception):
    """Lỗi nghiệp vụ hoặc lỗi kết nối Socket TCP trả về từ Máy chủ."""

    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


def format_error_detail(raw_detail: object, fallback: str) -> str:
    """Chuẩn hóa thông báo lỗi trả về từ Máy chủ TCP thành chuỗi gọn gàng."""
    if isinstance(raw_detail, str) and raw_detail.strip():
        return raw_detail.strip()
    if isinstance(raw_detail, list):
        parts: list[str] = []
        for item in raw_detail:
            if isinstance(item, dict):
                loc = ".".join(str(p) for p in item.get("loc", []) if p not in {"body", "query", "path"})
                msg = str(item.get("msg") or "").strip()
                if loc and msg:
                    parts.append(f"{loc}: {msg}")
                elif msg:
                    parts.append(msg)
            elif item is not None:
                parts.append(str(item))
        if parts:
            return "; ".join(parts)
    if raw_detail is not None and str(raw_detail).strip():
        return str(raw_detail).strip()
    return fallback


def tcp_command(
    server_addr: str,
    module: str,
    action: str,
    payload: dict[str, Any] | None = None,
    *,
    token: str = "",
    timeout: float = 18.0,
    retries: int = 0,
) -> tuple[int, dict[str, Any]]:
    """Gửi trực tiếp 1 gói tin chuỗi `(module, action, payload)` qua TCP Socket, trả về `(code, data)`."""
    addr = (server_addr or "").strip()
    if not addr:
        return 0, {"detail": "Cần nhập địa chỉ Máy chủ TCP hợp lệ (vd: 127.0.0.1:9000)."}
    try:
        parse_server_addr(addr)
        status, data = tcp_send_command(
            addr,
            module,
            action,
            payload,
            token=token,
            timeout=float(timeout),
            retries=max(0, int(retries)),
        )
    except (OSError, ValueError) as exc:
        return 0, {"detail": f"Không thể kết nối Máy chủ TCP: {exc}"}

    if status >= 400 and isinstance(data, dict) and "detail" in data:
        data["detail"] = format_error_detail(data["detail"], f"Lỗi máy chủ TCP (mã {status}).")
    return status, data


def tcp_request(
    server_addr: str,
    module: str,
    action: str,
    *,
    token: str = "",
    payload: dict[str, Any] | None = None,
    timeout: float = 18.0,
    retries: int = 0,
) -> Any:
    """Gửi gói tin chuỗi TCP và ném `TCPClientError` nếu máy chủ trả mã lỗi hoặc mất kết nối."""
    addr = (server_addr or "").strip()
    if not addr:
        raise TCPClientError("Cần nhập địa chỉ Máy chủ TCP hợp lệ (vd: 127.0.0.1:9000).")
    try:
        parse_server_addr(addr)
        status, parsed = tcp_send_command(
            addr,
            module,
            action,
            payload,
            token=token,
            timeout=float(timeout),
            retries=max(0, int(retries)),
        )
    except (OSError, ValueError) as exc:
        raise TCPClientError(f"Lỗi kết nối TCP tới máy chủ: {exc}") from exc

    if status >= 400:
        detail = format_error_detail(
            parsed.get("detail") if isinstance(parsed, dict) else None,
            f"Lỗi xử lý TCP (mã {status})",
        )
        raise TCPClientError(detail, status_code=status)
    return parsed


def run_async_tk(widget: tk.Misc, fn, on_done) -> None:
    """Chạy tác vụ TCP Socket trên luồng nền để không làm đơ giao diện Tkinter."""

    def worker() -> None:
        try:
            result = fn()
        except (OSError, ValueError) as exc:
            result = (0, {"detail": f"Không thể kết nối Máy chủ TCP: {exc}"})

        def finish() -> None:
            try:
                if widget.winfo_exists():
                    on_done(result)
            except (tk.TclError, RuntimeError):
                pass

        try:
            if widget.winfo_exists():
                widget.after(0, finish)
        except (tk.TclError, RuntimeError):
            pass

    threading.Thread(target=worker, daemon=True).start()
