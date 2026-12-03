"""Giao thức Đóng Khung Gói Tin TCP Thuần (Standalone TCP Binary & String Framing Protocol).

Tuân thủ tuyệt đối nguyên lý ứng dụng Client–Server Standalone trên TCP (`socket.AF_INET`, `socket.SOCK_STREAM`):
- KHÔNG sử dụng HTTP, HTTPS, REST API hay WebSocket.
- Hỗ trợ đúng 2 loại gói tin trên dòng byte TCP:
    1. Gói tin Chuỗi (`KIND_STR = b'S'`):
         [1 byte 'S'] + [4 byte độ dài JSON '!I'] + [Payload chuỗi JSON UTF-8]
         Dùng cho các gói lệnh (`CMD`), kết quả (`RES`), sự kiện thời gian thực (`EVENT`) và Echo (`ECHO`).
    2. Gói tin Tệp tin Nhị phân (`KIND_FILE = b'F'`):
         [1 byte 'F'] + [4 byte độ dài Metadata JSON '!I'] + [Metadata JSON chứa "file_size"]
         + [Đúng `file_size` byte dữ liệu nhị phân gốc của tệp truyền theo từng chunk 64 KB]
         Dùng cho tải lên và tải xuống tài liệu học tập (M04) trực tiếp trên TCP Socket.
"""
from __future__ import annotations

import json
from pathlib import Path
import socket
import struct
from typing import Any

DEFAULT_TCP_HOST = "127.0.0.1"
DEFAULT_TCP_PORT = 9000
DEFAULT_SERVER_ADDR = f"{DEFAULT_TCP_HOST}:{DEFAULT_TCP_PORT}"

KIND_STR = b"S"   # Gói tin chuỗi (lệnh / phản hồi / chat / thông báo)
KIND_FILE = b"F"  # Gói tin tệp tin (metadata + luồng byte nhị phân gốc)

HEADER_FORMAT = "!cI"  # 1 byte loại gói tin + 4 byte độ dài big-endian unsigned int
HEADER_SIZE = struct.calcsize(HEADER_FORMAT)  # 5 bytes
MAX_STR_BYTES = 8 * 1024 * 1024      # 8 MB tối đa cho 1 gói chuỗi JSON
MAX_FILE_BYTES = 20 * 1024 * 1024    # 20 MB tối đa cho 1 gói tệp tin (NFR-05)
CHUNK_SIZE = 65536                   # 64 KB mỗi lần đọc/ghi trên TCP Stream


class TCPProtocolError(ConnectionError):
    """Lỗi định dạng hoặc giới hạn khung gói tin trên kênh TCP."""


def parse_server_addr(raw_addr: str | None) -> tuple[str, int]:
    """Phân tích địa chỉ máy chủ TCP dạng `IP:Port` (vd: `127.0.0.1:9000`, `192.168.1.15:9000`).

    Chấp nhận thêm tiền tố tùy chọn `tcp://IP:Port`, nhưng từ chối rõ ràng giao thức Web (`http://`/`https://`).
    """
    text = (raw_addr or "").strip()
    if not text:
        return DEFAULT_TCP_HOST, DEFAULT_TCP_PORT

    lower = text.lower()
    if lower.startswith(("http://", "https://", "ws://", "wss://")):
        raise ValueError(
            "Ứng dụng Standalone TCP không dùng giao thức Web (HTTP/HTTPS/WS). "
            "Vui lòng nhập địa chỉ IP:Cổng TCP (ví dụ: 127.0.0.1:9000)."
        )
    if lower.startswith("tcp://"):
        text = text[6:]
    text = text.split("/", 1)[0].strip()

    if ":" in text:
        host_part, port_part = text.rsplit(":", 1)
        host = host_part.strip() or DEFAULT_TCP_HOST
        try:
            port = int(port_part.strip())
        except ValueError as exc:
            raise ValueError(f"Số hiệu cổng TCP không hợp lệ: {port_part!r}") from exc
    else:
        host = text or DEFAULT_TCP_HOST
        port = DEFAULT_TCP_PORT

    if not (1 <= port <= 65535):
        raise ValueError(f"Số hiệu cổng TCP phải nằm trong khoảng 1..65535 (nhận: {port}).")
    return host, port


