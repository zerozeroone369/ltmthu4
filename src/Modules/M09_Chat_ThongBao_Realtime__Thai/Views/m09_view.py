"""Modern Inbox + Bubble Chat Realtime & Notifications UI for M09."""
from __future__ import annotations

import json
import queue
import threading
import tkinter as tk
from tkinter import ttk
from typing import Callable

from websockets.exceptions import InvalidStatus, WebSocketException
from websockets.sync.client import connect

from client_ui import PALETTE, UI_FONT, FlatButton, format_relative_time, release_tk_variables
from src.Shared.client_api import ApiError, path_segment, query_path, request_json

_NOTIF_TYPE_LABELS = {
    "TinNhan": "💬 Tin nhắn",
    "BinhLuan": "💭 Bình luận",
    "TuongTac": "👍 Tương tác",
    "KetBan": "🤝 Kết bạn",
    "HoiDap": "❓ Hỏi đáp",
    "NhomHoc": "👥 Nhóm học",
    "Campus": "🎓 Campus",
    "KiemDuyet": "🛡️ Kiểm duyệt",
    "CanhBaoViPham": "⚠️ Cảnh báo",
}


class Module09View(ttk.Frame):
    """Messenger-style realtime chat with Inbox, conversation isolation & unread notifications."""

    def __init__(
        self,
        parent,
        server_url: str = "",
        token_provider: Callable[[], str] | None = None,
        server_url_provider: Callable[[], str] | None = None,
        get_current_user: Callable[[], dict | None] | None = None,
        on_unread_count_changed: Callable[[int], None] | None = None,
    ):
        super().__init__(parent, padding=10)
        self.server_url = server_url
        self.token_provider = token_provider or (lambda: "")
        self.server_url_provider = server_url_provider or (lambda: self.server_url)
        self._get_current_user = get_current_user or (lambda: None)
        self._on_unread_count_changed = on_unread_count_changed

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

        # Inbox & Conversation tracking
        self._inbox_entries: list[dict] = []  # {"kind": "user"|"group", "id": int, "name": str, "sub": str}
        self._unread_by_conv: dict[tuple[str, int], int] = {}
        self._active_conv: tuple[str, int] | None = None
        self._active_conv_title: str = ""
        self._notifications_raw: list[dict] = []
        self._drain_after_id: str | None = None

        self._build_ui()
        self.bind("<Destroy>", self._on_destroy_event)
        self._drain_after_id = self.after(120, self._drain_events)

    def _on_destroy_event(self, event) -> None:
        if event.widget is self:
            self._cleanup_resources()

    def _cleanup_resources(self) -> None:
        if self._drain_after_id:
            try:
                self.after_cancel(self._drain_after_id)
            except tk.TclError:
                pass
            self._drain_after_id = None
        self.close_websocket()
        self._clear_queue(self._events)
        release_tk_variables(self)

    def _build_ui(self) -> None:
        self.status_var = tk.StringVar(value="Đang chuẩn bị kết nối tin nhắn trực tuyến...")

        self.tabs = ttk.Notebook(self)
        self.tabs.pack(fill="both", expand=True)
        self.chat_tab = ttk.Frame(self.tabs, padding=6)
        self.notifications_tab = ttk.Frame(self.tabs, padding=8)
        self.tabs.add(self.chat_tab, text="💬 Trò chuyện Realtime")
        self.tabs.add(self.notifications_tab, text="🔔 Thông báo")
        self._build_chat()
        self._build_notifications()

    def _build_chat(self) -> None:
        split = tk.Frame(self.chat_tab, bg=PALETTE["bg_card"])
        split.pack(fill="both", expand=True)

        # LEFT: Inbox (Friends & Study Groups)
        left = tk.Frame(
            split,
            bg=PALETTE["bg_subtle"],
            width=278,
            highlightthickness=1,
            highlightbackground=PALETTE["border"],
            padx=8,
            pady=8,
        )
        left.pack(side="left", fill="y", padx=(0, 10))
        left.pack_propagate(False)

        inbox_hdr = tk.Frame(left, bg=PALETTE["bg_subtle"])
        inbox_hdr.pack(fill="x", pady=(0, 6))
        tk.Label(
            inbox_hdr,
            text="Hộp thoại (Bạn bè & Nhóm)",
            bg=PALETTE["bg_subtle"],
            fg=PALETTE["text_main"],
            font=(UI_FONT, 10, "bold"),
        ).pack(side="left")
        ref_lbl = tk.Label(
            inbox_hdr,
            text="🔄",
            bg=PALETTE["bg_subtle"],
            fg=PALETTE["primary"],
            font=(UI_FONT, 10, "bold"),
            cursor="hand2",
        )
        ref_lbl.pack(side="right")
        ref_lbl.bind("<Button-1>", lambda _e: self.load_inbox())

        self.inbox_search_var = tk.StringVar()
        self.inbox_search_var.trace_add("write", lambda *_a: self._render_inbox())
        ttk.Entry(left, textvariable=self.inbox_search_var).pack(fill="x", pady=(0, 6))

        inbox_wrap = tk.Frame(left, bg=PALETTE["bg_subtle"])
        inbox_wrap.pack(fill="both", expand=True)
        self.inbox_tree = ttk.Treeview(inbox_wrap, columns=("title",), show="headings", selectmode="browse")
        self.inbox_tree.heading("title", text="Chọn cuộc trò chuyện")
        self.inbox_tree.column("title", width=230)
        sb_in = ttk.Scrollbar(inbox_wrap, orient="vertical", command=self.inbox_tree.yview)
        self.inbox_tree.configure(yscrollcommand=sb_in.set)
        self.inbox_tree.pack(side="left", fill="both", expand=True)
        sb_in.pack(side="right", fill="y")
        self.inbox_tree.bind("<<TreeviewSelect>>", self._on_inbox_select)

        # Compact fallback open-by-ID row
        quick_box = ttk.LabelFrame(left, text="Mở nhanh theo Mã ID", padding=6)
        quick_box.pack(fill="x", pady=(8, 0))
        r1 = ttk.Frame(quick_box)
        r1.pack(fill="x")
        self.target_type_var = tk.StringVar(value="Người dùng")
        ttk.Combobox(
            r1,
            textvariable=self.target_type_var,
            values=("Người dùng", "Nhóm học"),
            state="readonly",
            width=11,
        ).pack(side="left", padx=(0, 4))
        self.target_id_var = tk.StringVar()
        id_entry = ttk.Entry(r1, textvariable=self.target_id_var, width=8)
        id_entry.pack(side="left", fill="x", expand=True, padx=(0, 4))
        id_entry.bind("<Return>", lambda _e: self._open_from_manual_id())
        ttk.Button(r1, text="Mở", command=self._open_from_manual_id, width=5).pack(side="left")

        # RIGHT: Active Conversation Panel
        right = tk.Frame(
            split,
            bg=PALETTE["bg_card"],
            highlightthickness=1,
            highlightbackground=PALETTE["border"],
        )
        right.pack(side="left", fill="both", expand=True)

        conv_hdr = tk.Frame(right, bg=PALETTE["bg_subtle"], padx=12, pady=8)
        conv_hdr.pack(fill="x")
        self.conv_title_lbl = tk.Label(
            conv_hdr,
            text="Chọn một người bạn hoặc nhóm học ở danh sách bên trái",
            bg=PALETTE["bg_subtle"],
            fg=PALETTE["text_main"],
            font=(UI_FONT, 11, "bold"),
        )
        self.conv_title_lbl.pack(side="left")

        ws_right = tk.Frame(conv_hdr, bg=PALETTE["bg_subtle"])
        ws_right.pack(side="right")
        self.ws_pill = tk.Label(
            ws_right,
            text="● Đang kết nối...",
            bg=PALETTE["warning_bg"],
            fg=PALETTE["warning"],
            font=(UI_FONT, 8, "bold"),
            padx=8,
            pady=3,
        )
        self.ws_pill.pack(side="left", padx=(0, 6))
        FlatButton(
            ws_right,
            "Kết nối lại",
            self.connect_websocket,
            bg="#ffffff",
            hover_bg="#e2e8f0",
            fg=PALETTE["text_main"],
            border_color=PALETTE["border_strong"],
            font=(UI_FONT, 8, "bold"),
            padx=8,
            pady=3,
        ).pack(side="left")

        tk.Frame(right, bg=PALETTE["border"], height=1).pack(fill="x")

        chat_body = tk.Frame(right, bg="#ffffff")
        chat_body.pack(fill="both", expand=True)
        self.chat_text = tk.Text(
            chat_body,
            wrap="word",
            state="disabled",
            height=18,
            bg="#ffffff",
            fg=PALETTE["text_main"],
            font=(UI_FONT, 10),
            relief="flat",
            padx=14,
            pady=12,
            spacing1=2,
            spacing3=4,
        )
        scrollbar = ttk.Scrollbar(chat_body, orient="vertical", command=self.chat_text.yview)
        self.chat_text.configure(yscrollcommand=scrollbar.set)
        self.chat_text.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        # Configure clean chat bubble tags
        self.chat_text.tag_configure(
            "me_meta",
            justify="right",
            foreground=PALETTE["text_light"],
            font=(UI_FONT, 8),
            rmargin=6,
            spacing1=6,
        )
        self.chat_text.tag_configure(
            "me_bubble",
            justify="right",
            background="#dbeafe",
            foreground="#1e3a8a",
            font=(UI_FONT, 10),
            lmargin1=140,
            lmargin2=140,
            rmargin=6,
            spacing1=4,
            spacing3=6,
        )
        self.chat_text.tag_configure(
            "other_meta",
            justify="left",
            foreground=PALETTE["text_muted"],
            font=(UI_FONT, 8, "bold"),
            lmargin1=6,
            spacing1=6,
        )
        self.chat_text.tag_configure(
            "other_bubble",
            justify="left",
            background="#f1f5f9",
            foreground=PALETTE["text_main"],
            font=(UI_FONT, 10),
            lmargin1=6,
            lmargin2=6,
            rmargin=140,
            spacing1=4,
            spacing3=6,
        )
        self.chat_text.tag_configure(
            "system_msg",
            justify="center",
            foreground=PALETTE["text_light"],
            font=(UI_FONT, 9, "italic"),
            spacing1=10,
            spacing3=10,
        )

        tk.Frame(right, bg=PALETTE["border"], height=1).pack(fill="x")
        composer = tk.Frame(right, bg=PALETTE["bg_subtle"], padx=10, pady=8)
        composer.pack(fill="x")
        self.message_var = tk.StringVar()
        entry = ttk.Entry(composer, textvariable=self.message_var)
        entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
        entry.bind("<Return>", lambda _event: self.send_message())
        FlatButton(
            composer,
            "Gửi ➤",
            self.send_message,
            bg=PALETTE["primary"],
            hover_bg=PALETTE["primary_hover"],
            font=(UI_FONT, 9, "bold"),
            padx=14,
            pady=6,
        ).pack(side="left")

        status_bar = tk.Frame(self.chat_tab, bg=PALETTE["bg_card"])
        status_bar.pack(fill="x", pady=(4, 0))
        tk.Label(
            status_bar,
            textvariable=self.status_var,
            bg=PALETTE["bg_card"],
            fg=PALETTE["text_muted"],
            font=(UI_FONT, 9),
        ).pack(side="left")

    def _build_notifications(self) -> None:
        controls = tk.Frame(self.notifications_tab, bg=PALETTE["bg_card"])
        controls.pack(fill="x", pady=(0, 8))
        FlatButton(
            controls,
            "🔄 Làm mới",
            self.load_notifications,
            bg=PALETTE["bg_subtle"],
            hover_bg="#e2e8f0",
            fg=PALETTE["text_main"],
            border_color=PALETTE["border_strong"],
            font=(UI_FONT, 9, "bold"),
            padx=10,
            pady=5,
        ).pack(side="left", padx=(0, 8))
        FlatButton(
            controls,
            "✓ Đánh dấu đã đọc",
            self.mark_selected_read,
            bg=PALETTE["student_soft"],
            hover_bg="#dbeafe",
            fg=PALETTE["primary"],
            border_color="#bfdbfe",
            font=(UI_FONT, 9, "bold"),
            padx=10,
            pady=5,
        ).pack(side="left", padx=(0, 8))
        FlatButton(
            controls,
            "✓✓ Đọc tất cả",
            self.mark_all_read,
            bg=PALETTE["primary"],
            hover_bg=PALETTE["primary_hover"],
            font=(UI_FONT, 9, "bold"),
            padx=10,
            pady=5,
        ).pack(side="left", padx=(0, 12))

        self.unread_only_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            controls,
            text="Chỉ hiển thị chưa đọc",
            variable=self.unread_only_var,
            command=self._render_notifications_tree,
        ).pack(side="left")

        tree_wrap = ttk.Frame(self.notifications_tab)
        tree_wrap.pack(fill="both", expand=True)
        self.notifications_tree = ttk.Treeview(
            tree_wrap,
            columns=("id", "type", "content", "actor", "read", "created"),
            show="headings",
        )
        for key, title, width in (
            ("id", "#", 52),
            ("type", "Phân loại", 120),
            ("content", "Nội dung thông báo", 380),
            ("actor", "Từ", 140),
            ("read", "Trạng thái", 95),
            ("created", "Thời gian", 130),
        ):
            self.notifications_tree.heading(key, text=title)
            self.notifications_tree.column(key, width=width, stretch=key in {"content"})
        self.notifications_tree.tag_configure("unread", background="#eff6ff")
        sb_n = ttk.Scrollbar(tree_wrap, orient="vertical", command=self.notifications_tree.yview)
        self.notifications_tree.configure(yscrollcommand=sb_n.set)
        self.notifications_tree.pack(side="left", fill="both", expand=True)
        sb_n.pack(side="right", fill="y")
        self.notifications_tree.bind("<Double-1>", lambda _e: self.mark_selected_read())

    def _request_async(self, method: str, path: str, payload: dict | None, on_success) -> None:
        token = self.token_provider().strip()
        server_url = self.server_url_provider().strip()
        if not token or not server_url:
            return
        req_seq = self._session_seq

        def worker() -> None:
            try:
                result = request_json(server_url, method, path, token, payload)
            except ApiError as exc:
                self._events.put((req_seq, "error", str(exc)))
            else:
                self._events.put((req_seq, "callback", on_success, result))

        threading.Thread(target=worker, name="m09-http", daemon=True).start()

    def _ws_url(self, server_url: str) -> str:
        base = server_url.strip().rstrip("/")
        if base.startswith("https://"):
            base = "wss://" + base[len("https://"):]
        elif base.startswith("http://"):
            base = "ws://" + base[len("http://"):]
        elif not base.startswith(("ws://", "wss://")):
            raise ValueError("Server URL phải bắt đầu bằng http:// hoặc https://.")
        return f"{base}/ws"

    def _sync_ws_targets(self) -> tuple[str, str]:
        server_url = self.server_url_provider().strip()
        token = self.token_provider().strip()
        with self._ws_lock:
            self._ws_target_url = server_url
            self._ws_target_token = token
        return server_url, token

    def _clear_queue(self, q: queue.Queue) -> None:
        while True:
            try:
                q.get_nowait()
            except queue.Empty:
                break

    def close_websocket(self) -> None:
        """Close active WebSocket asynchronously without blocking the Tk UI thread."""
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
                bg=PALETTE["success_bg"] if connected else PALETTE["warning_bg"],
                fg=PALETTE["success"] if connected else PALETTE["warning"],
            )
        except tk.TclError:
            pass

    def on_session_changed(self) -> None:
        """Restart WebSocket and reload inbox/notifications on login; wipe everything cleanly on logout."""
        self._session_seq += 1
        server_url, token = self._sync_ws_targets()
        if not token or not server_url:
            self.close_websocket()
            self._clear_queue(self._events)
            self._inbox_entries = []
            self._unread_by_conv.clear()
            self._active_conv = None
            self._active_conv_title = ""
            self._notifications_raw = []
            self.inbox_tree.delete(*self.inbox_tree.get_children())
            self.notifications_tree.delete(*self.notifications_tree.get_children())
            self.target_id_var.set("")
            self.message_var.set("")
            self.conv_title_lbl.configure(text="Chọn một người bạn hoặc nhóm học ở danh sách bên trái")
            self.chat_text.configure(state="normal")
            self.chat_text.delete("1.0", "end")
            self.chat_text.configure(state="disabled")
            self._set_ws_pill(False, "Ngoại tuyến")
            self.status_var.set("Chưa đăng nhập.")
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
            name="m09-websocket",
            daemon=True,
        )
        self._ws_thread.start()
        self._set_ws_pill(False, "Đang kết nối...")

    def _websocket_worker(self, stop: threading.Event, req_seq: int) -> None:
        while not stop.is_set():
            with self._ws_lock:
                server_url = self._ws_target_url
                token = self._ws_target_token
            if not server_url or not token:
                return
            try:
                url = self._ws_url(server_url)
            except ValueError as exc:
                if not stop.is_set():
                    self._events.put((req_seq, "status", str(exc)))
                return
            headers = {"Authorization": f"Bearer {token}"}
            try:
                with connect(
                    url,
                    additional_headers=headers,
                    open_timeout=10,
                    close_timeout=3,
                    ping_interval=20,
                ) as websocket:
                    with self._ws_lock:
                        self._active_ws = websocket
                    if not stop.is_set():
                        self._events.put((req_seq, "socket_state", True, "Trực tuyến"))
                    while not stop.is_set():
                        while True:
                            try:
                                outgoing = self._outgoing.get_nowait()
                            except queue.Empty:
                                break
                            websocket.send(json.dumps(outgoing, ensure_ascii=False))
                        try:
                            raw = websocket.recv(timeout=0.25)
                        except TimeoutError:
                            continue
                        try:
                            event = json.loads(raw)
                        except (TypeError, UnicodeDecodeError, json.JSONDecodeError):
                            continue
                        if not stop.is_set():
                            self._events.put((req_seq, "ws_event", event))
            except InvalidStatus as exc:
                status_code = getattr(getattr(exc, "response", None), "status_code", None)
                if not stop.is_set():
                    self._events.put((req_seq, "socket_state", False, "Phiên không hợp lệ" if status_code in {401, 403} else "Đang thử kết nối lại"))
                if status_code in {401, 403}:
                    stop.set()
                    return
                stop.wait(3)
            except (OSError, TimeoutError, ValueError, WebSocketException):
                if not stop.is_set():
                    self._events.put((req_seq, "socket_state", False, "Mất kết nối — thử lại..."))
                stop.wait(3)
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
                self._ws_connected = item[2]
                self._set_ws_pill(item[2], item[3])
                self.status_var.set("Đã kết nối nhắn tin trực tuyến." if item[2] else item[3])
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
        """Load Friends (M03) and Joined Study Groups (M06) into the left Inbox sidebar."""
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
                fr = request_json(base, "GET", "/api/m03/friends", tok)
                friend_rows = fr.get("friends") or []
                for row in friend_rows:
                    peer = row.get("peer") if isinstance(row.get("peer"), dict) else {}
                    other_id = peer.get("MaNguoiDung")
                    other_name = peer.get("HoTen")
                    if not other_id:
                        g_id, r_id = row.get("MaNguoiGui"), row.get("MaNguoiNhan")
                        other_id = r_id if (my_id and g_id == my_id) else g_id
                        other_name = other_name or f"Bạn #{other_id}"
                    if other_id:
                        entries.append(
                            {
                                "kind": "user",
                                "id": int(other_id),
                                "name": other_name or f"Bạn #{other_id}",
                                "sub": peer.get("TenLop") or "Bạn bè",
                            }
                        )
            except ApiError:
                pass

            try:
                gr = request_json(base, "GET", "/api/m06/groups/search?limit=50&offset=0", tok)
                for g in gr.get("items") or []:
                    if g.get("MyMembershipStatus") == "DaThamGia" or (my_id and g.get("MaTruongNhom") == my_id):
                        gid = int(g["MaNhomHoc"])
                        entries.append(
                            {
                                "kind": "group",
                                "id": gid,
                                "name": g.get("TenNhom") or f"Nhóm #{gid}",
                                "sub": g.get("TenMonHoc") or "Nhóm học",
                            }
                        )
            except ApiError:
                pass

            self._events.put((req_seq, "callback", self._apply_inbox, {"items": entries}))

        threading.Thread(target=worker, name="m09-inbox", daemon=True).start()

    def _apply_inbox(self, resp: dict) -> None:
        self._inbox_entries = resp.get("items") or []
        self._render_inbox()

    def _render_inbox(self) -> None:
        kw = self.inbox_search_var.get().strip().lower()
        self.inbox_tree.delete(*self.inbox_tree.get_children())
        for entry in self._inbox_entries:
            label_match = f"{entry['name']} {entry['sub']}".lower()
            if kw and kw not in label_match:
                continue
            key = (entry["kind"], entry["id"])
            icon = "👥" if entry["kind"] == "group" else "👤"
            unread = self._unread_by_conv.get(key, 0)
            suffix = f"  ({unread} mới)" if unread > 0 else ""
            iid = f"{entry['kind']}:{entry['id']}"
            self.inbox_tree.insert("", "end", iid=iid, values=(f"{icon} {entry['name']}{suffix}",))

    def _on_inbox_select(self, _event=None) -> None:
        sel = self.inbox_tree.selection()
        if not sel:
            return
        iid = sel[0]
        kind, raw_id = iid.split(":", 1)
        cid = int(raw_id)
        found = next((e for e in self._inbox_entries if e["kind"] == kind and e["id"] == cid), None)
        name = found["name"] if found else f"#{cid}"
        self.open_conversation(kind, cid, name)

    def _open_from_manual_id(self) -> None:
        raw_id = self.target_id_var.get().strip()
        if not raw_id.isdecimal() or int(raw_id) < 1:
            self.status_var.set("Mã người dùng/nhóm phải là số nguyên dương.")
            return
        kind = "group" if self.target_type_var.get() == "Nhóm học" else "user"
        self.open_conversation(kind, int(raw_id), "")

    def open_conversation(self, target_type: str, target_id: int, label: str = "") -> None:
        """Open a 1-1 ('user') or study group ('group') conversation cleanly."""
        kind = "group" if target_type == "group" else "user"
        self.tabs.select(self.chat_tab)
        self.target_type_var.set("Nhóm học" if kind == "group" else "Người dùng")
        self.target_id_var.set(str(target_id))
        self._active_conv = (kind, int(target_id))
        self._unread_by_conv.pop(self._active_conv, None)
        icon = "👥" if kind == "group" else "👤"
        display_name = label or (f"Nhóm học #{target_id}" if kind == "group" else f"Người dùng #{target_id}")
        self._active_conv_title = f"{icon} {display_name}"
        self.conv_title_lbl.configure(text=self._active_conv_title)
        self._render_inbox()
        self.load_history()

    def _target_parameters(self) -> tuple[str, int] | None:
        raw_id = self.target_id_var.get().strip()
        if not raw_id.isdecimal() or int(raw_id) < 1:
            self.status_var.set("Chọn người bạn/nhóm học hoặc nhập mã số hợp lệ.")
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
        path = query_path("/api/m09/chat/history", **{key: value}, limit=50)
        self._request_async("GET", path, None, lambda r, ck=conv_key: self._show_history(r, ck))

    def _show_history(self, response: dict, conv_key: tuple[str, int] | None = None) -> None:
        if conv_key is not None and self._active_conv is not None and conv_key != self._active_conv:
            return
        items = response.get("items")
        if not isinstance(items, list):
            self.status_var.set("Lịch sử tin nhắn từ máy chủ không hợp lệ.")
            return
        self.chat_text.configure(state="normal")
        self.chat_text.delete("1.0", "end")
        if not items:
            self.chat_text.insert("end", "Chưa có tin nhắn nào. Hãy gửi lời chào đầu tiên!\n", "system_msg")
        for message in items:
            if isinstance(message, dict):
                self._append_message(message)
        self.chat_text.configure(state="disabled")
        self.status_var.set(f"Đã tải {len(items)} tin nhắn.")

    def _my_user_id(self) -> int | None:
        me = self._get_current_user() or {}
        uid = me.get("MaNguoiDung")
        return int(uid) if uid is not None else None

    def _append_message(self, message: dict) -> None:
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
        target = self._target_parameters()
        if target is None:
            return
        content = self.message_var.get().strip()
        if not content:
            return
        key, value = target
        self._active_conv = ("group" if key == "group_id" else "user", value)
        payload = {key: value, "content": content}
        if self._ws_connected:
            self._outgoing.put({"event": "chat_message", "payload": payload})
            self.message_var.set("")
            self.status_var.set("Đang gửi tin nhắn...")
            return

        def sent(response: dict) -> None:
            message = response.get("message")
            if isinstance(message, dict):
                self.chat_text.configure(state="normal")
                self._append_message(message)
                self.chat_text.configure(state="disabled")
            self.message_var.set("")
            self.status_var.set("Đã gửi tin nhắn.")

        self._request_async("POST", "/api/m09/chat/send", payload, sent)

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
                self.status_var.set("Đã gửi.")
        elif event_type == "chat_message" and isinstance(payload, dict):
            conv_key = self._message_conversation_key(payload)
            if conv_key is not None and conv_key == self._active_conv:
                self.chat_text.configure(state="normal")
                self._append_message(payload)
                self.chat_text.configure(state="disabled")
                self.status_var.set("Có tin nhắn mới.")
            elif conv_key is not None:
                self._unread_by_conv[conv_key] = self._unread_by_conv.get(conv_key, 0) + 1
                if all((e["kind"], e["id"]) != conv_key for e in self._inbox_entries):
                    sender_nm = payload.get("sender_name") or (
                        f"Nhóm #{conv_key[1]}" if conv_key[0] == "group" else f"Thành viên #{conv_key[1]}"
                    )
                    self._inbox_entries.insert(0, {"kind": conv_key[0], "id": conv_key[1], "name": sender_nm, "sub": "Mới"})
                self._render_inbox()
                self.status_var.set(f"Tin nhắn mới từ {payload.get('sender_name', 'hội thoại khác')}")
        elif event_type in {"notification", "campus_post", "join_request"} and isinstance(payload, dict):
            content = payload.get("NoiDung") or payload.get("content") or ""
            self.status_var.set(f"🔔 {content}" if content else "Bạn có thông báo mới.")
            self.load_notifications()
        elif event_type == "error" and isinstance(payload, dict):
            self.status_var.set(str(payload.get("detail", "Không thể gửi tin nhắn.")))
        elif event_type == "connected":
            self._ws_connected = True
            self._set_ws_pill(True, "Trực tuyến")
        elif event_type == "disconnected":
            self._ws_connected = False
            self._set_ws_pill(False, "Ngắt kết nối")

    def load_notifications(self) -> None:
        self._request_async(
            "GET",
            query_path("/api/m09/notifications", limit=100, offset=0),
            None,
            self._show_notifications,
        )

    def _show_notifications(self, response: dict) -> None:
        items = response.get("items")
        if not isinstance(items, list):
            self.status_var.set("Danh sách thông báo không hợp lệ.")
            return
        self._notifications_raw = [n for n in items if isinstance(n, dict)]
        unread_count = sum(1 for n in self._notifications_raw if not n.get("DaDoc", False))
        if callable(self._on_unread_count_changed):
            self._on_unread_count_changed(unread_count)
        self._render_notifications_tree()
        self.status_var.set(f"Thông báo: {unread_count} chưa đọc / {len(self._notifications_raw)} tổng.")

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
                    "Đã đọc" if is_read else "● Chưa đọc",
                    format_relative_time(n.get("NgayTao")),
                ),
            )

    def mark_selected_read(self) -> None:
        selected = self.notifications_tree.selection()
        if not selected:
            self.status_var.set("Chọn một thông báo để đánh dấu đã đọc.")
            return
        notification_id = self.notifications_tree.item(selected[0], "values")[0]
        self._request_async(
            "PUT",
            f"/api/m09/notifications/{path_segment(notification_id)}/read",
            {},
            lambda _response: self.load_notifications(),
        )

    def mark_all_read(self) -> None:
        unread_ids = [int(n["MaThongBao"]) for n in self._notifications_raw if not n.get("DaDoc", False) and n.get("MaThongBao")]
        if not unread_ids:
            self.status_var.set("Tất cả thông báo đều đã đọc.")
            return
        tok = self.token_provider().strip()
        base = self.server_url_provider().strip()
        req_seq = self._session_seq

        def worker():
            for nid in unread_ids:
                try:
                    request_json(base, "PUT", f"/api/m09/notifications/{nid}/read", tok, {})
                except ApiError:
                    pass
            self._events.put((req_seq, "callback", lambda _r: self.load_notifications(), {}))

        threading.Thread(target=worker, daemon=True).start()

    def destroy(self) -> None:
        self._cleanup_resources()
        super().destroy()


def _safe_close_ws(ws) -> None:
    try:
        ws.close()
    except Exception:
        pass
