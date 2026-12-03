"""Minimalist Apple Messages / Linear-style Realtime Chat & Notifications UI for M09."""
from __future__ import annotations

import json
import queue
import threading
import time
import tkinter as tk
from tkinter import ttk
from typing import Callable

import customtkinter as ctk

from client_ui import (
    PALETTE,
    UI_FONT,
    format_relative_time,
    release_tk_variables,
    ui_font,
)
from src.Shared.tcp_view_client import TCPClientError, tcp_request
from src.Shared.tcp_client import TCPRealtimeStream

_NOTIF_TYPE_LABELS = {
    "TinNhan": "Tin nhắn",
    "TIN_NHAN": "Tin nhắn",
    "BinhLuan": "Bình luận",
    "BinhLuanBaiViet": "Bình luận",
    "TuongTac": "Tương tác",
    "ThichBaiViet": "Thích bài viết",
    "KetBan": "Kết bạn",
    "LoiMoiKetBan": "Lời mời kết bạn",
    "ChapNhanKetBan": "Chấp nhận kết bạn",
    "HoiDap": "Hỏi đáp",
    "TraLoiCauHoi": "Trả lời Q&A",
    "DapAnDung": "Đáp án đúng",
    "NhomHoc": "Nhóm học",
    "Campus": "Campus",
    "KiemDuyet": "Kiểm duyệt",
    "CanhBaoViPham": "Cảnh báo",
}


