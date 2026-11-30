"""Shared HTTP JSON client helper used by Tkinter module views (M08, M09)."""
from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Any


class ApiError(Exception):
    """Raised when an HTTP or network error occurs calling the backend API."""

    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


def path_segment(value: Any) -> str:
    """Safely URL-encode a single path parameter."""
    return urllib.parse.quote(str(value).strip(), safe="")


def query_path(base_path: str, **params: Any) -> str:
    """Build a relative URL path with non-None query parameters."""
    filtered = {k: v for k, v in params.items() if v is not None and v != ""}
    if not filtered:
        return base_path
    return f"{base_path}?{urllib.parse.urlencode(filtered)}"


def _format_error_detail(raw_detail: Any, fallback: str) -> str:
    if isinstance(raw_detail, str) and raw_detail.strip():
        return raw_detail.strip()
    if isinstance(raw_detail, list):
        parts: list[str] = []
        for item in raw_detail:
            if isinstance(item, dict):
                loc = ".".join(str(part) for part in item.get("loc", []) if part != "body")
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


def request_json(
    server_url: str,
    method: str,
    path: str,
    token: str = "",
    payload: dict[str, Any] | None = None,
    timeout: int = 12,
) -> Any:
    """Perform an HTTP JSON request and return the parsed JSON body."""
    base = (server_url or "").strip().rstrip("/")
    if not base:
        raise ApiError("Cần nhập địa chỉ Server hợp lệ.")
    rel = path if path.startswith("/") else f"/{path}"
    url = f"{base}{rel}"

    headers: dict[str, str] = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"

    data: bytes | None = None
    if payload is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(payload).encode("utf-8")

    req = urllib.request.Request(url, data=data, headers=headers, method=method.upper())
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as exc:
        detail = f"HTTP {exc.code}"
        try:
            body = json.loads(exc.read().decode("utf-8"))
            if isinstance(body, dict) and "detail" in body:
                detail = _format_error_detail(body["detail"], detail)
        except Exception:
            pass
        raise ApiError(detail, status_code=exc.code) from exc
    except urllib.error.URLError as exc:
        raise ApiError(f"Lỗi kết nối tới server: {exc.reason}") from exc
    except Exception as exc:
        raise ApiError(f"Lỗi yêu cầu mạng: {exc}") from exc
