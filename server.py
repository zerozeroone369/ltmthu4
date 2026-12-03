"""
Điểm khởi chạy dòng lệnh cho Máy chủ Standalone TCP StudentLife (KHÔNG dùng Web/HTTP/API).

Chạy trực tiếp:
    python server.py --host 0.0.0.0 --port 9000 --mode parallel

Hoặc mở giao diện đồ họa quản trị máy chủ:
    python server_app.py
"""
from __future__ import annotations

import argparse
from datetime import datetime
import signal
import sys
import time

from dotenv import load_dotenv

from src.Shared.config.db import check_db_health
from src.Shared.tcp_protocol import DEFAULT_TCP_PORT, detect_lan_ip
from src.Shared.tcp_server import StudentLifeTCPServer

load_dotenv()


def _console_log(_level: str, tag: str, message: str) -> None:
    ts = datetime.now().strftime("%H:%M:%S")
    print(f"[{ts}] [{tag:8s}] {message}", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="StudentLife Standalone TCP Server (Chap 04: TCP)")
    parser.add_argument("--host", default="0.0.0.0", help="Địa chỉ IP lắng nghe (mặc định 0.0.0.0)")
    parser.add_argument("--port", type=int, default=DEFAULT_TCP_PORT, help="Cổng TCP phục vụ (mặc định 9000)")
    parser.add_argument(
        "--mode",
        choices=("parallel", "sequential"),
        default="parallel",
        help="Chế độ phục vụ: parallel (đa luồng Thread) hoặc sequential (tuần tự)",
    )
    args = parser.parse_args()

    lan_ip = detect_lan_ip()
    db_info = check_db_health()
    print("=" * 68)
    print("  STUDENTLIFE STANDALONE TCP SERVER (Lập trình Mạng — Chap 04)")
    print(f"  IP LAN: {lan_ip} | Bind: {args.host}:{args.port} | Socket: AF_INET, SOCK_STREAM")
    print(f"  PostgreSQL: {'OK (' + str(db_info.get('tables', 0)) + ' bảng)' if db_info.get('connected') else db_info.get('detail')}")
    print("=" * 68, flush=True)

    srv = StudentLifeTCPServer(
        host=args.host,
        port=args.port,
        serve_mode=args.mode,
        on_log=_console_log,
    )

    def _handle_stop(_sig, _frame) -> None:
        print("\nĐang dừng TCP Server...", flush=True)
        srv.stop()
        sys.exit(0)

    signal.signal(signal.SIGINT, _handle_stop)
    signal.signal(signal.SIGTERM, _handle_stop)

    srv.start()
    try:
        while srv.is_running:
            time.sleep(0.5)
    finally:
        srv.stop()


if __name__ == "__main__":
    main()
