"""Tkinter chat and notification screens for M09."""
from __future__ import annotations

import json
import queue
import threading
import tkinter as tk
from tkinter import ttk
from typing import Callable

from websockets.exceptions import InvalidStatus, WebSocketException
from websockets.sync.client import connect

from src.Shared.client_api import ApiError, path_segment, query_path, request_json


class Module09View(ttk.Frame):
    """Realtime messaging UI with a worker-thread WebSocket and Tk-safe event queue."""

    def __init__(
        self,
        parent,
        server_url: str = "",
        token_provider: Callable[[], str] | None = None,
        server_url_provider: Callable[[], str] | None = None,
    ):
        super().__init__(parent, padding=12)
        self.server_url = server_url
        self.token_provider = token_provider or (lambda: "")
        self.server_url_provider = server_url_provider or (lambda: self.server_url)
        self._events: queue.Queue = queue.Queue()
        self._outgoing: queue.Queue = queue.Queue()
        self._stop = threading.Event()
        self._ws_lock = threading.Lock()
        self._ws_thread: threading.Thread | None = None
        self._ws_connected = False
        self._ws_session_key: tuple[str, str] | None = None
        self._ws_target_url: str = ""
        self._ws_target_token: str = ""
        self._build_ui()
        self.after(100, self._drain_events)

    def _build_ui(self) -> None:
        heading = ttk.Frame(self)
        heading.pack(fill="x", pady=(0, 8))
        ttk.Label(
            heading,
            text="M09 · Chat realtime & Thông báo",
            font=("Segoe UI", 13, "bold"),
        ).pack(side="left")
        self.status_var = tk.StringVar(value="WebSocket chưa kết nối.")
        ttk.Label(heading, textvariable=self.status_var).pack(side="right")

        self.tabs = ttk.Notebook(self)
        self.tabs.pack(fill="both", expand=True)
        self.chat_tab = ttk.Frame(self.tabs, padding=8)
        self.notifications_tab = ttk.Frame(self.tabs, padding=8)
        self.tabs.add(self.chat_tab, text="Chat")
        self.tabs.add(self.notifications_tab, text="Thông báo")
        self._build_chat()
        self._build_notifications()

    def _build_chat(self) -> None:
        controls = ttk.Frame(self.chat_tab)
        controls.pack(fill="x", pady=(0, 8))
        ttk.Label(controls, text="Đích:").pack(side="left")
        self.target_type_var = tk.StringVar(value="Người dùng")
        ttk.Combobox(
            controls,
            textvariable=self.target_type_var,
            values=("Người dùng", "Nhóm học"),
            state="readonly",
            width=12,
        ).pack(side="left", padx=5)
        ttk.Label(controls, text="Mã:").pack(side="left")
        self.target_id_var = tk.StringVar()
        ttk.Entry(controls, textvariable=self.target_id_var, width=12).pack(side="left", padx=5)
        ttk.Button(controls, text="Tải lịch sử", command=self.load_history).pack(side="left", padx=(0, 6))
        ttk.Button(controls, text="Kết nối WebSocket", command=self.connect_websocket).pack(side="left")

        chat_body = ttk.Frame(self.chat_tab)
        chat_body.pack(fill="both", expand=True)
        self.chat_text = tk.Text(chat_body, wrap="word", state="disabled", height=18)
        scrollbar = ttk.Scrollbar(chat_body, orient="vertical", command=self.chat_text.yview)
        self.chat_text.configure(yscrollcommand=scrollbar.set)
        self.chat_text.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        composer = ttk.Frame(self.chat_tab)
        composer.pack(fill="x", pady=(8, 0))
        self.message_var = tk.StringVar()
        entry = ttk.Entry(composer, textvariable=self.message_var)
        entry.pack(side="left", fill="x", expand=True)
        entry.bind("<Return>", lambda _event: self.send_message())
        ttk.Button(composer, text="Gửi", command=self.send_message).pack(side="left", padx=(6, 0))

    def _build_notifications(self) -> None:
        controls = ttk.Frame(self.notifications_tab)
        controls.pack(fill="x", pady=(0, 8))
        ttk.Button(controls, text="Tải thông báo", command=self.load_notifications).pack(side="left")
        ttk.Button(controls, text="Đánh dấu đã đọc", command=self.mark_selected_read).pack(side="left", padx=6)
        self.notifications_tree = ttk.Treeview(
            self.notifications_tab,
            columns=("id", "type", "content", "actor", "read", "created"),
            show="headings",
        )
        for key, title, width in (
            ("id", "Mã", 65),
            ("type", "Loại", 100),
            ("content", "Nội dung", 300),
            ("actor", "Người thực hiện", 140),
            ("read", "Đã đọc", 70),
            ("created", "Thời gian", 150),
        ):
            self.notifications_tree.heading(key, text=title)
            self.notifications_tree.column(key, width=width, stretch=key in {"content", "created"})
        self.notifications_tree.pack(fill="both", expand=True)

    def _request_async(self, method: str, path: str, payload: dict | None, on_success) -> None:
        token = self.token_provider().strip()
        server_url = self.server_url_provider().strip()
        if not token:
            self.status_var.set("Cần Access token hợp lệ để sử dụng M09.")
            return
        if not server_url:
            self.status_var.set("Cần nhập địa chỉ Server.")
            return

        def worker() -> None:
            try:
                result = request_json(server_url, method, path, token, payload)
            except ApiError as exc:
                self._events.put(("error", str(exc)))
            else:
                self._events.put(("callback", on_success, result))

        threading.Thread(target=worker, name="m09-http", daemon=True).start()
        self.status_var.set("Đang kết nối Server…")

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

    def close_websocket(self) -> None:
        self._stop.set()
        self._ws_connected = False
        self._ws_session_key = None
        thread = self._ws_thread
        self._ws_thread = None
        if thread is not None and thread.is_alive() and thread is not threading.current_thread():
            thread.join(timeout=0.6)

    def on_session_changed(self) -> None:
        """Restart WebSocket if credentials changed, or close it on logout."""
        server_url, token = self._sync_ws_targets()
        if not token or not server_url:
            self.close_websocket()
            self.notifications_tree.delete(*self.notifications_tree.get_children())
            self.status_var.set("WebSocket chưa kết nối.")
            return
        if self._ws_thread is not None and self._ws_thread.is_alive():
            if self._ws_session_key != (server_url, token):
                self.close_websocket()
                self.connect_websocket()
        else:
            self.connect_websocket()
        self.load_notifications()

    def connect_websocket(self) -> None:
        server_url, token = self._sync_ws_targets()
        if not token or not server_url:
            self.close_websocket()
            self.status_var.set("Nhập Server URL và Access token trước khi kết nối.")
            return
        if self._ws_thread is not None and self._ws_thread.is_alive():
            if self._ws_session_key == (server_url, token):
                self.status_var.set("WebSocket đang kết nối hoặc tự thử kết nối lại.")
                return
            self.close_websocket()
        self._stop = threading.Event()
        self._ws_session_key = (server_url, token)
        self._ws_thread = threading.Thread(
            target=self._websocket_worker,
            args=(self._stop,),
            name="m09-websocket",
            daemon=True,
        )
        self._ws_thread.start()
        self.status_var.set("Đang kết nối WebSocket…")

    def _websocket_worker(self, stop: threading.Event) -> None:
        while not stop.is_set():
            with self._ws_lock:
                server_url = self._ws_target_url
                token = self._ws_target_token
            if not server_url or not token:
                if not stop.is_set():
                    self._events.put(("socket_state", False, "WebSocket chưa có Server URL hoặc token."))
                return
            try:
                url = self._ws_url(server_url)
            except ValueError as exc:
                if not stop.is_set():
                    self._events.put(("status", str(exc)))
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
                    if not stop.is_set():
                        self._events.put(("socket_state", True, "WebSocket đã kết nối."))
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
                            if not stop.is_set():
                                self._events.put(("status", "Bỏ qua event WebSocket có JSON không hợp lệ."))
                            continue
                        if not stop.is_set():
                            self._events.put(("ws_event", event))
            except InvalidStatus as exc:
                status_code = getattr(getattr(exc, "response", None), "status_code", None)
                message = (
                    "Server từ chối token WebSocket; kiểm tra token đăng nhập."
                    if status_code in {401, 403}
                    else f"Server từ chối kết nối WebSocket: {exc}"
                )
                if not stop.is_set():
                    self._events.put(("socket_state", False, message))
                if status_code in {401, 403}:
                    stop.set()
                    return
                if not stop.wait(3) and not stop.is_set():
                    self._events.put(("status", "Đang thử kết nối lại WebSocket…"))
            except (OSError, TimeoutError, ValueError, WebSocketException) as exc:
                if not stop.is_set():
                    self._events.put(("socket_state", False, f"WebSocket mất kết nối: {exc}"))
                if not stop.wait(3) and not stop.is_set():
                    self._events.put(("status", "Đang thử kết nối lại WebSocket…"))

    def _drain_events(self) -> None:
        self._sync_ws_targets()
        while True:
            try:
                event = self._events.get_nowait()
            except queue.Empty:
                break
            if event[0] == "status":
                self.status_var.set(event[1])
            elif event[0] == "socket_state":
                self._ws_connected = event[1]
                self.status_var.set(event[2])
            elif event[0] == "error":
                self.status_var.set(event[1])
            elif event[0] == "callback":
                _, callback, result = event
                callback(result)
            elif event[0] == "ws_event":
                self._handle_ws_event(event[1])
        if self.winfo_exists():
            self.after(100, self._drain_events)

    def _target_parameters(self) -> tuple[str, int] | None:
        raw_id = self.target_id_var.get().strip()
        if not raw_id.isdecimal() or int(raw_id) < 1:
            self.status_var.set("Mã người dùng/nhóm phải là số nguyên dương.")
            return None
        target_type = self.target_type_var.get()
        return ("recipient_id" if target_type == "Người dùng" else "group_id", int(raw_id))

    def load_history(self) -> None:
        target = self._target_parameters()
        if target is None:
            return
        key, value = target
        path = query_path("/api/m09/chat/history", **{key: value}, limit=50)
        self._request_async("GET", path, None, self._show_history)

    def _show_history(self, response: dict) -> None:
        items = response.get("items")
        if not isinstance(items, list):
            self.status_var.set("Lịch sử chat từ Server không hợp lệ.")
            return
        self.chat_text.configure(state="normal")
        self.chat_text.delete("1.0", "end")
        if not items:
            self.chat_text.insert("end", "Chưa có tin nhắn trong cuộc trò chuyện này.\n")
        for message in items:
            if isinstance(message, dict):
                self._append_message(message)
        self.chat_text.configure(state="disabled")
        self.status_var.set(f"Đã tải {len(items)} tin nhắn.")

    def _append_message(self, message: dict) -> None:
        sender = message.get("sender_name") or f"Người dùng {message.get('MaNguoiGui', '')}"
        self.chat_text.insert(
            "end",
            f"{sender} · {message.get('ThoiGianGui', '')}\n{message.get('NoiDung', '')}\n\n",
        )
        self.chat_text.see("end")

    def send_message(self) -> None:
        target = self._target_parameters()
        if target is None:
            return
        content = self.message_var.get().strip()
        if not content:
            self.status_var.set("Tin nhắn không được để trống.")
            return
        key, value = target
        payload = {key: value, "content": content}
        if self._ws_connected:
            self._outgoing.put({"event": "chat_message", "payload": payload})
            self.message_var.set("")
            self.status_var.set("Đã gửi tin qua WebSocket.")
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
            self.status_var.set("Server gửi WebSocket event không hợp lệ.")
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
                self.chat_text.configure(state="normal")
                self._append_message(message)
                self.chat_text.configure(state="disabled")
                self.message_var.set("")
                self.status_var.set("Tin nhắn đã được lưu.")
        elif event_type == "chat_message" and isinstance(payload, dict):
            self.chat_text.configure(state="normal")
            self._append_message(payload)
            self.chat_text.configure(state="disabled")
            self.status_var.set("Có tin nhắn mới.")
        elif event_type in {"notification", "campus_post", "join_request"} and isinstance(payload, dict):
            content = payload.get("NoiDung") or payload.get("content") or ""
            label_prefix = {
                "campus_post": "Tin Campus mới",
                "join_request": "Yêu cầu vào nhóm mới",
            }.get(event_type, "Thông báo mới")
            self.status_var.set(f"{label_prefix}: {content}" if content else label_prefix)
            self.load_notifications()
        elif event_type == "error" and isinstance(payload, dict):
            self.status_var.set(str(payload.get("detail", "WebSocket request thất bại.")))
        elif event_type == "connected":
            self._ws_connected = True
            self.status_var.set("WebSocket đã xác thực.")
        elif event_type == "disconnected":
            self._ws_connected = False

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
            self.status_var.set("Danh sách thông báo từ Server không hợp lệ.")
            return
        self.notifications_tree.delete(*self.notifications_tree.get_children())
        for notification in items:
            if not isinstance(notification, dict):
                continue
            self.notifications_tree.insert(
                "",
                "end",
                values=(
                    notification.get("MaThongBao", ""),
                    notification.get("LoaiThongBao", ""),
                    notification.get("NoiDung", ""),
                    notification.get("actor_name") or notification.get("MaNguoiThucHien") or "",
                    "Chưa" if not notification.get("DaDoc", False) else "Đã",
                    notification.get("NgayTao", ""),
                ),
            )
        self.status_var.set(f"Đã tải {len(items)} thông báo.")

    def mark_selected_read(self) -> None:
        selected = self.notifications_tree.selection()
        if not selected:
            self.status_var.set("Chọn một thông báo trước khi đánh dấu đã đọc.")
            return
        notification_id = self.notifications_tree.item(selected[0], "values")[0]
        self._request_async(
            "PUT",
            f"/api/m09/notifications/{path_segment(notification_id)}/read",
            {},
            lambda _response: self.load_notifications(),
        )

    def destroy(self) -> None:
        self.close_websocket()
        super().destroy()