def format_server_addr(host: str, port: int) -> str:
    h = (host or DEFAULT_TCP_HOST).strip()
    if h in {"0.0.0.0", "::", ""}:
        h = "127.0.0.1"
    return f"{h}:{int(port)}"


def detect_lan_ip() -> str:
    """Lấy địa chỉ IPv4 mạng LAN hiện tại của máy chạy Server để trình bày & kết nối liên máy."""
    sock: socket.socket | None = None
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.settimeout(0.5)
        sock.connect(("8.8.8.8", 80))
        ip = sock.getsockname()[0]
        if ip and not ip.startswith("127."):
            return ip
    except OSError:
        pass
    finally:
        if sock is not None:
            try:
                sock.close()
            except OSError:
                pass
    try:
        ip = socket.gethostbyname(socket.gethostname())
        if ip:
            return ip
    except OSError:
        pass
    return "127.0.0.1"


def recv_exact(sock: socket.socket, size: int) -> bytes | None:
    """Đọc chính xác `size` byte từ TCP InputStream (`sock.recv`).

    Trả về `None` nếu đầu kia đóng socket sạch trước khi gửi byte nào.
    Ném `ConnectionError` nếu kết nối bị ngắt giữa chừng khi đang nhận dở khung dữ liệu.
    """
    if size <= 0:
        return b""
    buf = bytearray()
    while len(buf) < size:
        chunk = sock.recv(min(size - len(buf), CHUNK_SIZE))
        if not chunk:
            if not buf:
                return None
            raise ConnectionError(f"Kết nối TCP bị ngắt giữa chừng ({len(buf)}/{size} bytes).")
        buf.extend(chunk)
    return bytes(buf)


def send_str_packet(sock: socket.socket, data: dict[str, Any]) -> int:
    """Đóng gói và gửi 1 gói tin chuỗi (`KIND_STR = 'S'`) qua TCP OutputStream."""
    payload = json.dumps(data, ensure_ascii=False, default=str).encode("utf-8")
    if len(payload) > MAX_STR_BYTES:
        raise TCPProtocolError(f"Gói tin chuỗi vượt giới hạn ({len(payload)} > {MAX_STR_BYTES} bytes).")
    header = struct.pack(HEADER_FORMAT, KIND_STR, len(payload))
    sock.sendall(header + payload)
    return HEADER_SIZE + len(payload)


def send_file_packet_from_path(sock: socket.socket, meta: dict[str, Any], file_path: Path | str) -> int:
    """Gửi 1 gói tin tệp tin nhị phân (`KIND_FILE = 'F'`) trực tiếp từ ổ đĩa theo từng chunk 64 KB."""
    path = Path(file_path)
    file_size = path.stat().st_size
    if file_size > MAX_FILE_BYTES:
        raise TCPProtocolError(f"Tệp tin vượt giới hạn tối đa 20 MB ({file_size} bytes).")
    meta_out = dict(meta)
    meta_out["file_size"] = int(file_size)
    meta_bytes = json.dumps(meta_out, ensure_ascii=False, default=str).encode("utf-8")
    header = struct.pack(HEADER_FORMAT, KIND_FILE, len(meta_bytes))
    sock.sendall(header + meta_bytes)
    total_sent = HEADER_SIZE + len(meta_bytes)

    with open(path, "rb") as fh:
        remaining = file_size
        while remaining > 0:
            chunk = fh.read(min(CHUNK_SIZE, remaining))
            if not chunk:
                break
            sock.sendall(chunk)
            total_sent += len(chunk)
            remaining -= len(chunk)
    return total_sent


