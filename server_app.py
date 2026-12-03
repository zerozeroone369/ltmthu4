"""
Ứng dụng Desktop Điều khiển & Giám sát Máy chủ Standalone TCP — StudentLife (Lập trình Mạng — Chap 04).

Thể hiện trực quan đầy đủ nguyên lý ứng dụng Client–Server Standalone:
  - Địa chỉ IP phục vụ (IP LAN & Bind IP), Socket phục vụ (`AF_INET`, `SOCK_STREAM`, fd, Cổng TCP).
  - Tiếp nhận kết nối từ nhiều Client song song (`accept()` → luồng `RequestProcessing(Thread)`),
    kèm tùy chọn chế độ phục vụ Tuần tự để đối chiếu.
  - Theo dõi trực tiếp gói tin Chuỗi (`[PKT-STR]`) và gói tin Tệp tin nhị phân (`[PKT-FILE]`) nhận vào,
    xử lý trên 10 mô đun MVC + PostgreSQL (18 bảng) và trả kết quả về Client.
  - TUYỆT ĐỐI KHÔNG sử dụng giao thức Web (HTTP, HTTPS), REST API hay Microservice.
"""
from __future__ import annotations

import argparse
from datetime import datetime
import os
from pathlib import Path
import queue
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import messagebox, ttk

import customtkinter as ctk
from dotenv import load_dotenv

from client_ui import (
    PALETTE,
    apply_social_theme,
    release_tk_variables,
    style_tk_text,
    ui_font,
)
from src.Shared.config.db import check_db_health, get_database_url
from src.Shared.tcp_client import TCPClient
from src.Shared.tcp_protocol import (
    DEFAULT_TCP_PORT,
    detect_lan_ip,
    format_server_addr,
)
from src.Shared.tcp_server import StudentLifeTCPServer

ROOT_DIR = Path(__file__).resolve().parent
ENV_PATH = ROOT_DIR / ".env"
load_dotenv(ENV_PATH)

_SERVE_MODES = {
    "Song song (Đa luồng RequestProcessing Thread)": "parallel",
    "Tuần tự (Sequential TCP Server)": "sequential",
}


def _fmt_bytes(num: int) -> str:
    n = max(0, int(num))
    if n < 1024:
        return f"{n} B"
    if n < 1024 * 1024:
        return f"{n / 1024:.1f} KB"
    return f"{n / (1024 * 1024):.2f} MB"


def _upsert_env_key(env_path: Path, key: str, value: str) -> None:
    lines: list[str] = []
    if env_path.is_file():
        lines = env_path.read_text(encoding="utf-8").splitlines()
    prefix = f"{key}="
    updated = False
    out: list[str] = []
    for line in lines:
        if line.strip().startswith(prefix):
            out.append(f"{key}={value}")
            updated = True
        else:
            out.append(line)
    if not updated:
        out.append(f"{key}={value}")
    env_path.write_text("\n".join(out).rstrip() + "\n", encoding="utf-8")


