"""Trình chạy kiểm thử Standalone TCP thật (`StudentLifeTCPServer` + `TCPClient` thuần Socket).

Không sử dụng FastAPI, TestClient hay Uvicorn. Mỗi test khởi chạy một TCP ServerSocket thật
trên cổng loopback tạm (`127.0.0.1:0`) và gửi/nhận gói tin Chuỗi (`KIND_STR`), gói tin Tệp (`KIND_FILE`)
và kênh Realtime (`TCPRealtimeStream`) thật trên `AF_INET, SOCK_STREAM`.
"""
from __future__ import annotations

import json
import tempfile
from pathlib import Path
from typing import Any

from src.Shared.tcp_client import (
    TCPClient,
    TCPRealtimeStream,
    tcp_download_file,
    tcp_send_command,
    tcp_upload_file,
)
from src.Shared.tcp_commands import resolve_tcp_command
from src.Shared.tcp_server import StudentLifeTCPServer


def _percent_encode(text: str) -> str:
    safe = set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_.~")
    return "".join(chr(b) if chr(b) in safe else f"%{b:02X}" for b in text.encode("utf-8"))


def encode_query(params: dict[str, Any]) -> str:
    filtered = [(k, v) for k, v in (params or {}).items() if v is not None and v != ""]
    return "&".join(f"{k}={_percent_encode(str(v))}" for k, v in filtered)


class TCPTestResponse:
    def __init__(
        self,
        status_code: int,
        data: dict[str, Any] | None = None,
        *,
        content: bytes = b"",
        headers: dict[str, str] | None = None,
    ) -> None:
        self.status_code = int(status_code)
        self._data = data if isinstance(data, dict) else {}
        self.content = content
        self.headers = dict(headers or {})
        self.text = (
            content.decode("utf-8", errors="replace")
            if content
            else json.dumps(self._data, ensure_ascii=False, default=str)
        )

    def json(self) -> dict[str, Any]:
        return self._data


class TCPTestClient:
    """Context manager chạy `StudentLifeTCPServer` thật và cung cấp phương thức gửi gói tin TCP."""

    def __init__(self, *, serve_mode: str = "parallel", default_token: str = "") -> None:
        self.server = StudentLifeTCPServer(
            host="127.0.0.1",
            port=0,
            serve_mode=serve_mode,
            bootstrap_admin=False,
        )
        self.default_token = default_token

    def start(self) -> "TCPTestClient":
        self.server.start()
        return self

    def stop(self) -> None:
        self.server.stop()

    def __enter__(self) -> "TCPTestClient":
        return self.start()

    def __exit__(self, *_args) -> bool:
        self.stop()
        return False

    @property
    def port(self) -> int:
        return self.server.bound_port

    @property
    def addr(self) -> str:
        return f"127.0.0.1:{self.port}"

    def _extract_token(self, headers: dict[str, str] | None) -> str:
        if headers:
            for k, v in headers.items():
                if k.lower() == "authorization":
                    val = str(v).strip()
                    if val[:7].lower() == "bearer ":
                        return val[7:].strip()
                    return val
        return self.default_token

    def echo(self, text: str) -> str:
        with TCPClient("127.0.0.1", self.port, timeout=5.0) as cli:
            return cli.echo(text)

    def cmd(
        self,
        module: str,
        action: str,
        payload: dict[str, Any] | None = None,
        *,
        token: str = "",
    ) -> TCPTestResponse:
        tok = token or self.default_token
        code, data = tcp_send_command(self.addr, module, action, payload or {}, token=tok, timeout=15.0)
        return TCPTestResponse(code, data)

    def upload(
        self,
        module: str,
        action: str,
        meta: dict[str, Any],
        raw_bytes: bytes,
        filename: str,
        *,
        token: str = "",
    ) -> TCPTestResponse:
        tok = token or self.default_token
        code, data = tcp_upload_file(
            self.addr,
            module,
            action,
            meta=meta,
            raw_bytes=raw_bytes,
            filename=filename,
            token=tok,
            timeout=30.0,
        )
        return TCPTestResponse(code, data)

    def download(
        self,
        module: str,
        action: str,
        payload: dict[str, Any],
        *,
        token: str = "",
    ) -> TCPTestResponse:
        tok = token or self.default_token
        with tempfile.TemporaryDirectory() as td:
            dest = Path(td) / "download.bin"
            code, meta = tcp_download_file(self.addr, module, action, payload, dest, token=tok, timeout=30.0)
            if code != 200:
                return TCPTestResponse(code, meta)
            raw = dest.read_bytes()
            headers = {}
            if meta.get("download_count") is not None:
                headers["X-Download-Count"] = str(meta["download_count"])
            return TCPTestResponse(200, meta, content=raw, headers=headers)

    def open_stream(self, token: str = "") -> TCPRealtimeStream:
        return TCPRealtimeStream(self.addr, token or self.default_token, timeout=10.0).connect()

    def _call(
        self,
        method: str,
        path: str,
        *,
        headers: dict[str, str] | None = None,
        json_body: dict[str, Any] | None = None,
        data: dict[str, Any] | None = None,
        files: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
    ) -> TCPTestResponse:
        tok = self._extract_token(headers)
        route = path
        if params:
            qs = encode_query(params)
            if qs:
                sep = "&" if "?" in route else "?"
                route = f"{route}{sep}{qs}"

        # Gói tin Tệp tin (Upload M04)
        if files is not None and path.rstrip("/") == "/api/m04/documents/upload":
            fspec = files["file"]
            fname = str(fspec[0])
            fobj = fspec[1]
            raw_bytes = fobj.read() if hasattr(fobj, "read") else bytes(fobj)
            return self.upload("M04", "DOC_UPLOAD", dict(data or {}), raw_bytes, fname, token=tok)

        # Gói tin Tệp tin (Download M04)
        if method == "GET" and path.rstrip("/").endswith("/download") and path.startswith("/api/m04/documents/"):
            parts = path.strip("/").split("/")
            doc_id = int(parts[3])
            return self.download("M04", "DOC_DOWNLOAD", {"document_id": doc_id}, token=tok)

        module, action, merged = resolve_tcp_command(method, route, json_body)
        return self.cmd(module, action, merged, token=tok)

    def get(self, path: str, *, headers: dict[str, str] | None = None, params: dict[str, Any] | None = None) -> TCPTestResponse:
        return self._call("GET", path, headers=headers, params=params)

    def post(
        self,
        path: str,
        *,
        headers: dict[str, str] | None = None,
        json: dict[str, Any] | None = None,
        data: dict[str, Any] | None = None,
        files: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
    ) -> TCPTestResponse:
        return self._call("POST", path, headers=headers, json_body=json, data=data, files=files, params=params)

    def put(
        self,
        path: str,
        *,
        headers: dict[str, str] | None = None,
        json: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
    ) -> TCPTestResponse:
        return self._call("PUT", path, headers=headers, json_body=json, params=params)

    def delete(
        self,
        path: str,
        *,
        headers: dict[str, str] | None = None,
        params: dict[str, Any] | None = None,
    ) -> TCPTestResponse:
        return self._call("DELETE", path, headers=headers, params=params)