def send_file_packet_from_bytes(sock: socket.socket, meta: dict[str, Any], raw_bytes: bytes) -> int:
    """Gửi 1 gói tin tệp tin nhị phân (`KIND_FILE = 'F'`) từ bộ nhớ qua TCP Socket."""
    file_size = len(raw_bytes)
    if file_size > MAX_FILE_BYTES:
        raise TCPProtocolError(f"Tệp tin vượt giới hạn tối đa 20 MB ({file_size} bytes).")
    meta_out = dict(meta)
    meta_out["file_size"] = int(file_size)
    meta_bytes = json.dumps(meta_out, ensure_ascii=False, default=str).encode("utf-8")
    header = struct.pack(HEADER_FORMAT, KIND_FILE, len(meta_bytes))
    sock.sendall(header + meta_bytes)
    if raw_bytes:
        sock.sendall(raw_bytes)
    return HEADER_SIZE + len(meta_bytes) + file_size


def recv_packet_header(sock: socket.socket) -> tuple[str | None, dict[str, Any] | None, int]:
    """Đọc phần đầu của 1 gói tin từ TCP InputStream.

    Trả về:
      - `(None, None, 0)` nếu đầu kia đã đóng kết nối sạch.
      - `("STR", data_dict, total_bytes)` nếu là gói tin chuỗi (`KIND_STR`).
      - `("FILE", meta_dict, header_bytes)` nếu là gói tin tệp tin (`KIND_FILE`); người gọi cần đọc tiếp
        đúng `meta_dict["file_size"]` byte bằng `recv_file_stream_to_bytes()` hoặc `recv_file_stream_to_path()`.
    """
    hdr = recv_exact(sock, HEADER_SIZE)
    if hdr is None:
        return None, None, 0
    kind_byte, meta_len = struct.unpack(HEADER_FORMAT, hdr)
    if kind_byte not in {KIND_STR, KIND_FILE}:
        raise TCPProtocolError(f"Loại gói tin TCP không hợp lệ: {kind_byte!r}")
    if meta_len <= 0 or meta_len > MAX_STR_BYTES:
        raise TCPProtocolError(f"Độ dài phần đầu gói tin TCP không hợp lệ: {meta_len} bytes.")

    raw_meta = recv_exact(sock, meta_len)
    if raw_meta is None:
        raise ConnectionError("Kết nối TCP bị đóng ngay sau phần header gói tin.")
    try:
        decoded = json.loads(raw_meta.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise TCPProtocolError(f"Metadata gói tin TCP không hợp lệ: {exc}") from exc
    if not isinstance(decoded, dict):
        raise TCPProtocolError("Nội dung gói tin TCP phải là đối tượng JSON (dict).")

    kind = "FILE" if kind_byte == KIND_FILE else "STR"
    return kind, decoded, HEADER_SIZE + meta_len


def recv_file_stream_to_bytes(sock: socket.socket, file_size: int) -> bytes:
    """Đọc chính xác `file_size` byte nhị phân của gói tin FILE từ TCP Socket vào bộ nhớ."""
    size = int(file_size)
    if size < 0 or size > MAX_FILE_BYTES:
        raise TCPProtocolError(f"Kích thước tệp tin không hợp lệ ({size} bytes, tối đa 20 MB).")
    if size == 0:
        return b""
    data = recv_exact(sock, size)
    if data is None:
        raise ConnectionError("Kết nối TCP đóng trước khi truyền xong nội dung tệp tin.")
    return data


def recv_file_stream_to_path(sock: socket.socket, file_size: int, dest_path: Path | str) -> int:
    """Đọc chính xác `file_size` byte nhị phân từ TCP Socket và ghi thẳng ra tệp theo từng chunk 64 KB."""
    size = int(file_size)
    if size < 0 or size > MAX_FILE_BYTES:
        raise TCPProtocolError(f"Kích thước tệp tin không hợp lệ ({size} bytes, tối đa 20 MB).")
    written = 0
    with open(dest_path, "wb") as fh:
        remaining = size
        while remaining > 0:
            chunk = sock.recv(min(CHUNK_SIZE, remaining))
            if not chunk:
                raise ConnectionError(f"Mất kết nối TCP khi đang nhận tệp ({written}/{size} bytes).")
            fh.write(chunk)
            written += len(chunk)
            remaining -= len(chunk)
    return written
