"""Client TCP Thuần cho StudentLife (Standalone TCP Socket — chuẩn Slide Chap 04).

5 bước chuẩn phía Client TCP (`socket.AF_INET`, `socket.SOCK_STREAM`):
  1. Mở Socket TCP và kết nối tới `(host, port)` qua `connect()`.
  2. Lấy kênh truyền đọc/ghi gắn với Socket.
  3. Đóng gói dữ liệu theo Giao thức gói tin chuỗi (`KIND_STR`) hoặc gói tin tệp (`KIND_FILE`).
  4. Trao đổi dữ liệu hai chiều với Server (`sendall()` / `recv()`).
  5. Đóng Socket (`close()`).

KHÔNG sử dụng HTTP, HTTPS, `urllib`, `http.client` hay WebSocket.
"""
from __future__ import annotations

from pathlib import Path
import socket
import threading
import time
from typing import Any

from src.Shared.tcp_protocol import (
    TCPProtocolError,
    parse_server_addr,
    recv_file_stream_to_path,
    recv_packet_header,
    send_file_packet_from_bytes,
    send_file_packet_from_path,
    send_str_packet,
)

_RETRY_BACKOFF_SECONDS = (0.5, 1.2)


class TCPClient:
    """Lớp Client TCP cơ bản tương ứng trực tiếp `java.net.Socket` trong Slide Chap 04."""

    def __init__(self, host: str, port: int, timeout: float = 18.0) -> None:
        self.host = host
        self.port = int(port)
        self.timeout = float(timeout)
        self._sock: socket.socket | None = None

    def connect(self) -> "TCPClient":
        if self._sock is not None:
            return self
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        except OSError:
            pass
        sock.settimeout(self.timeout)
        try:
            sock.connect((self.host, self.port))
        except OSError:
            sock.close()
            raise
        self._sock = sock
        return self

    def send_and_recv_str(self, packet: dict[str, Any]) -> dict[str, Any]:
        if self._sock is None:
            raise ConnectionError("Socket TCP chưa được kết nối.")
        send_str_packet(self._sock, packet)
        kind, reply, _ = recv_packet_header(self._sock)
        if kind is None or reply is None:
            raise ConnectionError("TCP Server đã đóng kết nối trước khi trả kết quả.")
        if kind != "STR":
            raise TCPProtocolError(f"Kỳ vọng gói tin chuỗi phản hồi, nhận được loại {kind}.")
        return reply

    def echo(self, text: str) -> str:
        """Gửi gói tin chuỗi Echo qua TCP Socket và nhận chuỗi phản hồi (Slide 13)."""
        reply = self.send_and_recv_str({"packet_type": "ECHO", "data": text})
        return str(reply.get("data") or "")

    def close(self) -> None:
        sock = self._sock
        self._sock = None
        if sock is not None:
            try:
                sock.close()
            except OSError:
                pass

    def __enter__(self) -> "TCPClient":
        return self.connect()

    def __exit__(self, *_args) -> bool:
        self.close()
        return False


def tcp_send_command(
    server_addr: str,
    module: str,
    action: str,
    payload: dict[str, Any] | None = None,
    *,
    token: str = "",
    timeout: float = 18.0,
    retries: int = 0,
) -> tuple[int, dict[str, Any]]:
    """Gửi 1 gói tin lệnh chuỗi (`CMD`) lên TCP Server và nhận `(code, data_dict)`."""
    host, port = parse_server_addr(server_addr)
    packet: dict[str, Any] = {
        "packet_type": "CMD",
        "module": module.upper(),
        "action": action.upper(),
        "payload": payload if payload is not None else {},
    }
    if token:
        packet["token"] = token.strip()

    max_retries = max(0, int(retries))
    last_exc: Exception | None = None
    for attempt in range(max_retries + 1):
        try:
            with TCPClient(host, port, timeout=timeout) as cli:
                reply = cli.send_and_recv_str(packet)
            code = int(reply.get("code", 200 if reply.get("ok") else 500))
            data = reply.get("data")
            if not isinstance(data, dict):
                data = {"detail": str(reply.get("error") or "")} if not reply.get("ok") else {}
            if not reply.get("ok") and "detail" not in data:
                data["detail"] = str(reply.get("error") or f"Lỗi xử lý TCP (mã {code}).")
            return code, data
        except (OSError, TCPProtocolError) as exc:
            last_exc = exc
            if attempt < max_retries:
                time.sleep(_RETRY_BACKOFF_SECONDS[min(attempt, len(_RETRY_BACKOFF_SECONDS) - 1)])
                continue
            raise ConnectionError(f"Không thể kết nối TCP Server {host}:{port}: {exc}") from exc

    raise ConnectionError(f"Không thể kết nối TCP Server {host}:{port}: {last_exc}")