class Module09View(ttk.Frame):
    """Minimalist Messenger-style realtime chat & notifications with conversation isolation."""

    def __init__(
        self,
        parent,
        server_url: str = "",
        token_provider: Callable[[], str] | None = None,
        server_url_provider: Callable[[], str] | None = None,
        get_current_user: Callable[[], dict | None] | None = None,
        on_unread_count_changed: Callable[[int], None] | None = None,
        on_realtime_toast: Callable[..., None] | None = None,
        embedded_shell: bool = False,
    ):
        super().__init__(parent)
        self.server_url = server_url
        self.token_provider = token_provider or (lambda: "")
        self.server_url_provider = server_url_provider or (lambda: self.server_url)
        self._get_current_user = get_current_user or (lambda: None)
        self._on_unread_count_changed = on_unread_count_changed
        self._on_realtime_toast = on_realtime_toast
        self._embedded_shell = embedded_shell

        self._events: queue.Queue = queue.Queue()
        self._outgoing: queue.Queue = queue.Queue()
        self._stop = threading.Event()
        self._ws_lock = threading.Lock()
        self._ws_thread: threading.Thread | None = None
        self._active_ws = None
        self._ws_connected = False
        self._ws_session_key: tuple[str, str] | None = None
        self._ws_target_url: str = ""
        self._ws_target_token: str = ""
        self._session_seq = 0

        self._inbox_entries: list[dict] = []
        self._unread_by_conv: dict[tuple[str, int], int] = {}
        self._online_user_ids: set[int] = set()
        self._active_conv: tuple[str, int] | None = None
        self._active_conv_title: str = ""
        self._notifications_raw: list[dict] = []
        self._drain_after_id: str | None = None
        self._last_typing_sent: float = 0.0
        self._typing_active_sent: bool = False
        self._typing_clear_after_id: str | None = None
        self._typing_stop_after_id: str | None = None

        self._build_ui()
        self.bind("<Destroy>", self._on_destroy_event)
        self._drain_after_id = self.after(120, self._drain_events)

    def _on_destroy_event(self, event) -> None:
        if event.widget is self:
            self._cleanup_resources()

    def _cancel_typing_timers(self) -> None:
        for attr in ("_typing_clear_after_id", "_typing_stop_after_id"):
            timer_id = getattr(self, attr, None)
            if timer_id:
                try:
                    self.after_cancel(timer_id)
                except tk.TclError:
                    pass
                setattr(self, attr, None)

    def _cleanup_resources(self) -> None:
        if self._drain_after_id:
            try:
                self.after_cancel(self._drain_after_id)
            except tk.TclError:
                pass
            self._drain_after_id = None
        self._cancel_typing_timers()
        self.close_websocket()
        self._clear_queue(self._events)
        release_tk_variables(self)

    def destroy(self) -> None:
        self._cleanup_resources()
        super().destroy()

    def _build_ui(self) -> None:
        self.status_var = tk.StringVar(value="")

        root_bg = ctk.CTkFrame(self, fg_color=PALETTE["bg_canvas"], corner_radius=0)
        root_bg.pack(fill="both", expand=True)

        # Clean Segmented Subbar
        subbar = ctk.CTkFrame(root_bg, fg_color=PALETTE["bg_app"], corner_radius=0)
        subbar.pack(fill="x")
        sub_in = ctk.CTkFrame(subbar, fg_color="transparent")
        sub_in.pack(fill="x", padx=22, pady=10)

        self.tab_segment = ctk.CTkSegmentedButton(
            sub_in,
            values=["Tin nhắn", "Thông báo"],
            command=self._switch_subtab,
            fg_color=PALETTE["bg_subtle"],
            selected_color="#FFFFFF",
            selected_hover_color="#FFFFFF",
            unselected_color=PALETTE["bg_subtle"],
            unselected_hover_color=PALETTE["bg_hover"],
            text_color=PALETTE["text_main"],
            corner_radius=9,
            height=32,
            width=220,
            font=ui_font(12, "bold"),
        )
        self.tab_segment.set("Tin nhắn")
        self.tab_segment.pack(side="left")

        ctk.CTkLabel(
            sub_in,
            textvariable=self.status_var,
            font=ui_font(11),
            text_color=PALETTE["text_light"],
        ).pack(side="right")

        ctk.CTkFrame(root_bg, fg_color=PALETTE["border"], height=1, corner_radius=0).pack(fill="x")

        stage = ctk.CTkFrame(root_bg, fg_color=PALETTE["bg_canvas"], corner_radius=0)
        stage.pack(fill="both", expand=True)

        self.chat_tab = ctk.CTkFrame(stage, fg_color=PALETTE["bg_canvas"], corner_radius=0)
        self.notifications_tab = ctk.CTkFrame(stage, fg_color=PALETTE["bg_canvas"], corner_radius=0)

        self._build_chat()
        self._build_notifications()
        self._switch_subtab("Tin nhắn")

    def _switch_subtab(self, name: str) -> None:
        if name == "Thông báo":
            self.chat_tab.pack_forget()
            self.notifications_tab.pack(fill="both", expand=True)
        else:
            self.notifications_tab.pack_forget()
            self.chat_tab.pack(fill="both", expand=True)

    def show_notifications_tab(self) -> None:
        self.tab_segment.set("Thông báo")
        self._switch_subtab("Thông báo")
        self.load_notifications()

    def _build_chat(self) -> None:
        split = ctk.CTkFrame(self.chat_tab, fg_color="transparent")
        split.pack(fill="both", expand=True, padx=18, pady=14)

        # LEFT: Rounded Inbox List
        left = ctk.CTkFrame(
            split,
            fg_color="#FFFFFF",
            width=276,
            corner_radius=14,
            border_width=1,
            border_color=PALETTE["border"],
        )
        left.pack(side="left", fill="y", padx=(0, 12))
        left.pack_propagate(False)

        left_in = ctk.CTkFrame(left, fg_color="transparent")
        left_in.pack(fill="both", expand=True, padx=10, pady=12)

        inbox_hdr = ctk.CTkFrame(left_in, fg_color="transparent")
        inbox_hdr.pack(fill="x", padx=4, pady=(0, 8))
        ctk.CTkLabel(
            inbox_hdr,
            text="Hội thoại",
            font=ui_font(14, "bold"),
            text_color=PALETTE["text_main"],
        ).pack(side="left")
        ctk.CTkButton(
            inbox_hdr,
            text="Làm mới",
            command=self.load_inbox,
            fg_color="transparent",
            hover_color=PALETTE["bg_subtle"],
            text_color=PALETTE["text_muted"],
            font=ui_font(11, "bold"),
            corner_radius=7,
            height=24,
            width=64,
        ).pack(side="right")

        self.inbox_search_var = tk.StringVar()
        self.inbox_search_var.trace_add("write", lambda *_a: self._render_inbox())
        ctk.CTkEntry(
            left_in,
            textvariable=self.inbox_search_var,
            placeholder_text="Tìm bạn bè hoặc nhóm...",
            height=34,
            corner_radius=9,
            fg_color=PALETTE["bg_subtle"],
            border_color=PALETTE["border"],
            text_color=PALETTE["text_main"],
            font=ui_font(12),
        ).pack(fill="x", pady=(0, 8))

        self.inbox_list = ctk.CTkScrollableFrame(
            left_in,
            fg_color="transparent",
            corner_radius=0,
            scrollbar_button_color=PALETTE["border_strong"],
        )
        self.inbox_list.pack(fill="both", expand=True)

        # Quiet manual ID opener at bottom
        ctk.CTkFrame(left_in, fg_color=PALETTE["border"], height=1).pack(fill="x", pady=(8, 8))
        quick = ctk.CTkFrame(left_in, fg_color="transparent")
        quick.pack(fill="x")
        self.target_type_var = tk.StringVar(value="Người dùng")
        ctk.CTkOptionMenu(
            quick,
            variable=self.target_type_var,
            values=["Người dùng", "Nhóm học"],
            fg_color=PALETTE["bg_subtle"],
            button_color=PALETTE["bg_hover"],
            button_hover_color=PALETTE["border_strong"],
            text_color=PALETTE["text_main"],
            dropdown_fg_color="#FFFFFF",
            dropdown_hover_color=PALETTE["bg_subtle"],
            dropdown_text_color=PALETTE["text_main"],
            corner_radius=8,
            height=30,
            width=102,
            font=ui_font(11),
        ).pack(side="left", padx=(0, 5))
        self.target_id_var = tk.StringVar()
        id_ent = ctk.CTkEntry(
            quick,
            textvariable=self.target_id_var,
            placeholder_text="Mã ID",
            height=30,
            width=66,
            corner_radius=8,
            fg_color=PALETTE["bg_subtle"],
            border_color=PALETTE["border"],
            text_color=PALETTE["text_main"],
            font=ui_font(11),
        )
        id_ent.pack(side="left", fill="x", expand=True, padx=(0, 5))
        id_ent.bind("<Return>", lambda _e: self._open_from_manual_id())
        ctk.CTkButton(
            quick,
            text="Mở",
            command=self._open_from_manual_id,
            fg_color=PALETTE["primary"],
            hover_color=PALETTE["primary_hover"],
            text_color="#FFFFFF",
            font=ui_font(11, "bold"),
            corner_radius=8,
            height=30,
            width=44,
        ).pack(side="left")

        # RIGHT: Clean Chat Surface
        right = ctk.CTkFrame(
            split,
            fg_color="#FFFFFF",
            corner_radius=14,
            border_width=1,
            border_color=PALETTE["border"],
        )
        right.pack(side="left", fill="both", expand=True)

        conv_hdr = ctk.CTkFrame(right, fg_color="transparent")
        conv_hdr.pack(fill="x", padx=16, pady=10)

        title_col = ctk.CTkFrame(conv_hdr, fg_color="transparent")
        title_col.pack(side="left", fill="x", expand=True)

        self.conv_title_lbl = ctk.CTkLabel(
            title_col,
            text="Chọn cuộc trò chuyện",
            font=ui_font(14, "bold"),
            text_color=PALETTE["text_main"],
            anchor="w",
        )
        self.conv_title_lbl.pack(anchor="w")

        self.conv_sub_lbl = ctk.CTkLabel(
            title_col,
            text="",
            font=ui_font(11),
            text_color=PALETTE["text_light"],
            anchor="w",
        )
        self.conv_sub_lbl.pack(anchor="w")

        ws_right = ctk.CTkFrame(conv_hdr, fg_color="transparent")
        ws_right.pack(side="right")
        self.ws_pill = ctk.CTkLabel(
            ws_right,
            text="● Đang kết nối...",
            fg_color=PALETTE["warning_bg"],
            text_color=PALETTE["warning"],
            font=ui_font(11, "bold"),
            corner_radius=999,
            padx=10,
            pady=3,
        )
        self.ws_pill.pack(side="left", padx=(0, 8))
        ctk.CTkButton(
            ws_right,
            text="Kết nối lại",
            command=self.force_reconnect,
            fg_color=PALETTE["bg_subtle"],
            hover_color=PALETTE["bg_hover"],
            text_color=PALETTE["text_muted"],
            font=ui_font(11, "bold"),
            corner_radius=8,
            height=28,
            width=82,
        ).pack(side="left")

        ctk.CTkFrame(right, fg_color=PALETTE["border"], height=1).pack(fill="x")

        chat_body = tk.Frame(right, bg="#FFFFFF")
        chat_body.pack(fill="both", expand=True, padx=4)
        self.chat_text = tk.Text(
            chat_body,
            wrap="word",
            state="disabled",
            height=18,
            bg="#FFFFFF",
            fg=PALETTE["text_main"],
            font=(UI_FONT, 11),
            relief="flat",
            highlightthickness=0,
            padx=14,
            pady=12,
            spacing1=3,
            spacing3=5,
        )
        scrollbar = ttk.Scrollbar(chat_body, orient="vertical", command=self.chat_text.yview)
        self.chat_text.configure(yscrollcommand=scrollbar.set)
        self.chat_text.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        # Refined monochrome Apple/Linear chat bubbles
        self.chat_text.tag_configure(
            "me_meta",
            justify="right",
            foreground=PALETTE["text_light"],
            font=(UI_FONT, 9),
            rmargin=8,
            spacing1=8,
        )
        self.chat_text.tag_configure(
            "me_bubble",
            justify="right",
            background=PALETTE["student_accent"],
            foreground="#FFFFFF",
            font=(UI_FONT, 11),
            lmargin1=160,
            lmargin2=160,
            rmargin=8,
            spacing1=6,
            spacing3=8,
        )
        self.chat_text.tag_configure(
            "other_meta",
            justify="left",
            foreground=PALETTE["text_muted"],
            font=(UI_FONT, 9, "bold"),
            lmargin1=8,
            spacing1=8,
        )
        self.chat_text.tag_configure(
            "other_bubble",
            justify="left",
            background="#F1F5F9",
            foreground="#0F172A",
            font=(UI_FONT, 11),
            lmargin1=8,
            lmargin2=8,
            rmargin=160,
            spacing1=6,
            spacing3=8,
        )
        self.chat_text.tag_configure(
            "system_msg",
            justify="center",
            foreground=PALETTE["text_light"],
            font=(UI_FONT, 10),
            spacing1=16,
            spacing3=16,
        )

        ctk.CTkFrame(right, fg_color=PALETTE["border"], height=1).pack(fill="x")
        composer = ctk.CTkFrame(right, fg_color="transparent")
        composer.pack(fill="x", padx=14, pady=10)

        self.message_var = tk.StringVar()
        self.msg_entry = ctk.CTkEntry(
            composer,
            textvariable=self.message_var,
            placeholder_text="Nhập tin nhắn...",
            height=38,
            corner_radius=19,
            fg_color=PALETTE["bg_subtle"],
            border_color=PALETTE["border"],
            text_color=PALETTE["text_main"],
            font=ui_font(13),
        )
        self.msg_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self.msg_entry.bind("<Return>", lambda _event: self.send_message())
        self.msg_entry.bind("<KeyRelease>", self._on_composer_key_release)
        ctk.CTkButton(
            composer,
            text="Gửi",
            command=self.send_message,
            fg_color=PALETTE["primary"],
            hover_color=PALETTE["primary_hover"],
            text_color="#FFFFFF",
            font=ui_font(12, "bold"),
            corner_radius=19,
            height=38,
            width=74,
        ).pack(side="left")

    def _build_notifications(self) -> None:
        wrap = ctk.CTkFrame(self.notifications_tab, fg_color="transparent")
        wrap.pack(fill="both", expand=True, padx=18, pady=14)

        card = ctk.CTkFrame(
            wrap,
            fg_color="#FFFFFF",
            corner_radius=14,
            border_width=1,
            border_color=PALETTE["border"],
        )
        card.pack(fill="both", expand=True)

        inner = ctk.CTkFrame(card, fg_color="transparent")
        inner.pack(fill="both", expand=True, padx=16, pady=14)

        controls = ctk.CTkFrame(inner, fg_color="transparent")
        controls.pack(fill="x", pady=(0, 12))
        ctk.CTkButton(
            controls,
            text="Làm mới",
            command=self.load_notifications,
            fg_color=PALETTE["bg_subtle"],
            hover_color=PALETTE["bg_hover"],
            text_color=PALETTE["text_main"],
            font=ui_font(12),
            corner_radius=8,
            height=32,
            width=82,
        ).pack(side="left", padx=(0, 8))
        ctk.CTkButton(
            controls,
            text="Đánh dấu đã đọc",
            command=self.mark_selected_read,
            fg_color=PALETTE["bg_subtle"],
            hover_color=PALETTE["bg_hover"],
            text_color=PALETTE["text_main"],
            font=ui_font(12, "bold"),
            corner_radius=8,
            height=32,
            width=126,
        ).pack(side="left", padx=(0, 8))
        ctk.CTkButton(
            controls,
            text="Đọc tất cả",
            command=self.mark_all_read,
            fg_color=PALETTE["primary"],
            hover_color=PALETTE["primary_hover"],
            text_color="#FFFFFF",
            font=ui_font(12, "bold"),
            corner_radius=8,
            height=32,
            width=96,
        ).pack(side="left", padx=(0, 14))

        self.unread_only_var = tk.BooleanVar(value=False)
        ctk.CTkCheckBox(
            controls,
            text="Chỉ hiển thị chưa đọc",
            variable=self.unread_only_var,
            command=self._render_notifications_tree,
            font=ui_font(12),
            text_color=PALETTE["text_muted"],
            fg_color=PALETTE["primary"],
            hover_color=PALETTE["primary_hover"],
            border_color=PALETTE["border_strong"],
            checkbox_width=18,
            checkbox_height=18,
            corner_radius=5,
        ).pack(side="left")

        tree_wrap = ttk.Frame(inner)
        tree_wrap.pack(fill="both", expand=True)
        self.notifications_tree = ttk.Treeview(
            tree_wrap,
            columns=("id", "type", "content", "actor", "read", "created"),
            show="headings",
        )
        for key, title, width in (
            ("id", "#", 48),
            ("type", "Phân loại", 105),
            ("content", "Nội dung", 390),
            ("actor", "Từ", 140),
            ("read", "Trạng thái", 95),
            ("created", "Thời gian", 125),
        ):
            self.notifications_tree.heading(key, text=title)
            self.notifications_tree.column(key, width=width, stretch=key in {"content"})
        self.notifications_tree.tag_configure("unread", background=PALETTE["accent_soft"])
        sb_n = ttk.Scrollbar(tree_wrap, orient="vertical", command=self.notifications_tree.yview)
        self.notifications_tree.configure(yscrollcommand=sb_n.set)
        self.notifications_tree.pack(side="left", fill="both", expand=True)
        sb_n.pack(side="right", fill="y")
        self.notifications_tree.bind("<Double-1>", lambda _e: self.mark_selected_read())

    def _request_async(self, module: str, action: str, payload: dict | None, on_success, *, retries: int = 0) -> None:
        token = self.token_provider().strip()
        server_url = self.server_url_provider().strip()
        if not token or not server_url:
            return
        req_seq = self._session_seq

        def worker() -> None:
            try:
                result = tcp_request(server_url, module, action, token=token, payload=payload, retries=retries)
            except TCPClientError as exc:
                self._events.put((req_seq, "error", str(exc)))
            else:
                self._events.put((req_seq, "callback", on_success, result))

        threading.Thread(target=worker, name="m09-tcp-cmd", daemon=True).start()

    def _sync_ws_targets(self) -> tuple[str, str]:
        server_url = self.server_url_provider().strip()
        token = self.token_provider().strip()
        with self._ws_lock:
            self._ws_target_url = server_url
            self._ws_target_token = token
        return server_url, token

    @staticmethod
    def _clear_queue(q: queue.Queue) -> None:
        while True:
            try:
                q.get_nowait()
            except queue.Empty:
                break

    def close_websocket(self) -> None:
        self._stop.set()
        self._ws_connected = False
        self._ws_session_key = None
        self._ws_thread = None
        with self._ws_lock:
            ws = self._active_ws
            self._active_ws = None
        if ws is not None:
            threading.Thread(target=lambda s=ws: _safe_close_ws(s), daemon=True).start()
        self._clear_queue(self._outgoing)

    def _set_ws_pill(self, connected: bool, text: str) -> None:
        try:
            if not self.winfo_exists():
                return
            self.ws_pill.configure(
                text=f"● {text}",
                fg_color=PALETTE["success_bg"] if connected else PALETTE["warning_bg"],
                text_color=PALETTE["success"] if connected else PALETTE["warning"],
            )
        except tk.TclError:
            pass

    def on_session_changed(self) -> None:
        self._session_seq += 1
        server_url, token = self._sync_ws_targets()
        if not token or not server_url:
            self._cancel_typing_timers()
            self.close_websocket()
            self._clear_queue(self._events)
            self._inbox_entries = []
            self._unread_by_conv.clear()
            self._online_user_ids.clear()
            self._typing_active_sent = False
            self._active_conv = None
            self._active_conv_title = ""
            self._notifications_raw = []
            self._render_inbox()
            self.notifications_tree.delete(*self.notifications_tree.get_children())
            self.target_id_var.set("")
            self.message_var.set("")
            self.conv_title_lbl.configure(text="Chọn cuộc trò chuyện")
            self._refresh_conv_status_lbl()
            self.chat_text.configure(state="normal")
            self.chat_text.delete("1.0", "end")
            self.chat_text.configure(state="disabled")
            self._set_ws_pill(False, "Ngoại tuyến")
            self.status_var.set("")
            if callable(self._on_unread_count_changed):
                self._on_unread_count_changed(0)
            return

        if self._ws_thread is not None and self._ws_thread.is_alive():
            if self._ws_session_key != (server_url, token):
                self.close_websocket()
                self.connect_websocket()
        else:
            self.connect_websocket()
        self.load_inbox()
        self.load_notifications()

    def force_reconnect(self) -> None:
        """Đóng kênh TCP Realtime cũ và mở lại kết nối TCP Socket mới ngay lập tức."""
        self.close_websocket()
        self.connect_websocket()

    def ensure_connected(self) -> None:
        """Đảm bảo luồng TCP Realtime luôn hoạt động khi đã có phiên đăng nhập hợp lệ."""
        server_url, token = self._sync_ws_targets()
        if not token or not server_url:
            return
        if self._ws_connected and self._ws_thread is not None and self._ws_thread.is_alive():
            if self._ws_session_key == (server_url, token):
                return
        if self._ws_thread is None or not self._ws_thread.is_alive() or self._ws_session_key != (server_url, token):
            self.connect_websocket()

    def connect_websocket(self) -> None:
        server_url, token = self._sync_ws_targets()
        if not token or not server_url:
            self.close_websocket()
            self._set_ws_pill(False, "Ngoại tuyến")
            return
        if self._ws_thread is not None and self._ws_thread.is_alive():
            if self._ws_session_key == (server_url, token):
                return
            self.close_websocket()
        self._stop = threading.Event()
        self._ws_session_key = (server_url, token)
        req_seq = self._session_seq
        self._ws_thread = threading.Thread(
            target=self._websocket_worker,
            args=(self._stop, req_seq),
            name="m09-tcp-stream",
            daemon=True,
        )
        self._ws_thread.start()
        self._set_ws_pill(False, "Đang kết nối...")

    def _websocket_worker(self, stop: threading.Event, req_seq: int) -> None:
        backoff = 2.0
        while not stop.is_set():
            with self._ws_lock:
                server_addr = self._ws_target_url
                token = self._ws_target_token
            if not server_addr or not token:
                return
            try:
                with TCPRealtimeStream(server_addr, token, timeout=18.0) as stream:
                    backoff = 2.0
                    last_ping = time.monotonic()
                    with self._ws_lock:
                        self._active_ws = stream
                    if not stop.is_set():
                        self._events.put((req_seq, "socket_state", True, "TCP Trực tuyến"))
                    while not stop.is_set():
                        while True:
                            try:
                                outgoing = self._outgoing.get_nowait()
                            except queue.Empty:
                                break
                            stream.send_event_packet(outgoing)
                        if time.monotonic() - last_ping >= 20.0:
                            stream.send_ping()
                            last_ping = time.monotonic()
                        event = stream.recv_event(timeout=0.25)
                        if event is None:
                            continue
                        if event.get("event") == "auth_error":
                            if not stop.is_set():
                                self._events.put((req_seq, "socket_state", False, "Phiên hết hạn"))
                            stop.set()
                            return
                        if not stop.is_set():
                            self._events.put((req_seq, "ws_event", event))
            except (OSError, ValueError):
                if not stop.is_set():
                    self._events.put((req_seq, "socket_state", False, "Đang kết nối lại TCP..."))
                stop.wait(backoff)
                backoff = min(backoff * 1.5, 6.0)
            finally:
                with self._ws_lock:
                    self._active_ws = None

    def _drain_events(self) -> None:
        self._sync_ws_targets()
        while True:
            try:
                item = self._events.get_nowait()
            except queue.Empty:
                break
            req_seq = item[0]
            if req_seq != self._session_seq:
                continue
            kind = item[1]
            if kind == "status":
                self.status_var.set(item[2])
            elif kind == "socket_state":
                was_down = getattr(self, "_ws_dropped", False)
                self._ws_connected = item[2]
                self._set_ws_pill(item[2], item[3])
                if not item[2]:
                    self._ws_dropped = True
                    self._online_user_ids.clear()
                    self._typing_active_sent = False
                    self._cancel_typing_timers()
                    self._render_inbox()
                    self._refresh_conv_status_lbl()
                elif was_down:
                    self._ws_dropped = False
                    self.load_inbox()
                    self.load_notifications()
                    if self._active_conv is not None:
                        self.load_history()
            elif kind == "error":
                self.status_var.set(item[2])
            elif kind == "callback":
                _, _, callback, result = item
                callback(result)
            elif kind == "ws_event":
                self._handle_ws_event(item[2])
        if self.winfo_exists():
            self._drain_after_id = self.after(120, self._drain_events)

    def load_inbox(self) -> None:
        tok = self.token_provider().strip()
        base = self.server_url_provider().strip()
        if not tok or not base:
            return
        req_seq = self._session_seq
        me = self._get_current_user() or {}
        my_id = me.get("MaNguoiDung")

        def worker():
            entries: list[dict] = []
            try:
                fr = tcp_request(base, "M03", "FRIEND_LIST", token=tok, retries=2)
                for row in fr.get("friends") or []:
                    peer = row.get("peer") if isinstance(row.get("peer"), dict) else {}
                    other_id = peer.get("MaNguoiDung")
                    other_name = peer.get("HoTen")
                    if not other_id:
                        g_id, r_id = row.get("MaNguoiGui"), row.get("MaNguoiNhan")
                        other_id = r_id if (my_id and g_id == my_id) else g_id
                    if other_id:
                        entries.append(
                            {
                                "kind": "user",
                                "id": int(other_id),
                                "name": other_name or f"Bạn #{other_id}",
                                "sub": peer.get("TenLop") or "Bạn bè",
                            }
                        )
            except TCPClientError:
                pass

            try:
                gr = tcp_request(
                    base,
                    "M06",
                    "GROUP_SEARCH",
                    token=tok,
                    payload={"only_mine": True, "limit": 100, "offset": 0},
                    retries=2,
                )
                for g in gr.get("items") or []:
                    is_member = (
                        g.get("TrangThaiCuaToi") == "DaThamGia"
                        or g.get("MyMembershipStatus") == "DaThamGia"
                        or (my_id and g.get("MaTruongNhom") == my_id)
                    )
                    if is_member and g.get("TrangThai") != "DaDong":
                        gid = int(g["MaNhomHoc"])
                        entries.append(
                            {
                                "kind": "group",
                                "id": gid,
                                "name": g.get("TenNhom") or f"Nhóm #{gid}",
                                "sub": g.get("TenMonHoc") or "Nhóm học tập",
                            }
                        )
            except TCPClientError:
                pass

            self._events.put((req_seq, "callback", self._apply_inbox, {"items": entries}))

        threading.Thread(target=worker, name="m09-inbox", daemon=True).start()

    def _apply_inbox(self, resp: dict) -> None:
        self._inbox_entries = resp.get("items") or []
        self._render_inbox()

    def _render_inbox(self) -> None:
        for child in self.inbox_list.winfo_children():
            child.destroy()

        kw = self.inbox_search_var.get().strip().lower() if hasattr(self, "inbox_search_var") else ""
        filtered = [e for e in self._inbox_entries if not kw or kw in f"{e['name']} {e['sub']}".lower()]

        if not filtered:
            ctk.CTkLabel(
                self.inbox_list,
                text="Chưa có hội thoại.\nKết bạn hoặc tham gia nhóm học để bắt đầu nhắn tin.",
                font=ui_font(11),
                text_color=PALETTE["text_light"],
                wraplength=210,
                justify="center",
            ).pack(pady=24)
            return

        for entry in filtered:
            key = (entry["kind"], entry["id"])
            is_active = key == self._active_conv
            unread = self._unread_by_conv.get(key, 0)

            row = ctk.CTkFrame(
                self.inbox_list,
                fg_color=PALETTE["bg_sidebar_active"] if is_active else "transparent",
                corner_radius=10,
                cursor="hand2",
            )
            row.pack(fill="x", pady=2)
            r_in = ctk.CTkFrame(row, fg_color="transparent")
            r_in.pack(fill="x", padx=8, pady=7)

            initials = "".join(p[0] for p in entry["name"].split()[:2]).upper() or ("NH" if entry["kind"] == "group" else "SV")
            av = ctk.CTkLabel(
                r_in,
                text=initials,
                fg_color=PALETTE["admin"] if entry["kind"] == "group" else PALETTE["primary"],
                text_color="#FFFFFF",
                font=ui_font(10, "bold"),
                corner_radius=999,
                width=30,
                height=30,
            )
            av.pack(side="left", padx=(0, 9))

            col = ctk.CTkFrame(r_in, fg_color="transparent")
            col.pack(side="left", fill="x", expand=True)
            is_online = entry["kind"] == "user" and int(entry["id"]) in self._online_user_ids
            nm_lbl = ctk.CTkLabel(
                col,
                text=entry["name"],
                font=ui_font(12, "bold"),
                text_color=PALETTE["text_main"],
                anchor="w",
            )
            nm_lbl.pack(fill="x")
            if entry["kind"] == "group":
                sub_txt = "Nhóm · " + entry["sub"]
                sub_color = PALETTE["text_light"]
            elif is_online:
                sub_txt = f"● Đang trực tuyến · {entry['sub']}"
                sub_color = PALETTE["success"]
            else:
                sub_txt = entry["sub"]
                sub_color = PALETTE["text_light"]
            sub_lbl = ctk.CTkLabel(
                col,
                text=sub_txt,
                font=ui_font(10, "bold" if is_online else "normal"),
                text_color=sub_color,
                anchor="w",
            )
            sub_lbl.pack(fill="x")

            if unread > 0:
                ctk.CTkLabel(
                    r_in,
                    text=str(unread),
                    fg_color=PALETTE["rose"],
                    text_color="#FFFFFF",
                    font=ui_font(10, "bold"),
                    corner_radius=999,
                    width=20,
                    height=20,
                ).pack(side="right")

            click_cb = lambda _e, k=entry["kind"], cid=entry["id"], nm=entry["name"]: self.open_conversation(k, cid, nm)
            for w in (row, r_in, av, col, nm_lbl, sub_lbl):
                w.bind("<Button-1>", click_cb)

    def _open_from_manual_id(self) -> None:
        raw_id = self.target_id_var.get().strip()
        if not raw_id.isdecimal() or int(raw_id) < 1:
            self.status_var.set("Mã phải là số nguyên dương.")
            return
        kind = "group" if self.target_type_var.get() == "Nhóm học" else "user"
        self.open_conversation(kind, int(raw_id), "")

    def open_conversation(self, target_type: str, target_id: int, label: str = "") -> None:
        kind = "group" if target_type == "group" else "user"
        if self._typing_active_sent and self._active_conv != (kind, int(target_id)):
            self._emit_typing(False)
        self._cancel_typing_timers()
        self.tab_segment.set("Tin nhắn")
        self._switch_subtab("Tin nhắn")
        self.target_type_var.set("Nhóm học" if kind == "group" else "Người dùng")
        self.target_id_var.set(str(target_id))
        self._active_conv = (kind, int(target_id))
        self._unread_by_conv.pop(self._active_conv, None)
        display_name = label or (f"Nhóm học #{target_id}" if kind == "group" else f"Thành viên #{target_id}")
        self._active_conv_title = display_name
        self.conv_title_lbl.configure(text=display_name)
        self.chat_text.configure(state="normal")
        self.chat_text.delete("1.0", "end")
        self.chat_text.insert("end", "Đang tải lịch sử tin nhắn...\n", "system_msg")
        self.chat_text.configure(state="disabled")
        self._has_system_placeholder = True
        self._refresh_conv_status_lbl()
        self._render_inbox()
        self.load_history()

    def _refresh_conv_status_lbl(self, typing_text: str | None = None) -> None:
        try:
            if not self.winfo_exists() or not hasattr(self, "conv_sub_lbl"):
                return
            if typing_text:
                self.conv_sub_lbl.configure(
                    text=typing_text,
                    text_color=PALETTE["student_accent"],
                    font=ui_font(11, "bold"),
                )
                return
            if self._active_conv is None:
                self.conv_sub_lbl.configure(text="", text_color=PALETTE["text_light"], font=ui_font(11))
                return
            kind, target_id = self._active_conv
            if kind == "user":
                if int(target_id) in self._online_user_ids:
                    self.conv_sub_lbl.configure(
                        text="● Đang trực tuyến",
                        text_color=PALETTE["success"],
                        font=ui_font(11, "bold"),
                    )
                else:
                    self.conv_sub_lbl.configure(
                        text="○ Ngoại tuyến",
                        text_color=PALETTE["text_light"],
                        font=ui_font(11),
                    )
            else:
                self.conv_sub_lbl.configure(
                    text="Hội thoại nhóm học tập",
                    text_color=PALETTE["text_light"],
                    font=ui_font(11),
                )
        except tk.TclError:
            pass

    def _emit_typing(self, is_typing: bool) -> None:
        if not self._ws_connected or self._active_conv is None:
            self._typing_active_sent = False
            return
        kind, target_id = self._active_conv
        me = self._get_current_user() or {}
        sender_name = str(me.get("HoTen") or "").strip()
        payload: dict[str, object] = {
            "group_id" if kind == "group" else "recipient_id": int(target_id),
            "sender_name": sender_name,
            "is_typing": bool(is_typing),
        }
        self._outgoing.put({"event": "typing", "payload": payload})
        self._typing_active_sent = bool(is_typing)
        if is_typing:
            self._last_typing_sent = time.monotonic()

    def _on_composer_key_release(self, event=None) -> None:
        if event is not None and getattr(event, "keysym", "") in {
            "Return",
            "KP_Enter",
            "Tab",
            "Shift_L",
            "Shift_R",
            "Control_L",
            "Control_R",
            "Alt_L",
            "Alt_R",
            "Meta_L",
            "Meta_R",
            "Escape",
        }:
            return
        if not self._ws_connected or self._active_conv is None:
            return
        text = self.message_var.get().strip()
        if not text:
            if self._typing_stop_after_id:
                try:
                    self.after_cancel(self._typing_stop_after_id)
                except tk.TclError:
                    pass
                self._typing_stop_after_id = None
            if self._typing_active_sent:
                self._emit_typing(False)
            return
        now = time.monotonic()
        if not self._typing_active_sent or (now - self._last_typing_sent) >= 2.0:
            self._emit_typing(True)
        if self._typing_stop_after_id:
            try:
                self.after_cancel(self._typing_stop_after_id)
            except tk.TclError:
                pass
        if self.winfo_exists():
            self._typing_stop_after_id = self.after(3000, self._stop_local_typing)

    def _stop_local_typing(self) -> None:
        self._typing_stop_after_id = None
        if self._typing_active_sent:
            self._emit_typing(False)

    def _clear_remote_typing(self) -> None:
        self._typing_clear_after_id = None
        self._refresh_conv_status_lbl()

    def _notify_toast(
        self,
        title: str,
        message: str,
        *,
        target_type: str | None = None,
        target_id: int | None = None,
        target_label: str = "",
    ) -> None:
        if callable(self._on_realtime_toast):
            try:
                self._on_realtime_toast(
                    title,
                    message,
                    target_type=target_type,
                    target_id=target_id,
                    target_label=target_label,
                )
            except Exception:
                pass

    def _target_parameters(self) -> tuple[str, int] | None:
        raw_id = self.target_id_var.get().strip()
        if not raw_id.isdecimal() or int(raw_id) < 1:
            self.status_var.set("Chọn hội thoại hoặc nhập mã ID hợp lệ.")
            return None
        target_type = self.target_type_var.get()
        return ("recipient_id" if target_type == "Người dùng" else "group_id", int(raw_id))

    def load_history(self) -> None:
        target = self._target_parameters()
        if target is None:
            return
        key, value = target
        conv_key = ("group" if key == "group_id" else "user", value)
        self._active_conv = conv_key
        self._request_async(
            "M09",
            "CHAT_HISTORY",
            {key: value, "limit": 50},
            lambda r, ck=conv_key: self._show_history(r, ck),
            retries=2,
        )

    def _show_history(self, response: dict, conv_key: tuple[str, int] | None = None) -> None:
        if conv_key is not None and self._active_conv is not None and conv_key != self._active_conv:
            return
        items = response.get("items")
        if not isinstance(items, list):
            self.status_var.set("Lịch sử tin nhắn không hợp lệ.")
            return
        self.chat_text.configure(state="normal")
        self.chat_text.delete("1.0", "end")
        self._has_system_placeholder = False
        if not items:
            self.chat_text.insert("end", "Chưa có tin nhắn nào. Hãy gửi lời chào đầu tiên.\n", "system_msg")
            self._has_system_placeholder = True
        for message in items:
            if isinstance(message, dict):
                self._append_message(message)
        self.chat_text.configure(state="disabled")
        self.status_var.set(f"{len(items)} tin nhắn")

    def _my_user_id(self) -> int | None:
        me = self._get_current_user() or {}
        uid = me.get("MaNguoiDung")
        return int(uid) if uid is not None else None

    def _append_message(self, message: dict) -> None:
        if getattr(self, "_has_system_placeholder", False):
            self.chat_text.delete("1.0", "end")
            self._has_system_placeholder = False
        my_id = self._my_user_id()
        sender_id = message.get("MaNguoiGui")
        is_me = my_id is not None and sender_id is not None and int(sender_id) == my_id
        sender = "Bạn" if is_me else (message.get("sender_name") or f"Thành viên #{sender_id or ''}")
        ts = format_relative_time(message.get("ThoiGianGui"))
        body = (message.get("NoiDung") or "").strip()

        if is_me:
            self.chat_text.insert("end", f"{sender} · {ts}\n", "me_meta")
            self.chat_text.insert("end", f"  {body}  \n", "me_bubble")
        else:
            self.chat_text.insert("end", f"{sender} · {ts}\n", "other_meta")
            self.chat_text.insert("end", f"  {body}  \n", "other_bubble")
        self.chat_text.see("end")

    def _message_conversation_key(self, message: dict) -> tuple[str, int] | None:
        gid = message.get("MaNhomHoc")
        if gid is not None:
            return ("group", int(gid))
        my_id = self._my_user_id()
        sender = message.get("MaNguoiGui")
        recipient = message.get("MaNguoiNhan")
        if my_id is not None and sender is not None and recipient is not None:
            other = int(recipient) if int(sender) == my_id else int(sender)
            return ("user", other)
        if sender is not None:
            return ("user", int(sender))
        return None

    def send_message(self) -> None:
        if self._active_conv is not None:
            kind, value = self._active_conv
            key = "group_id" if kind == "group" else "recipient_id"
        else:
            target = self._target_parameters()
            if target is None:
                return
            key, value = target
            self._active_conv = ("group" if key == "group_id" else "user", value)
        content = self.message_var.get().strip()
        if not content:
            return
        if self._typing_stop_after_id:
            try:
                self.after_cancel(self._typing_stop_after_id)
            except tk.TclError:
                pass
            self._typing_stop_after_id = None
        self._typing_active_sent = False
        payload = {key: value, "content": content}
        if self._ws_connected:
            self._outgoing.put({"event": "chat_message", "payload": payload})
            self.message_var.set("")
            return

        sent_conv = self._active_conv

        def sent(response: dict) -> None:
            message = response.get("message")
            if isinstance(message, dict) and (self._active_conv is None or self._active_conv == sent_conv):
                self.chat_text.configure(state="normal")
                self._append_message(message)
                self.chat_text.configure(state="disabled")
            self.message_var.set("")

        self._request_async("M09", "CHAT_SEND", payload, sent)

    def _handle_ws_event(self, event: object) -> None:
        if not isinstance(event, dict):
            return
        event_type = event.get("event")
        payload = event.get("payload", {})
        if event_type == "ack" and isinstance(payload, dict):
            message = (
                payload.get("message")
                if isinstance(payload.get("message"), dict)
                else (payload if payload.get("MaTinNhan") or payload.get("NoiDung") else None)
            )
            if message is not None:
                conv_key = self._message_conversation_key(message)
                if self._active_conv is None or conv_key is None or conv_key == self._active_conv:
                    self.chat_text.configure(state="normal")
                    self._append_message(message)
                    self.chat_text.configure(state="disabled")
        elif event_type == "chat_message" and isinstance(payload, dict):
            conv_key = self._message_conversation_key(payload)
            my_id = self._my_user_id()
            sender_id = payload.get("MaNguoiGui")
            is_from_me = my_id is not None and sender_id is not None and int(sender_id) == my_id
            sender_nm = str(
                payload.get("sender_name")
                or (
                    f"Nhóm #{conv_key[1]}"
                    if (conv_key and conv_key[0] == "group")
                    else (f"Thành viên #{conv_key[1]}" if conv_key else "Tin nhắn mới")
                )
            )
            preview = str(payload.get("NoiDung") or "").strip()[:100]
            if conv_key is not None and conv_key == self._active_conv:
                if self._typing_clear_after_id:
                    try:
                        self.after_cancel(self._typing_clear_after_id)
                    except tk.TclError:
                        pass
                    self._typing_clear_after_id = None
                self._refresh_conv_status_lbl()
                self.chat_text.configure(state="normal")
                self._append_message(payload)
                self.chat_text.configure(state="disabled")
                if not is_from_me and not self.winfo_ismapped():
                    self._notify_toast(
                        f"Tin nhắn mới từ {sender_nm}",
                        preview or "Bạn có tin nhắn mới.",
                        target_type=conv_key[0],
                        target_id=conv_key[1],
                        target_label=sender_nm,
                    )
            elif conv_key is not None:
                self._unread_by_conv[conv_key] = self._unread_by_conv.get(conv_key, 0) + 1
                if all((e["kind"], e["id"]) != conv_key for e in self._inbox_entries):
                    self._inbox_entries.insert(0, {"kind": conv_key[0], "id": conv_key[1], "name": sender_nm, "sub": "Mới"})
                self._render_inbox()
                self.status_var.set(f"Tin nhắn mới từ {sender_nm}")
                if not is_from_me:
                    self._notify_toast(
                        f"Tin nhắn mới từ {sender_nm}",
                        preview or "Bạn có tin nhắn mới.",
                        target_type=conv_key[0],
                        target_id=conv_key[1],
                        target_label=sender_nm,
                    )
        elif event_type == "presence" and isinstance(payload, dict):
            uid = payload.get("user_id")
            if uid is not None:
                try:
                    uid_int = int(uid)
                except (TypeError, ValueError):
                    uid_int = None
                if uid_int is not None:
                    if payload.get("online"):
                        self._online_user_ids.add(uid_int)
                    else:
                        self._online_user_ids.discard(uid_int)
                    self._render_inbox()
                    self._refresh_conv_status_lbl()
        elif event_type == "typing" and isinstance(payload, dict):
            if self._active_conv is not None:
                gid = payload.get("group_id")
                uid = payload.get("user_id")
                conv_key = (
                    ("group", int(gid))
                    if gid is not None
                    else (("user", int(uid)) if uid is not None else None)
                )
                if conv_key == self._active_conv:
                    if self._typing_clear_after_id:
                        try:
                            self.after_cancel(self._typing_clear_after_id)
                        except tk.TclError:
                            pass
                        self._typing_clear_after_id = None
                    if payload.get("is_typing"):
                        who = str(payload.get("sender_name") or "").strip()
                        msg = (
                            f"✎ {who} đang nhập..."
                            if (who and conv_key[0] == "group")
                            else "✎ Đang nhập tin nhắn..."
                        )
                        self._refresh_conv_status_lbl(typing_text=msg)
                        if self.winfo_exists():
                            self._typing_clear_after_id = self.after(4000, self._clear_remote_typing)
                    else:
                        self._refresh_conv_status_lbl()
        elif event_type in {"notification", "campus_post", "join_request"} and isinstance(payload, dict):
            content = str(payload.get("NoiDung") or payload.get("content") or payload.get("TieuDe") or "").strip()
            self.status_var.set(content if content else "Có thông báo mới.")
            self.load_notifications()
            title_map = {
                "campus_post": "Tin Campus mới",
                "join_request": "Yêu cầu tham gia nhóm",
                "notification": "Thông báo mới",
            }
            self._notify_toast(
                title_map.get(event_type, "Thông báo mới"),
                content[:110] if content else "Bạn có thông báo mới trên StudentLife.",
            )
        elif event_type == "error" and isinstance(payload, dict):
            self.status_var.set(str(payload.get("detail", "Không thể gửi tin nhắn.")))
        elif event_type == "connected":
            self._ws_connected = True
            self._set_ws_pill(True, "Trực tuyến")
            if isinstance(payload, dict) and isinstance(payload.get("online_user_ids"), list):
                parsed: set[int] = set()
                for raw_uid in payload["online_user_ids"]:
                    try:
                        parsed.add(int(raw_uid))
                    except (TypeError, ValueError):
                        pass
                self._online_user_ids = parsed
                self._render_inbox()
                self._refresh_conv_status_lbl()
        elif event_type == "disconnected":
            self._ws_connected = False
            self._online_user_ids.clear()
            self._typing_active_sent = False
            self._cancel_typing_timers()
            self._set_ws_pill(False, "Ngắt kết nối")
            self._render_inbox()
            self._refresh_conv_status_lbl()

    def load_notifications(self) -> None:
        self._request_async(
            "M09",
            "NOTIF_LIST",
            {"limit": 100, "offset": 0},
            self._show_notifications,
            retries=2,
        )

    def _show_notifications(self, response: dict) -> None:
        items = response.get("items")
        if not isinstance(items, list):
            return
        self._notifications_raw = [n for n in items if isinstance(n, dict)]
        unread_count = sum(1 for n in self._notifications_raw if not n.get("DaDoc", False))
        if callable(self._on_unread_count_changed):
            self._on_unread_count_changed(unread_count)
        self._render_notifications_tree()
        self.status_var.set(f"{unread_count} chưa đọc · {len(self._notifications_raw)} thông báo")

    def _render_notifications_tree(self) -> None:
        only_unread = self.unread_only_var.get()
        self.notifications_tree.delete(*self.notifications_tree.get_children())
        for n in self._notifications_raw:
            is_read = bool(n.get("DaDoc", False))
            if only_unread and is_read:
                continue
            raw_type = str(n.get("LoaiThongBao") or "")
            type_lbl = _NOTIF_TYPE_LABELS.get(raw_type, raw_type)
            self.notifications_tree.insert(
                "",
                "end",
                tags=() if is_read else ("unread",),
                values=(
                    n.get("MaThongBao", ""),
                    type_lbl,
                    n.get("NoiDung", ""),
                    n.get("actor_name") or "",
                    "Đã đọc" if is_read else "Chưa đọc",
                    format_relative_time(n.get("NgayTao")),
                ),
            )

    def mark_selected_read(self) -> None:
        selected = self.notifications_tree.selection()
        if not selected:
            self.status_var.set("Chọn thông báo để đánh dấu đã đọc.")
            return
        notification_id = self.notifications_tree.item(selected[0], "values")[0]
        self._request_async(
            "M09",
            "NOTIF_READ",
            {"notification_id": int(notification_id)},
            lambda _response: self.load_notifications(),
        )

    def mark_all_read(self) -> None:
        unread_ids = [
            int(n["MaThongBao"]) for n in self._notifications_raw if not n.get("DaDoc", False) and n.get("MaThongBao")
        ]
        if not unread_ids:
            self.status_var.set("Tất cả thông báo đều đã đọc.")
            return
        tok = self.token_provider().strip()
        base = self.server_url_provider().strip()
        req_seq = self._session_seq

        def worker():
            for nid in unread_ids:
                try:
                    tcp_request(base, "M09", "NOTIF_READ", token=tok, payload={"notification_id": int(nid)})
                except TCPClientError:
                    pass
            self._events.put((req_seq, "callback", lambda _r: self.load_notifications(), {}))

        threading.Thread(target=worker, daemon=True).start()


def _safe_close_ws(ws) -> None:
    try:
        ws.close()
    except Exception:
        pass
