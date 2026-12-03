"""Máy chủ Standalone TCP đa luồng StudentLife — tuân thủ 100% nguyên lý Client–Server (Chap 04: TCP).

TUYỆT ĐỐI KHÔNG sử dụng HTTP, HTTPS, FastAPI, Uvicorn, WebSocket hay Microservice.
Kiến trúc bám sát 1-1 sơ đồ Slide Chap 04 (Đặng Hùng Vĩ — Đại học Kiến trúc Đà Nẵng):
  - Phần 1 (`StudentLifeTCPServer`):
      B1: Tạo TCP ServerSocket (`socket.AF_INET`, `socket.SOCK_STREAM`), `bind((host, port))`, `listen()`
      B2: Vòng lặp `while self._running`: lắng nghe và tiếp nhận kết nối (`conn, addr = server_socket.accept()`)
      B3: Với chế độ phục vụ song song (`serve_mode="parallel"`, mặc định), tạo luồng riêng
          `RequestProcessing(conn, addr)` và gọi `.start()` để phục vụ nhiều Client cùng lúc;
          hỗ trợ cả chế độ phục vụ tuần tự (`serve_mode="sequential"`) để đối chiếu thực nghiệm.
  - Phần 2 (`RequestProcessing(threading.Thread)`):
      Giữ `self.channel` (socket của kênh ảo nối với Client), nhận gói tin chuỗi (`KIND_STR`) hoặc
      gói tin tệp tin nhị phân (`KIND_FILE`), điều phối trực tiếp tới 10 mô đun MVC (`M01`–`M10`)
      truy vấn PostgreSQL, gửi kết quả (chuỗi hoặc file nhị phân) về Client rồi `close()` khi kết thúc.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
import logging
import socket
import threading
import time
from typing import Any, Callable

from src.Modules.M09_Chat_ThongBao_Realtime__Thai.Controllers.m09_controller import (
    handle_realtime_message,
)
from src.Shared.config.db import check_db_health
from src.Shared.errors import AppError
from src.Shared.middlewares.auth_middleware import decode_and_validate_token
from src.Shared.middlewares.realtime_helper import manager
from src.Shared.tcp_dispatcher import bootstrap_admin_if_configured, dispatch
from src.Shared.tcp_protocol import (
    DEFAULT_TCP_HOST,
    DEFAULT_TCP_PORT,
    TCPProtocolError,
    detect_lan_ip,
    recv_file_stream_to_bytes,
    recv_packet_header,
    send_file_packet_from_path,
    send_str_packet,
)
from src.Shared.validation import FileDownloadResult

logger = logging.getLogger(__name__)


def _fmt_size(n: int) -> str:
    if n < 1024:
        return f"{n} B"
    if n < 1024 * 1024:
        return f"{n / 1024:.1f} KB"
    return f"{n / (1024 * 1024):.2f} MB"


@dataclass
class ClientSessionInfo:
    """Thông tin trực quan của một kênh ảo TCP Client đang được Server phục vụ."""

    conn_id: int
    thread_name: str
    ip: str
    port: int
    channel_type: str = "Lệnh/File"  # "Lệnh/File" | "Realtime"
    user_label: str = "Chưa định danh"
    packets_in: int = 0
    packets_out: int = 0
    bytes_in: int = 0
    bytes_out: int = 0
    connected_at: str = field(default_factory=lambda: datetime.now().strftime("%H:%M:%S"))
    state: str = "Đang phục vụ"

    def to_dict(self) -> dict[str, Any]:
        return {
            "conn_id": self.conn_id,
            "thread_name": self.thread_name,
            "ip": self.ip,
            "port": self.port,
            "address": f"{self.ip}:{self.port}",
            "channel_type": self.channel_type,
            "user_label": self.user_label,
            "packets_in": self.packets_in,
            "packets_out": self.packets_out,
            "bytes_in": self.bytes_in,
            "bytes_out": self.bytes_out,
            "connected_at": self.connected_at,
            "state": self.state,
        }


class _TCPRealtimeChannel:
    """Kênh đẩy gói tin Realtime trực tiếp trên TCP Socket cho `realtime_helper.manager`."""

    def __init__(
        self,
        channel: socket.socket,
        send_lock: threading.Lock,
        on_sent: Callable[[int, str], None] | None = None,
    ) -> None:
        self._channel = channel
        self._send_lock = send_lock
        self._on_sent = on_sent

    def send_event(self, event_type: str, payload: dict[str, Any]) -> None:
        packet = {
            "packet_type": "EVENT",
            "event": event_type,
            "payload": payload,
        }
        with self._send_lock:
            nbytes = send_str_packet(self._channel, packet)
        if callable(self._on_sent):
            self._on_sent(nbytes, event_type)

    def close(self, reason: str = "") -> None:
        try:
            with self._send_lock:
                send_str_packet(
                    self._channel,
                    {"packet_type": "EVENT", "event": "disconnected", "payload": {"reason": reason}},
                )
        except OSError:
            pass
        try:
            self._channel.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        try:
            self._channel.close()
        except OSError:
            pass


class RequestProcessing(threading.Thread):
    """Phần 2 (Slide 8–9): Luồng xử lý riêng phục vụ từng Client TCP sau khi `accept()`.

    Giữ `self.channel` (socket của kênh ảo với Client), lặp chờ nhận gói tin chuỗi hoặc gói tin tệp,
    phân tích & xử lý yêu cầu (vào PostgreSQL qua 10 mô đun MVC), tạo gói tin kết quả gửi trả Client
    rồi đóng socket `self.channel.close()` khi kết thúc.
    """

    def __init__(
        self,
        channel: socket.socket,
        client_addr: tuple[str, int],
        *,
        server: "StudentLifeTCPServer",
        conn_id: int,
    ) -> None:
        super().__init__(name=f"RequestProcessing-{conn_id}", daemon=True)
        self.channel = channel
        self.client_addr = client_addr
        self.server = server
        self.conn_id = conn_id
        self._send_lock = threading.Lock()
        self._stop_flag = threading.Event()
        self.info = ClientSessionInfo(
            conn_id=conn_id,
            thread_name=self.name,
            ip=str(client_addr[0]),
            port=int(client_addr[1]),
        )

    def force_close(self) -> None:
        self._stop_flag.set()
        try:
            self.channel.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        try:
            self.channel.close()
        except OSError:
            pass

    def _safe_send_str(self, packet: dict[str, Any]) -> int:
        with self._send_lock:
            nbytes = send_str_packet(self.channel, packet)
        self.server._record_tx(self.conn_id, nbytes)
        return nbytes

    def run(self) -> None:
        self.server._register_worker(self)
        self.server._emit_log(
            "INFO",
            "THREAD",
            f"Tạo luồng {self.name} phục vụ kênh ảo Client {self.info.ip}:{self.info.port}",
        )
        try:
            self.channel.settimeout(60.0)
            while not self._stop_flag.is_set() and self.server.is_running:
                try:
                    kind, packet, hdr_bytes = recv_packet_header(self.channel)
                except socket.timeout:
                    break
                if kind is None or packet is None:
                    break

                if kind == "FILE":
                    self._handle_file_upload_packet(packet, hdr_bytes)
                    break

                self.server._record_rx(self.conn_id, hdr_bytes)
                ptype = str(packet.get("packet_type") or "CMD").strip().upper()

                if ptype == "PING":
                    self._safe_send_str({"packet_type": "PONG", "ts": time.time()})
                    continue

                if ptype == "ECHO":
                    text = str(packet.get("data") or "")
                    self.server._emit_log(
                        "INFO",
                        "PKT-STR",
                        f"Nhận gói chuỗi ECHO từ {self.info.ip}:{self.info.port} ({hdr_bytes} B): '{text[:80]}'",
                    )
                    sent = self._safe_send_str({"packet_type": "ECHO_REPLY", "data": text})
                    self.server._emit_log(
                        "INFO",
                        "PKT-STR",
                        f"Trả gói chuỗi ECHO_REPLY → {self.info.ip}:{self.info.port} ({sent} B)",
                    )
                    continue

                if ptype == "STREAM_AUTH":
                    self._handle_realtime_stream(packet)
                    break

                if ptype == "CMD":
                    self._handle_command_packet(packet, hdr_bytes)
                    if not packet.get("keep_alive", False):
                        break
                    continue

                self._safe_send_str(
                    {
                        "packet_type": "RES",
                        "ok": False,
                        "code": 400,
                        "error": f"Loại gói tin TCP không được hỗ trợ: {ptype}",
                        "data": {"detail": f"Loại gói tin TCP không được hỗ trợ: {ptype}"},
                    }
                )
                break
        except (OSError, TCPProtocolError) as exc:
            if not self._stop_flag.is_set() and self.server.is_running:
                self.server._emit_log(
                    "WARN",
                    "CLOSE",
                    f"Kênh ảo {self.info.ip}:{self.info.port} ({self.name}) gián đoạn: {exc}",
                )
        finally:
            try:
                self.channel.close()
            except OSError:
                pass
            self.server._unregister_worker(self.conn_id)
            self.server._emit_log(
                "INFO",
                "CLOSE",
                f"Đóng socket kênh ảo {self.info.ip}:{self.info.port} ({self.name})",
            )

    def _handle_command_packet(self, packet: dict[str, Any], rx_bytes: int) -> None:
        module = str(packet.get("module") or "").upper()
        action = str(packet.get("action") or "").upper()
        payload = packet.get("payload") if isinstance(packet.get("payload"), dict) else {}
        token = str(packet.get("token") or "").strip()

        self.server._emit_log(
            "INFO",
            "PKT-STR",
            f"Nhận gói chuỗi [CMD] {module}.{action} từ {self.info.ip}:{self.info.port} ({_fmt_size(rx_bytes)})",
        )

        try:
            result = self.server.dispatch_command(
                module=module,
                action=action,
                payload=payload,
                token=token,
            )
        except AppError as exc:
            tx = self._safe_send_str(
                {
                    "packet_type": "RES",
                    "ok": False,
                    "code": exc.status_code,
                    "error": exc.detail,
                    "data": {"detail": exc.detail},
                }
            )
            self.server._emit_log(
                "WARN",
                "PKT-STR",
                f"Trả kết quả [RES] {module}.{action} → LỖI {exc.status_code}: {exc.detail} ({_fmt_size(tx)})",
            )
            return
        except Exception as exc:
            logger.exception("Lỗi xử lý lệnh TCP %s.%s", module, action)
            detail = f"Lỗi xử lý nội bộ trên TCP Server: {exc}"
            tx = self._safe_send_str(
                {
                    "packet_type": "RES",
                    "ok": False,
                    "code": 500,
                    "error": detail,
                    "data": {"detail": detail},
                }
            )
            self.server._emit_log("ERROR", "ERROR", f"{module}.{action} thất bại: {exc} ({_fmt_size(tx)})")
            return

        # Trường hợp trả về GÓI TIN TỆP TIN NHỊ PHÂN (M04.DOC_DOWNLOAD)
        if isinstance(result, FileDownloadResult):
            try:
                with self._send_lock:
                    sent = send_file_packet_from_path(
                        self.channel,
                        {
                            "packet_type": "FILE",
                            "module": module,
                            "action": action,
                            "filename": result.filename,
                            "download_count": result.download_count,
                        },
                        result.file_path,
                    )
                self.server._record_tx(self.conn_id, sent)
                self.server._emit_log(
                    "INFO",
                    "PKT-FILE",
                    f"Gửi gói FILE '{result.filename}' → {self.info.ip}:{self.info.port} ({_fmt_size(sent)}, lượt tải #{result.download_count})",
                )
            except OSError as exc:
                self._safe_send_str(
                    {
                        "packet_type": "RES",
                        "ok": False,
                        "code": 500,
                        "error": f"Không đọc được tệp trên máy chủ: {exc}",
                        "data": {"detail": f"Không đọc được tệp trên máy chủ: {exc}"},
                    }
                )
            return

        code, data = result
        if module == "M01" and action == "AUTH_LOGIN" and isinstance(data, dict):
            user = data.get("user")
            if isinstance(user, dict):
                label = user.get("HoTen") or user.get("Email") or ""
                if label:
                    self.server._set_worker_meta(self.conn_id, user_label=str(label))

        tx = self._safe_send_str(
            {
                "packet_type": "RES",
                "ok": 200 <= int(code) < 300,
                "code": int(code),
                "data": data,
            }
        )
        self.server._emit_log(
            "INFO",
            "PKT-STR",
            f"Trả gói chuỗi [RES] {module}.{action} → OK ({code}, {_fmt_size(tx)}) về {self.info.ip}:{self.info.port}",
        )

    def _handle_file_upload_packet(self, meta: dict[str, Any], hdr_bytes: int) -> None:
        module = str(meta.get("module") or "M04").upper()
        action = str(meta.get("action") or "DOC_UPLOAD").upper()
        filename = str(meta.get("filename") or "upload.bin")
        file_size = int(meta.get("file_size") or 0)
        payload = meta.get("payload") if isinstance(meta.get("payload"), dict) else {}
        token = str(meta.get("token") or "").strip()

        raw_bytes = recv_file_stream_to_bytes(self.channel, file_size)
        total_rx = hdr_bytes + len(raw_bytes)
        self.server._record_rx(self.conn_id, total_rx)
        self.server._emit_log(
            "INFO",
            "PKT-FILE",
            f"Nhận gói FILE '{filename}' ({_fmt_size(len(raw_bytes))}) [{module}.{action}] từ {self.info.ip}:{self.info.port}",
        )

        try:
            result = self.server.dispatch_command(
                module=module,
                action=action,
                payload=payload,
                token=token,
                file_bytes=raw_bytes,
                filename=filename,
            )
            assert not isinstance(result, FileDownloadResult)
            code, data = result
            tx = self._safe_send_str(
                {
                    "packet_type": "RES",
                    "ok": 200 <= int(code) < 300,
                    "code": int(code),
                    "data": data,
                }
            )
            self.server._emit_log(
                "INFO",
                "PKT-FILE",
                f"Đã lưu tệp '{filename}' vào Server & CSDL → trả [RES] OK ({code}, {_fmt_size(tx)})",
            )
        except AppError as exc:
            tx = self._safe_send_str(
                {
                    "packet_type": "RES",
                    "ok": False,
                    "code": exc.status_code,
                    "error": exc.detail,
                    "data": {"detail": exc.detail},
                }
            )
            self.server._emit_log(
                "WARN",
                "PKT-FILE",
                f"Từ chối gói FILE '{filename}' ({exc.status_code}): {exc.detail} ({_fmt_size(tx)})",
            )
        except Exception as exc:
            detail = f"Lỗi xử lý gói tệp tin: {exc}"
            self._safe_send_str(
                {
                    "packet_type": "RES",
                    "ok": False,
                    "code": 500,
                    "error": detail,
                    "data": {"detail": detail},
                }
            )
            self.server._emit_log("ERROR", "ERROR", detail)

    def _handle_realtime_stream(self, auth_pkt: dict[str, Any]) -> None:
        token = str(auth_pkt.get("token") or "").strip()
        try:
            user = decode_and_validate_token(token)
            user_id = int(user["user_id"])
            user_label = str(user.get("full_name") or user.get("email") or f"User #{user_id}")
        except AppError as exc:
            self._safe_send_str(
                {
                    "packet_type": "EVENT",
                    "event": "auth_error",
                    "payload": {"code": exc.status_code, "detail": exc.detail},
                }
            )
            return

        self.server._set_worker_meta(self.conn_id, channel_type="Realtime", user_label=f"#{user_id} {user_label}")
        self.server._emit_log(
            "INFO",
            "STREAM",
            f"Thiết lập kênh TCP Realtime hai chiều cho {user_label} ({self.info.ip}:{self.info.port})",
        )

        rt_channel = _TCPRealtimeChannel(
            self.channel,
            self._send_lock,
            on_sent=lambda nbytes, ev: self.server._record_tx(self.conn_id, nbytes),
        )
        was_online = manager.is_user_online(str(user_id))
        manager.connect(str(user_id), rt_channel)

        try:
            self._safe_send_str(
                {
                    "packet_type": "EVENT",
                    "event": "connected",
                    "payload": {
                        "user_id": user_id,
                        "online_user_ids": manager.get_online_user_ids(),
                    },
                }
            )
            if not was_online:
                manager.broadcast_event(
                    "presence",
                    {"user_id": user_id, "online": True},
                    exclude_user_id=str(user_id),
                )

            self.channel.settimeout(1.0)
            while not self._stop_flag.is_set() and self.server.is_running:
                try:
                    kind, pkt, nbytes = recv_packet_header(self.channel)
                except socket.timeout:
                    continue
                if kind is None or pkt is None:
                    break
                if kind != "STR":
                    continue
                self.server._record_rx(self.conn_id, nbytes)
                ptype = str(pkt.get("packet_type") or "").upper()
                if ptype == "PING":
                    self._safe_send_str({"packet_type": "PONG", "ts": time.time()})
                    continue
                if ptype != "STREAM_DATA":
                    continue
                data = pkt.get("data")
                if not isinstance(data, dict):
                    continue
                try:
                    decode_and_validate_token(token)
                except AppError as exc:
                    self._safe_send_str(
                        {
                            "packet_type": "EVENT",
                            "event": "auth_error",
                            "payload": {"code": exc.status_code, "detail": exc.detail},
                        }
                    )
                    break
                try:
                    msg = handle_realtime_message(user_id, data)
                    if msg is not None:
                        self._safe_send_str({"packet_type": "EVENT", "event": "ack", "payload": msg})
                except AppError as exc:
                    self._safe_send_str({"packet_type": "EVENT", "event": "error", "payload": {"detail": exc.detail}})
        finally:
            manager.disconnect(str(user_id), rt_channel)
            if not manager.is_user_online(str(user_id)):
                manager.broadcast_event(
                    "presence",
                    {"user_id": user_id, "online": False},
                    exclude_user_id=str(user_id),
                )


class StudentLifeTCPServer:
    """Phần 1 (Slide 2–9): TCP Server tạo ServerSocket, `bind`, `listen`, `accept` và phân luồng Client."""

    def __init__(
        self,
        host: str = DEFAULT_TCP_HOST,
        port: int = DEFAULT_TCP_PORT,
        *,
        serve_mode: str = "parallel",  # "parallel" (đa luồng) | "sequential" (tuần tự)
        backlog: int = 128,
        bootstrap_admin: bool = True,
        command_handler: Callable[..., Any] | None = None,
        on_log: Callable[[str, str, str], None] | None = None,
        on_clients_changed: Callable[[list[dict[str, Any]]], None] | None = None,
        on_stats_changed: Callable[[dict[str, Any]], None] | None = None,
    ) -> None:
        self.host = (host or DEFAULT_TCP_HOST).strip()
        self.port = int(port)
        self.serve_mode = "sequential" if serve_mode == "sequential" else "parallel"
        self.backlog = max(5, int(backlog))
        self._bootstrap_admin = bool(bootstrap_admin)
        self._custom_handler = command_handler

        self._on_log = on_log
        self._on_clients_changed = on_clients_changed
        self._on_stats_changed = on_stats_changed

        self._server_socket: socket.socket | None = None
        self._accept_thread: threading.Thread | None = None
        self._running = False
        self._started_at: float | None = None
        self._lan_ip = detect_lan_ip()

        self._lock = threading.Lock()
        self._next_conn_id = 1
        self._workers: dict[int, RequestProcessing] = {}
        self._total_accepted = 0
        self._total_packets_in = 0
        self._total_packets_out = 0
        self._total_bytes_in = 0
        self._total_bytes_out = 0

    @property
    def is_running(self) -> bool:
        return self._running

    @property
    def bound_port(self) -> int:
        if self._server_socket is not None:
            try:
                return int(self._server_socket.getsockname()[1])
            except OSError:
                pass
        return self.port

    @property
    def socket_fd(self) -> int:
        if self._server_socket is not None:
            try:
                return int(self._server_socket.fileno())
            except OSError:
                pass
        return -1

    def _emit_log(self, level: str, tag: str, message: str) -> None:
        logger.debug("[%s] %s", tag, message)
        if callable(self._on_log):
            try:
                self._on_log(level, tag, message)
            except Exception:
                pass

    def _emit_clients(self) -> None:
        if not callable(self._on_clients_changed):
            return
        with self._lock:
            snap = [w.info.to_dict() for w in self._workers.values()]
        try:
            self._on_clients_changed(snap)
        except Exception:
            pass

    def _emit_stats(self) -> None:
        if not callable(self._on_stats_changed):
            return
        try:
            self._on_stats_changed(self.get_stats())
        except Exception:
            pass

    def get_stats(self) -> dict[str, Any]:
        with self._lock:
            active = len(self._workers)
            return {
                "running": self._running,
                "host": self.host,
                "lan_ip": self._lan_ip,
                "port": self.bound_port,
                "socket_fd": self.socket_fd,
                "serve_mode": self.serve_mode,
                "active_clients": active,
                "total_accepted": self._total_accepted,
                "total_packets_in": self._total_packets_in,
                "total_packets_out": self._total_packets_out,
                "total_bytes_in": self._total_bytes_in,
                "total_bytes_out": self._total_bytes_out,
                "uptime_seconds": int(time.time() - self._started_at) if (self._running and self._started_at) else 0,
            }

    def get_public_status(self) -> dict[str, Any]:
        st = self.get_stats()
        return {
            "host": st["host"],
            "lan_ip": st["lan_ip"],
            "port": st["port"],
            "socket_fd": st["socket_fd"],
            "serve_mode": st["serve_mode"],
            "active_clients": st["active_clients"],
            "total_accepted": st["total_accepted"],
        }

    def dispatch_command(
        self,
        *,
        module: str,
        action: str,
        payload: dict[str, Any],
        token: str = "",
        file_bytes: bytes | None = None,
        filename: str = "",
    ) -> tuple[int, dict[str, Any]] | FileDownloadResult:
        if callable(self._custom_handler):
            return self._custom_handler(
                module=module,
                action=action,
                payload=payload,
                token=token,
                file_bytes=file_bytes,
                filename=filename,
            )
        return dispatch(
            module,
            action,
            payload,
            token=token,
            file_bytes=file_bytes,
            filename=filename,
            server_status=self.get_public_status(),
        )

    def start(self) -> None:
        """Khởi động TCP Server: tạo ServerSocket -> bind(IP, Port) -> listen() -> accept()."""
        if self._running:
            return

        if self._bootstrap_admin:
            from src.Shared.config.db import warmup_pool

            warmup_pool(3)
            threading.Thread(
                target=bootstrap_admin_if_configured,
                name="StudentLife-BootstrapAdmin",
                daemon=True,
            ).start()

        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            self._emit_log(
                "INFO",
                "SOCKET",
                f"Khởi tạo TCP ServerSocket (AF_INET, SOCK_STREAM, fd={srv.fileno()})",
            )
            srv.bind((self.host, self.port))
            actual_port = int(srv.getsockname()[1])
            self.port = actual_port
            self._emit_log(
                "INFO",
                "BIND",
                f"Gắn IP phục vụ {self.host} (LAN: {self._lan_ip}) | Cổng TCP: {actual_port}",
            )
            srv.listen(self.backlog)
            srv.settimeout(0.5)
        except OSError:
            srv.close()
            raise

        self._server_socket = srv
        self._running = True
        self._started_at = time.time()

        mode_vi = "Phục vụ song song (Đa luồng Thread)" if self.serve_mode == "parallel" else "Phục vụ tuần tự (Sequential)"
        self._emit_log(
            "INFO",
            "LISTEN",
            f"TCP Server đang lắng nghe tại {self.host}:{self.port} | {mode_vi} | Backlog={self.backlog}",
        )
        self._emit_stats()

        self._accept_thread = threading.Thread(
            target=self._accept_loop,
            name="StudentLife-TCP-AcceptLoop",
            daemon=True,
        )
        self._accept_thread.start()

    def _accept_loop(self) -> None:
        while self._running and self._server_socket is not None:
            try:
                client_sock, client_addr = self._server_socket.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            try:
                client_sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            except OSError:
                pass

            with self._lock:
                conn_id = self._next_conn_id
                self._next_conn_id += 1
                self._total_accepted += 1

            worker = RequestProcessing(
                client_sock,
                client_addr,
                server=self,
                conn_id=conn_id,
            )
            self._emit_log(
                "INFO",
                "ACCEPT",
                f"Tiếp nhận kết nối Client #{conn_id} từ {client_addr[0]}:{client_addr[1]} (socket fd={client_sock.fileno()})",
            )
            self._emit_stats()

            if self.serve_mode == "sequential":
                worker.run()
            else:
                worker.start()

    def stop(self) -> None:
        if not self._running and self._server_socket is None:
            return
        self._running = False
        srv = self._server_socket
        self._server_socket = None
        if srv is not None:
            try:
                srv.close()
            except OSError:
                pass

        with self._lock:
            workers = list(self._workers.values())
        for w in workers:
            w.force_close()
        for w in workers:
            if w is not threading.current_thread() and w.is_alive():
                w.join(timeout=1.5)

        if self._accept_thread is not None and self._accept_thread is not threading.current_thread():
            self._accept_thread.join(timeout=3.0)
        self._accept_thread = None

        self._emit_log("INFO", "STOP", f"Đã đóng TCP ServerSocket trên cổng {self.port}.")
        self._emit_clients()
        self._emit_stats()

    def disconnect_client(self, conn_id: int) -> bool:
        with self._lock:
            worker = self._workers.get(int(conn_id))
        if worker is None:
            return False
        self._emit_log("WARN", "KICK", f"Ngắt kết nối Client #{conn_id} ({worker.info.ip}:{worker.info.port})")
        worker.force_close()
        return True

    def _register_worker(self, worker: RequestProcessing) -> None:
        with self._lock:
            self._workers[worker.conn_id] = worker
        self._emit_clients()
        self._emit_stats()

    def _unregister_worker(self, conn_id: int) -> None:
        with self._lock:
            self._workers.pop(conn_id, None)
        self._emit_clients()
        self._emit_stats()

    def _set_worker_meta(
        self,
        conn_id: int,
        *,
        channel_type: str | None = None,
        user_label: str | None = None,
    ) -> None:
        with self._lock:
            worker = self._workers.get(conn_id)
            if worker is None:
                return
            if channel_type is not None:
                worker.info.channel_type = channel_type
            if user_label is not None:
                worker.info.user_label = user_label
        self._emit_clients()

    def _record_rx(self, conn_id: int, nbytes: int) -> None:
        with self._lock:
            self._total_packets_in += 1
            self._total_bytes_in += nbytes
            worker = self._workers.get(conn_id)
            if worker is not None:
                worker.info.packets_in += 1
                worker.info.bytes_in += nbytes
        self._emit_clients()
        self._emit_stats()

    def _record_tx(self, conn_id: int, nbytes: int) -> None:
        with self._lock:
            self._total_packets_out += 1
            self._total_bytes_out += nbytes
            worker = self._workers.get(conn_id)
            if worker is not None:
                worker.info.packets_out += 1
                worker.info.bytes_out += nbytes
        self._emit_clients()
        self._emit_stats()

    def check_db_status(self) -> dict[str, Any]:
        return check_db_health()