class StudentLifeServerConsole(ctk.CTk):
    """Cửa sổ Desktop vận hành & giám sát Máy chủ Standalone TCP StudentLife."""

    def __init__(self, *, auto_start: bool = False, initial_port: int = DEFAULT_TCP_PORT) -> None:
        super().__init__()
        self.title("StudentLife Standalone TCP Server — Máy chủ Socket (Chap 04: TCP)")
        self.geometry("1200x790")
        self.minsize(980, 650)
        apply_social_theme(self)

        self._server: StudentLifeTCPServer | None = None
        self._ui_queue: queue.Queue[tuple] = queue.Queue()
        self._drain_after_id: str | None = None
        self._lan_ip = detect_lan_ip()

        self.host_var = tk.StringVar(value="0.0.0.0")
        self.port_var = tk.StringVar(value=str(int(initial_port)))
        self.serve_mode_var = tk.StringVar(value="Song song (Đa luồng RequestProcessing Thread)")
        self.db_url_var = tk.StringVar(value=os.getenv("DATABASE_URL", ""))
        self.show_db_var = tk.BooleanVar(value=False)
        self.autoscroll_var = tk.BooleanVar(value=True)

        self._build_ui()
        self._refresh_db_badge_async()
        self._drain_after_id = self.after(100, self._drain_ui_queue)
        self.protocol("WM_DELETE_WINDOW", self._on_close)

        if auto_start:
            self.after(250, self.start_server)

    def _build_ui(self) -> None:
        root = ctk.CTkFrame(self, fg_color=PALETTE["bg_app"], corner_radius=0)
        root.pack(fill="both", expand=True)

        # ── Header Bar ──────────────────────────────────────────────────
        header = ctk.CTkFrame(root, fg_color=PALETTE["bg_card"], corner_radius=0, height=66)
        header.pack(fill="x")
        header.pack_propagate(False)
        ctk.CTkFrame(root, fg_color=PALETTE["border"], height=1, corner_radius=0).pack(fill="x")

        h_in = ctk.CTkFrame(header, fg_color="transparent")
        h_in.pack(fill="both", expand=True, padx=20)

        badge = ctk.CTkFrame(h_in, fg_color=PALETTE["admin_sidebar"], corner_radius=9, width=42, height=36)
        badge.pack(side="left", pady=15)
        badge.pack_propagate(False)
        ctk.CTkLabel(badge, text="TCP", font=ui_font(12, "bold"), text_color="#FFFFFF").pack(expand=True)

        title_box = ctk.CTkFrame(h_in, fg_color="transparent")
        title_box.pack(side="left", padx=(12, 0), pady=10)
        ctk.CTkLabel(
            title_box,
            text="StudentLife Standalone TCP Server",
            font=ui_font(16, "bold"),
            text_color=PALETTE["text_main"],
        ).pack(anchor="w")
        ctk.CTkLabel(
            title_box,
            text="Nguyên lý Client–Server thuần TCP Socket (AF_INET, SOCK_STREAM) • Gói tin Chuỗi & File nhị phân • 10 Mô đun MVC",
            font=ui_font(11),
            text_color=PALETTE["text_muted"],
        ).pack(anchor="w")

        h_right = ctk.CTkFrame(h_in, fg_color="transparent")
        h_right.pack(side="right", pady=15)

        self.state_pill = ctk.CTkLabel(
            h_right,
            text="● ĐÃ DỪNG",
            font=ui_font(11, "bold"),
            fg_color=PALETTE["bg_subtle"],
            text_color=PALETTE["text_muted"],
            corner_radius=999,
            padx=12,
            pady=5,
        )
        self.state_pill.pack(side="left", padx=(0, 8))

        self.db_pill = ctk.CTkLabel(
            h_right,
            text="PostgreSQL: Đang kiểm tra...",
            font=ui_font(11, "bold"),
            fg_color=PALETTE["warning_bg"],
            text_color=PALETTE["warning"],
            corner_radius=999,
            padx=12,
            pady=5,
        )
        self.db_pill.pack(side="left", padx=(0, 10))

        ctk.CTkButton(
            h_right,
            text="+ Mở cửa sổ Client",
            command=self.launch_new_client,
            fg_color=PALETTE["student_accent"],
            hover_color=PALETTE["accent_hover"],
            text_color="#FFFFFF",
            font=ui_font(12, "bold"),
            corner_radius=8,
            height=34,
            width=142,
        ).pack(side="left")

        # ── Main Body ───────────────────────────────────────────────────
        body = ctk.CTkFrame(root, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=18, pady=14)

        # 1. Server Config & Control Card
        cfg_card = ctk.CTkFrame(
            body,
            fg_color=PALETTE["bg_card"],
            corner_radius=12,
            border_width=1,
            border_color=PALETTE["border"],
        )
        cfg_card.pack(fill="x", pady=(0, 10))
        cfg_in = ctk.CTkFrame(cfg_card, fg_color="transparent")
        cfg_in.pack(fill="x", padx=14, pady=12)

        row1 = ctk.CTkFrame(cfg_in, fg_color="transparent")
        row1.pack(fill="x", pady=(0, 8))

        ctk.CTkLabel(row1, text="IP Bind:", font=ui_font(12, "bold"), text_color=PALETTE["text_main"]).pack(side="left")
        ctk.CTkEntry(
            row1,
            textvariable=self.host_var,
            width=126,
            height=32,
            fg_color=PALETTE["bg_subtle"],
            border_color=PALETTE["border_strong"],
            text_color=PALETTE["text_main"],
            font=ui_font(12),
        ).pack(side="left", padx=(6, 14))

        ctk.CTkLabel(row1, text="Cổng TCP:", font=ui_font(12, "bold"), text_color=PALETTE["text_main"]).pack(side="left")
        ctk.CTkEntry(
            row1,
            textvariable=self.port_var,
            width=78,
            height=32,
            fg_color=PALETTE["bg_subtle"],
            border_color=PALETTE["border_strong"],
            text_color=PALETTE["text_main"],
            font=ui_font(12),
        ).pack(side="left", padx=(6, 14))

        ctk.CTkLabel(row1, text="Chế độ phục vụ:", font=ui_font(12, "bold"), text_color=PALETTE["text_main"]).pack(side="left")
        self.serve_mode_cb = ctk.CTkComboBox(
            row1,
            variable=self.serve_mode_var,
            values=list(_SERVE_MODES.keys()),
            width=310,
            height=32,
            state="readonly",
            fg_color=PALETTE["bg_subtle"],
            border_color=PALETTE["border_strong"],
            text_color=PALETTE["text_main"],
            font=ui_font(11),
        )
        self.serve_mode_cb.pack(side="left", padx=(6, 0))

        self.lan_lbl = ctk.CTkLabel(
            row1,
            text=f"IP LAN máy chủ: {self._lan_ip}",
            font=ui_font(12, "bold"),
            text_color=PALETTE["student_text"],
        )
        self.lan_lbl.pack(side="right")

        # Action buttons row
        row2 = ctk.CTkFrame(cfg_in, fg_color="transparent")
        row2.pack(fill="x", pady=(0, 8))

        self.btn_start = ctk.CTkButton(
            row2,
            text="▶ Khởi động TCP Server",
            command=self.start_server,
            fg_color=PALETTE["success"],
            hover_color="#0F766E",
            text_color="#FFFFFF",
            font=ui_font(12, "bold"),
            corner_radius=8,
            height=34,
            width=184,
        )
        self.btn_start.pack(side="left")

        self.btn_stop = ctk.CTkButton(
            row2,
            text="■ Dừng Server",
            command=self.stop_server,
            fg_color=PALETTE["danger"],
            hover_color="#B91C1C",
            text_color="#FFFFFF",
            font=ui_font(12, "bold"),
            corner_radius=8,
            height=34,
            width=126,
            state="disabled",
        )
        self.btn_stop.pack(side="left", padx=(8, 0))

        self.btn_echo = ctk.CTkButton(
            row2,
            text="Test gói chuỗi Echo",
            command=self.run_tcp_echo_test,
            fg_color=PALETTE["bg_subtle"],
            hover_color=PALETTE["bg_hover"],
            text_color=PALETTE["text_main"],
            border_width=1,
            border_color=PALETTE["border"],
            font=ui_font(11, "bold"),
            corner_radius=8,
            height=34,
            width=144,
            state="disabled",
        )
        self.btn_echo.pack(side="left", padx=(10, 0))

        self.btn_copy_lan = ctk.CTkButton(
            row2,
            text=f"Sao chép địa chỉ LAN ({self._lan_ip}:{self.port_var.get()})",
            command=self._copy_lan_address,
            fg_color=PALETTE["bg_subtle"],
            hover_color=PALETTE["bg_hover"],
            text_color=PALETTE["student_text"],
            border_width=1,
            border_color=PALETTE["border"],
            font=ui_font(11, "bold"),
            corner_radius=8,
            height=34,
        )
        self.btn_copy_lan.pack(side="left", padx=(10, 0))

        self.addr_hint_lbl = ctk.CTkLabel(
            row2,
            text=f"Địa chỉ máy cục bộ: 127.0.0.1:{self.port_var.get()}",
            font=ui_font(11, "bold"),
            text_color=PALETTE["text_muted"],
        )
        self.addr_hint_lbl.pack(side="right")

        # Database config row (Direct PostgreSQL over TCP:5432)
        row3 = ctk.CTkFrame(cfg_in, fg_color=PALETTE["bg_subtle"], corner_radius=9)
        row3.pack(fill="x")
        r3_in = ctk.CTkFrame(row3, fg_color="transparent")
        r3_in.pack(fill="x", padx=10, pady=7)

        ctk.CTkLabel(
            r3_in,
            text="CSDL PostgreSQL (TCP:5432):",
            font=ui_font(11, "bold"),
            text_color=PALETTE["text_muted"],
        ).pack(side="left")
        self.db_entry = ctk.CTkEntry(
            r3_in,
            textvariable=self.db_url_var,
            placeholder_text="postgresql://user:pass@host:5432/mxh_sinh_vien (dán External PostgreSQL URL hoặc localhost:5432)",
            show="•",
            height=28,
            fg_color="#FFFFFF",
            border_color=PALETTE["border"],
            text_color=PALETTE["text_main"],
            font=ui_font(11),
        )
        self.db_entry.pack(side="left", fill="x", expand=True, padx=(8, 6))

        ctk.CTkCheckBox(
            r3_in,
            text="Hiện",
            variable=self.show_db_var,
            command=lambda: self.db_entry.configure(show="" if self.show_db_var.get() else "•"),
            font=ui_font(11),
            text_color=PALETTE["text_muted"],
            checkbox_width=16,
            checkbox_height=16,
            width=54,
        ).pack(side="left", padx=(0, 6))

        ctk.CTkButton(
            r3_in,
            text="Lưu .env & Kiểm tra CSDL",
            command=self._save_and_check_db,
            fg_color="#FFFFFF",
            hover_color=PALETTE["bg_hover"],
            text_color=PALETTE["text_main"],
            border_width=1,
            border_color=PALETTE["border_strong"],
            font=ui_font(11, "bold"),
            corner_radius=7,
            height=28,
            width=158,
        ).pack(side="left")

        # 2. KPI Metrics Strip (4 Cards showing IP, Socket, Threads, Packets)
        kpi_row = ctk.CTkFrame(body, fg_color="transparent")
        kpi_row.pack(fill="x", pady=(0, 10))
        self._kpi_values: dict[str, ctk.CTkLabel] = {}
        kpi_specs = (
            ("ip_port", "Địa chỉ IP & Cổng phục vụ", f"{self._lan_ip}:{self.port_var.get()}"),
            ("socket", "Socket phục vụ (AF_INET, SOCK_STREAM)", "CLOSED"),
            ("threads", "Luồng Client đang phục vụ / accept()", "0 luồng / 0 kết nối"),
            ("traffic", "Gói tin Chuỗi & File (Nhận / Gửi)", "0 / 0 (0 B)"),
        )
        for idx, (key, title, initial) in enumerate(kpi_specs):
            card = ctk.CTkFrame(
                kpi_row,
                fg_color=PALETTE["bg_card"],
                corner_radius=10,
                border_width=1,
                border_color=PALETTE["border"],
            )
            card.pack(side="left", fill="x", expand=True, padx=(0 if idx == 0 else 8, 0))
            c_in = ctk.CTkFrame(card, fg_color="transparent")
            c_in.pack(fill="x", padx=12, pady=9)
            ctk.CTkLabel(c_in, text=title, font=ui_font(11), text_color=PALETTE["text_muted"]).pack(anchor="w")
            val_lbl = ctk.CTkLabel(c_in, text=initial, font=ui_font(14, "bold"), text_color=PALETTE["text_main"])
            val_lbl.pack(anchor="w", pady=(2, 0))
            self._kpi_values[key] = val_lbl

        # 3. Split Body: Active TCP Clients (Top) + Live TCP Packet Log (Bottom)
        paned = ttk.PanedWindow(body, orient="vertical")
        paned.pack(fill="both", expand=True)

        clients_card = ctk.CTkFrame(
            paned,
            fg_color=PALETTE["bg_card"],
            corner_radius=12,
            border_width=1,
            border_color=PALETTE["border"],
        )
        paned.add(clients_card, weight=2)

        cl_hdr = ctk.CTkFrame(clients_card, fg_color="transparent")
        cl_hdr.pack(fill="x", padx=14, pady=(10, 6))
        ctk.CTkLabel(
            cl_hdr,
            text="Danh sách kết nối Client & Luồng RequestProcessing đang phục vụ",
            font=ui_font(13, "bold"),
            text_color=PALETTE["text_main"],
        ).pack(side="left")
        self.btn_kick = ctk.CTkButton(
            cl_hdr,
            text="Ngắt kết nối Client đang chọn",
            command=self._kick_selected_client,
            fg_color=PALETTE["danger_bg"],
            hover_color="#FEE2E2",
            text_color=PALETTE["danger"],
            font=ui_font(11, "bold"),
            corner_radius=7,
            height=28,
            width=184,
        )
        self.btn_kick.pack(side="right")

        tree_wrap = ttk.Frame(clients_card)
        tree_wrap.pack(fill="both", expand=True, padx=14, pady=(0, 12))
        cols = ("id", "thread", "addr", "channel", "user", "pkts", "bytes", "since")
        self.clients_tree = ttk.Treeview(tree_wrap, columns=cols, show="headings", height=6)
        for col, heading, w, stretch in (
            ("id", "#", 46, False),
            ("thread", "Luồng (Thread)", 165, False),
            ("addr", "Client IP:Port", 155, False),
            ("channel", "Kênh TCP", 92, False),
            ("user", "Tài khoản / Phiên", 220, True),
            ("pkts", "Gói tin (In/Out)", 110, False),
            ("bytes", "Dung lượng", 128, False),
            ("since", "Kết nối lúc", 90, False),
        ):
            self.clients_tree.heading(col, text=heading)
            self.clients_tree.column(col, width=w, minwidth=46, stretch=stretch, anchor="w")
        cl_sb = ttk.Scrollbar(tree_wrap, orient="vertical", command=self.clients_tree.yview)
        self.clients_tree.configure(yscrollcommand=cl_sb.set)
        self.clients_tree.pack(side="left", fill="both", expand=True)
        cl_sb.pack(side="right", fill="y")

        log_card = ctk.CTkFrame(
            paned,
            fg_color=PALETTE["bg_card"],
            corner_radius=12,
            border_width=1,
            border_color=PALETTE["border"],
        )
        paned.add(log_card, weight=3)

        log_hdr = ctk.CTkFrame(log_card, fg_color="transparent")
        log_hdr.pack(fill="x", padx=14, pady=(10, 6))
        ctk.CTkLabel(
            log_hdr,
            text="Nhật ký giao tiếp TCP Socket trực tiếp (SOCKET / BIND / LISTEN / ACCEPT / THREAD / PKT-STR / PKT-FILE / STREAM / CLOSE)",
            font=ui_font(12, "bold"),
            text_color=PALETTE["text_main"],
        ).pack(side="left")

        ctk.CTkButton(
            log_hdr,
            text="Xóa log",
            command=self._clear_log,
            fg_color=PALETTE["bg_subtle"],
            hover_color=PALETTE["bg_hover"],
            text_color=PALETTE["text_muted"],
            font=ui_font(11, "bold"),
            corner_radius=7,
            height=26,
            width=70,
        ).pack(side="right")
        ctk.CTkCheckBox(
            log_hdr,
            text="Tự cuộn",
            variable=self.autoscroll_var,
            font=ui_font(11),
            text_color=PALETTE["text_muted"],
            checkbox_width=16,
            checkbox_height=16,
            width=84,
        ).pack(side="right", padx=(0, 8))

        log_wrap = ttk.Frame(log_card)
        log_wrap.pack(fill="both", expand=True, padx=14, pady=(0, 12))
        mono = "Menlo" if sys.platform == "darwin" else "Consolas"
        self.log_text = tk.Text(log_wrap, wrap="word", height=12, state="disabled", font=(mono, 11))
        style_tk_text(self.log_text, readonly=True)
        self.log_text.configure(background="#F8FAFC", foreground="#0F172A")
        self.log_text.tag_configure("SOCKET", foreground="#4F46E5", font=(mono, 11, "bold"))
        self.log_text.tag_configure("BIND", foreground="#4F46E5", font=(mono, 11, "bold"))
        self.log_text.tag_configure("LISTEN", foreground="#059669", font=(mono, 11, "bold"))
        self.log_text.tag_configure("ACCEPT", foreground="#0284C7", font=(mono, 11, "bold"))
        self.log_text.tag_configure("THREAD", foreground="#7C3AED")
        self.log_text.tag_configure("PKT-STR", foreground="#0F766E")
        self.log_text.tag_configure("PKT-FILE", foreground="#B45309", font=(mono, 11, "bold"))
        self.log_text.tag_configure("STREAM", foreground="#047857", font=(mono, 11, "bold"))
        self.log_text.tag_configure("CLOSE", foreground="#64748B")
        self.log_text.tag_configure("STOP", foreground="#DC2626", font=(mono, 11, "bold"))
        self.log_text.tag_configure("KICK", foreground="#B45309", font=(mono, 11, "bold"))
        self.log_text.tag_configure("ERROR", foreground="#DC2626", font=(mono, 11, "bold"))

        log_sb = ttk.Scrollbar(log_wrap, orient="vertical", command=self.log_text.yview)
        self.log_text.configure(yscrollcommand=log_sb.set)
        self.log_text.pack(side="left", fill="both", expand=True)
        log_sb.pack(side="right", fill="y")

        self._append_log("INFO", "SOCKET", "Sẵn sàng khởi động Máy chủ Standalone TCP (AF_INET, SOCK_STREAM).")

    def start_server(self) -> None:
        if self._server is not None and self._server.is_running:
            return
        host = self.host_var.get().strip() or "0.0.0.0"
        try:
            port = int(self.port_var.get().strip())
            if not (1 <= port <= 65535):
                raise ValueError
        except ValueError:
            messagebox.showwarning("Sai cổng TCP", "Số hiệu cổng TCP phải là số nguyên từ 1 đến 65535.", parent=self)
            return

        serve_mode = _SERVE_MODES.get(self.serve_mode_var.get(), "parallel")
        db_val = self.db_url_var.get().strip()
        if db_val:
            os.environ["DATABASE_URL"] = db_val

        srv = StudentLifeTCPServer(
            host=host,
            port=port,
            serve_mode=serve_mode,
            on_log=lambda lvl, tag, msg: self._ui_queue.put(("log", lvl, tag, msg)),
            on_clients_changed=lambda snap: self._ui_queue.put(("clients", snap)),
            on_stats_changed=lambda stats: self._ui_queue.put(("stats", stats)),
        )
        try:
            srv.start()
        except Exception as exc:
            self._append_log("ERROR", "ERROR", f"Không khởi động được TCP Server: {exc}")
            messagebox.showerror("Lỗi khởi động TCP Server", str(exc), parent=self)
            return

        self._server = srv
        actual_port = srv.bound_port
        self.port_var.set(str(actual_port))
        self.btn_start.configure(state="disabled")
        self.btn_stop.configure(state="normal")
        self.btn_echo.configure(state="normal")
        self.serve_mode_cb.configure(state="disabled")

        self.state_pill.configure(
            text=f"● ĐANG LẮNG NGHE TCP :{actual_port}",
            fg_color=PALETTE["success_bg"],
            text_color=PALETTE["success"],
        )
        self.btn_copy_lan.configure(text=f"Sao chép địa chỉ LAN ({self._lan_ip}:{actual_port})")
        self.addr_hint_lbl.configure(text=f"Địa chỉ máy cục bộ: {format_server_addr(host, actual_port)}")
        self._kpi_values["ip_port"].configure(text=f"{self._lan_ip}:{actual_port} (Bind {host})")

    def stop_server(self) -> None:
        srv = self._server
        self._server = None
        if srv is not None:
            try:
                srv.stop()
            except Exception as exc:
                self._append_log("ERROR", "ERROR", f"Lỗi khi dừng Server: {exc}")
        if self.winfo_exists():
            self.btn_start.configure(state="normal")
            self.btn_stop.configure(state="disabled")
            self.btn_echo.configure(state="disabled")
            self.serve_mode_cb.configure(state="readonly")
            self.state_pill.configure(
                text="● ĐÃ DỪNG",
                fg_color=PALETTE["bg_subtle"],
                text_color=PALETTE["text_muted"],
            )
            self._kpi_values["socket"].configure(text="CLOSED", text_color=PALETTE["text_muted"])

    def launch_new_client(self) -> None:
        port = self._server.bound_port if (self._server and self._server.is_running) else int(self.port_var.get().strip() or DEFAULT_TCP_PORT)
        target_addr = f"127.0.0.1:{port}"
        cmd = [sys.executable, str(ROOT_DIR / "client_app.py"), "--server", target_addr, "--fresh"]
        try:
            subprocess.Popen(cmd, cwd=str(ROOT_DIR))
            self._append_log("INFO", "SOCKET", f"Đã mở cửa sổ Desktop Client mới kết nối TCP tới {target_addr}")
        except OSError as exc:
            messagebox.showerror("Lỗi mở Client", str(exc), parent=self)

    def run_tcp_echo_test(self) -> None:
        if self._server is None or not self._server.is_running:
            return
        port = self._server.bound_port

        def worker() -> None:
            try:
                with TCPClient("127.0.0.1", port, timeout=5.0) as cli:
                    reply = cli.echo("StudentLife Standalone TCP Socket OK — Chap 04!")
                self._ui_queue.put(("log", "INFO", "PKT-STR", f"Kiểm thử gói chuỗi Echo thành công: '{reply}'"))
            except Exception as exc:
                self._ui_queue.put(("log", "ERROR", "ERROR", f"Kiểm thử Echo thất bại: {exc}"))

        threading.Thread(target=worker, name="tcp-echo-test", daemon=True).start()

    def _copy_lan_address(self) -> None:
        port = self._server.bound_port if (self._server and self._server.is_running) else int(self.port_var.get().strip() or DEFAULT_TCP_PORT)
        addr = f"{self._lan_ip}:{port}"
        try:
            self.clipboard_clear()
            self.clipboard_append(addr)
            self._append_log("INFO", "SOCKET", f"Đã sao chép địa chỉ IP:Port LAN vào clipboard: {addr}")
        except tk.TclError:
            pass

    def _kick_selected_client(self) -> None:
        if self._server is None:
            return
        sel = self.clients_tree.selection()
        if not sel:
            return
        try:
            conn_id = int(sel[0])
        except ValueError:
            return
        self._server.disconnect_client(conn_id)

    def _save_and_check_db(self) -> None:
        val = self.db_url_var.get().strip()
        if val:
            os.environ["DATABASE_URL"] = val
            try:
                _upsert_env_key(ENV_PATH, "DATABASE_URL", val)
                self._append_log("INFO", "SOCKET", "Đã lưu DATABASE_URL vào tệp .env cục bộ.")
            except OSError as exc:
                self._append_log("ERROR", "ERROR", f"Không lưu được .env: {exc}")
        else:
            os.environ.pop("DATABASE_URL", None)
        self._refresh_db_badge_async()

    def _refresh_db_badge_async(self) -> None:
        def worker() -> None:
            if not get_database_url():
                self._ui_queue.put(("db", False, "Chưa gắn DATABASE_URL (dán chuỗi PostgreSQL)"))
                return
            info = check_db_health()
            if info.get("connected"):
                self._ui_queue.put(("db", True, f"PostgreSQL OK ({info.get('tables', 18)} bảng)"))
            else:
                self._ui_queue.put(("db", False, f"Lỗi CSDL: {info.get('detail', 'Không kết nối được')}"))

        threading.Thread(target=worker, name="server-db-check", daemon=True).start()

    def _drain_ui_queue(self) -> None:
        self._drain_after_id = None
        if not self.winfo_exists():
            return
        processed = 0
        while processed < 80:
            try:
                item = self._ui_queue.get_nowait()
            except queue.Empty:
                break
            processed += 1
            kind = item[0]
            if kind == "log":
                _, level, tag, msg = item
                self._append_log(level, tag, msg)
            elif kind == "clients":
                self._render_clients(item[1])
            elif kind == "stats":
                self._render_stats(item[1])
            elif kind == "db":
                _, ok, text = item
                if ok:
                    self.db_pill.configure(text=text, fg_color=PALETTE["success_bg"], text_color=PALETTE["success"])
                else:
                    self.db_pill.configure(text=text, fg_color=PALETTE["warning_bg"], text_color=PALETTE["warning"])
        if self.winfo_exists():
            self._drain_after_id = self.after(100, self._drain_ui_queue)

    def _render_stats(self, stats: dict) -> None:
        running = bool(stats.get("running"))
        if running:
            mode_short = "Song song" if stats.get("serve_mode") == "parallel" else "Tuần tự"
            fd = stats.get("socket_fd", -1)
            self._kpi_values["socket"].configure(
                text=f"LISTEN fd={fd} ({mode_short})",
                text_color=PALETTE["success"],
            )
        else:
            self._kpi_values["socket"].configure(text="CLOSED", text_color=PALETTE["text_muted"])
        self._kpi_values["threads"].configure(
            text=f"{stats.get('active_clients', 0)} luồng / {stats.get('total_accepted', 0)} kết nối"
        )
        pin = int(stats.get("total_packets_in", 0))
        pout = int(stats.get("total_packets_out", 0))
        total_b = int(stats.get("total_bytes_in", 0)) + int(stats.get("total_bytes_out", 0))
        self._kpi_values["traffic"].configure(text=f"{pin} / {pout} ({_fmt_bytes(total_b)})")

    def _render_clients(self, rows: list[dict]) -> None:
        selected = set(self.clients_tree.selection())
        for iid in self.clients_tree.get_children():
            self.clients_tree.delete(iid)
        for row in rows:
            cid = str(row["conn_id"])
            self.clients_tree.insert(
                "",
                "end",
                iid=cid,
                values=(
                    cid,
                    row.get("thread_name", ""),
                    row.get("address", ""),
                    row.get("channel_type", "Lệnh/File"),
                    row.get("user_label", ""),
                    f"{row.get('packets_in', 0)} / {row.get('packets_out', 0)}",
                    f"{_fmt_bytes(row.get('bytes_in', 0))} / {_fmt_bytes(row.get('bytes_out', 0))}",
                    row.get("connected_at", ""),
                ),
            )
            if cid in selected:
                self.clients_tree.selection_add(cid)

    def _append_log(self, _level: str, tag: str, message: str) -> None:
        ts = datetime.now().strftime("%H:%M:%S")
        valid_tags = {"SOCKET", "BIND", "LISTEN", "ACCEPT", "THREAD", "PKT-STR", "PKT-FILE", "STREAM", "CLOSE", "STOP", "KICK", "ERROR"}
        tag_name = tag if tag in valid_tags else "SOCKET"
        self.log_text.configure(state="normal")
        self.log_text.insert("end", f"[{ts}] ", "CLOSE")
        self.log_text.insert("end", f"[{tag_name:8s}] ", tag_name)
        self.log_text.insert("end", f"{message}\n")
        line_count = int(self.log_text.index("end-1c").split(".")[0])
        if line_count > 650:
            self.log_text.delete("1.0", f"{line_count - 550}.0")
        if self.autoscroll_var.get():
            self.log_text.see("end")
        self.log_text.configure(state="disabled")

    def _clear_log(self) -> None:
        self.log_text.configure(state="normal")
        self.log_text.delete("1.0", "end")
        self.log_text.configure(state="disabled")

    def _on_close(self) -> None:
        if self._drain_after_id:
            try:
                self.after_cancel(self._drain_after_id)
            except tk.TclError:
                pass
            self._drain_after_id = None
        self.stop_server()
        release_tk_variables(self)
        self.destroy()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="StudentLife Standalone TCP Server Console")
    parser.add_argument("--port", type=int, default=DEFAULT_TCP_PORT, help="Cổng lắng nghe TCP (mặc định 9000)")
    parser.add_argument("--autostart", action="store_true", help="Tự động khởi động TCP Server khi mở cửa sổ")
    args, _unknown = parser.parse_known_args()
    app = StudentLifeServerConsole(auto_start=args.autostart, initial_port=args.port)
    app.mainloop()