def tcp_upload_file(
    server_addr: str,
    module: str,
    action: str,
    meta: dict[str, Any],
    file_path: Path | str | None = None,
    *,
    raw_bytes: bytes | None = None,
    filename: str = "",
    token: str = "",
    timeout: float = 60.0,
) -> tuple[int, dict[str, Any]]:
    """Truyền gói tin Tệp tin Nhị phân (`KIND_FILE`) từ Client lên TCP Server và nhận kết quả."""
    host, port = parse_server_addr(server_addr)
    packet_meta: dict[str, Any] = {
        "packet_type": "FILE",
        "module": module.upper(),
        "action": action.upper(),
        "filename": filename or (Path(file_path).name if file_path else "upload.bin"),
        "payload": dict(meta or {}),
    }
    if token:
        packet_meta["token"] = token.strip()

    try:
        with TCPClient(host, port, timeout=timeout) as cli:
            assert cli._sock is not None
            if raw_bytes is not None:
                send_file_packet_from_bytes(cli._sock, packet_meta, raw_bytes)
            elif file_path is not None:
                send_file_packet_from_path(cli._sock, packet_meta, file_path)
            else:
                raise ValueError("Cần truyền file_path hoặc raw_bytes để gửi gói tin tệp.")

            kind, reply, _ = recv_packet_header(cli._sock)
            if kind is None or reply is None:
                raise ConnectionError("TCP Server đã đóng kết nối trước khi xác nhận lưu tệp.")
            code = int(reply.get("code", 200 if reply.get("ok") else 500))
            data = reply.get("data") if isinstance(reply.get("data"), dict) else {}
            if not reply.get("ok") and "detail" not in data:
                data["detail"] = str(reply.get("error") or f"Lỗi tải lên tệp (mã {code}).")
            return code, data
    except (OSError, TCPProtocolError) as exc:
        raise ConnectionError(f"Lỗi truyền tệp qua TCP tới {host}:{port}: {exc}") from exc


def tcp_download_file(
    server_addr: str,
    module: str,
    action: str,
    payload: dict[str, Any],
    save_path: Path | str,
    *,
    token: str = "",
    timeout: float = 60.0,
) -> tuple[int, dict[str, Any]]:
    """Yêu cầu và nhận gói tin Tệp tin Nhị phân (`KIND_FILE`) trực tiếp từ TCP Server lưu ra ổ đĩa."""
    host, port = parse_server_addr(server_addr)
    req: dict[str, Any] = {
        "packet_type": "CMD",
        "module": module.upper(),
        "action": action.upper(),
        "payload": dict(payload or {}),
    }
    if token:
        req["token"] = token.strip()

    try:
        with TCPClient(host, port, timeout=timeout) as cli:
            assert cli._sock is not None
            send_str_packet(cli._sock, req)
            kind, meta, _ = recv_packet_header(cli._sock)
            if kind is None or meta is None:
                raise ConnectionError("TCP Server đã đóng kết nối trước khi gửi tệp.")
            if kind == "STR":
                code = int(meta.get("code", 400))
                data = meta.get("data") if isinstance(meta.get("data"), dict) else {}
                if "detail" not in data:
                    data["detail"] = str(meta.get("error") or f"Không tải được tệp (mã {code}).")
                return code, data

            file_size = int(meta.get("file_size", 0))
            written = recv_file_stream_to_path(cli._sock, file_size, save_path)
            return 200, {
                "ok": True,
                "filename": meta.get("filename", ""),
                "file_size": written,
                "download_count": meta.get("download_count"),
            }
    except (OSError, TCPProtocolError) as exc:
        raise ConnectionError(f"Lỗi tải tệp qua TCP từ {host}:{port}: {exc}") from exc


class TCPRealtimeStream:
    """Kênh TCP Socket bền vững hai chiều phục vụ Chat, Typing, Presence & Thông báo Realtime (M09)."""

    def __init__(self, server_addr: str, token: str, timeout: float = 18.0) -> None:
        host, port = parse_server_addr(server_addr)
        self.host = host
        self.port = port
        self.token = token.strip()
        self.timeout = float(timeout)
        self._sock: socket.socket | None = None
        self._send_lock = threading.Lock()

    def connect(self) -> "TCPRealtimeStream":
        if self._sock is not None:
            return self
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        except OSError:
            pass
        sock.settimeout(self.timeout)
        try:
            sock.connect((self.host, self.port))
            send_str_packet(sock, {"packet_type": "STREAM_AUTH", "token": self.token})
        except OSError:
            sock.close()
            raise
        self._sock = sock
        return self

    def send_event_packet(self, data: dict[str, Any]) -> None:
        if self._sock is None:
            raise ConnectionError("Kênh TCP Realtime chưa kết nối.")
        with self._send_lock:
            send_str_packet(self._sock, {"packet_type": "STREAM_DATA", "data": data})

    def send_ping(self) -> None:
        if self._sock is None:
            return
        with self._send_lock:
            send_str_packet(self._sock, {"packet_type": "PING", "ts": time.time()})

    def recv_event(self, timeout: float = 0.25) -> dict[str, Any] | None:
        if self._sock is None:
            raise ConnectionError("Kênh TCP Realtime đã đóng.")
        self._sock.settimeout(timeout)
        try:
            kind, frame, _ = recv_packet_header(self._sock)
        except socket.timeout:
            return None
        if kind is None or frame is None:
            raise ConnectionError("TCP Server đã đóng kênh Realtime.")
        ptype = str(frame.get("packet_type") or "").upper()
        if ptype == "PONG":
            return None
        if ptype == "EVENT":
            return {"event": frame.get("event"), "payload": frame.get("payload", {})}
        return frame

    def close(self) -> None:
        sock = self._sock
        self._sock = None
        if sock is not None:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                sock.close()
            except OSError:
                pass

    def __enter__(self) -> "TCPRealtimeStream":
        return self.connect()

    def __exit__(self, *_args) -> bool:
        self.close()
        return False
