"""Tkinter feed, privacy, and blocked-account screens for M08."""
from __future__ import annotations

import queue
import threading
import tkinter as tk
from tkinter import ttk
from typing import Callable

from src.Shared.client_api import ApiError, path_segment, query_path, request_json

PRIVACY_LABELS = {
    "ChiMinhToi": "Chỉ mình tôi",
    "BanBe": "Bạn bè",
    "CongDong": "Cộng đồng cùng cấp đào tạo",
}
PRIVACY_CODE_BY_LABEL = {label: code for code, label in PRIVACY_LABELS.items()}


class Module08View(ttk.Frame):
    """Feed and account privacy UI; all network operations run off the Tk thread."""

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
        self._build_ui()
        self.after(100, self._drain_events)
        if self.token_provider():
            self.load_privacy()
            self.refresh_feed()
            self.load_blocks()

    def _build_ui(self) -> None:
        heading = ttk.Frame(self)
        heading.pack(fill="x", pady=(0, 8))
        ttk.Label(
            heading,
            text="M08 · Bảng tin & Quyền riêng tư",
            font=("Segoe UI", 13, "bold"),
        ).pack(side="left")
        self.status_var = tk.StringVar(value="Nhập Access token để kết nối API.")
        ttk.Label(heading, textvariable=self.status_var).pack(side="right")

        self.tabs = ttk.Notebook(self)
        self.tabs.pack(fill="both", expand=True)
        self.feed_tab = ttk.Frame(self.tabs, padding=8)
        self.privacy_tab = ttk.Frame(self.tabs, padding=8)
        self.tabs.add(self.feed_tab, text="Bảng tin")
        self.tabs.add(self.privacy_tab, text="Riêng tư & Chặn")
        self._build_feed()
        self._build_privacy()

    def _build_feed(self) -> None:
        controls = ttk.Frame(self.feed_tab)
        controls.pack(fill="x", pady=(0, 8))
        ttk.Label(controls, text="Chủ đề:").pack(side="left")
        self.category_var = tk.StringVar(value="Tất cả")
        self.category_box = ttk.Combobox(
            controls,
            textvariable=self.category_var,
            values=(
                "Tất cả",
                "HocTap",
                "TaiLieu",
                "CauHoi",
                "SuKien",
                "HocBong",
                "ThucTap",
                "CLB",
                "ThongBao",
            ),
            state="readonly",
            width=18,
        )
        self.category_box.pack(side="left", padx=6)
        ttk.Button(controls, text="Tải bảng tin", command=self.refresh_feed).pack(side="left")

        body = ttk.Frame(self.feed_tab)
        body.pack(fill="both", expand=True)
        self.feed_text = tk.Text(body, wrap="word", state="disabled", height=20)
        scrollbar = ttk.Scrollbar(body, orient="vertical", command=self.feed_text.yview)
        self.feed_text.configure(yscrollcommand=scrollbar.set)
        self.feed_text.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

    def _build_privacy(self) -> None:
        settings_frame = ttk.LabelFrame(self.privacy_tab, text="Ai được xem thông tin của bạn", padding=10)
        settings_frame.pack(fill="x", anchor="n")
        self.privacy_vars = {
            "hienSdt": tk.StringVar(value=PRIVACY_LABELS["BanBe"]),
            "hienEmail": tk.StringVar(value=PRIVACY_LABELS["CongDong"]),
            "hienBaiViet": tk.StringVar(value=PRIVACY_LABELS["CongDong"]),
        }
        fields = (
            ("Số điện thoại", "hienSdt"),
            ("Email", "hienEmail"),
            ("Bài viết", "hienBaiViet"),
        )
        for row, (label, key) in enumerate(fields):
            ttk.Label(settings_frame, text=label).grid(row=row, column=0, sticky="w", padx=(0, 12), pady=4)
            ttk.Combobox(
                settings_frame,
                textvariable=self.privacy_vars[key],
                values=tuple(PRIVACY_LABELS.values()),
                state="readonly",
                width=30,
            ).grid(row=row, column=1, sticky="ew", pady=4)
        settings_frame.columnconfigure(1, weight=1)
        settings_buttons = ttk.Frame(settings_frame)
        settings_buttons.grid(row=len(fields), column=0, columnspan=2, sticky="w", pady=(8, 0))
        ttk.Button(settings_buttons, text="Tải cài đặt", command=self.load_privacy).pack(side="left")
        ttk.Button(settings_buttons, text="Lưu cài đặt", command=self.save_privacy).pack(side="left", padx=6)

        blocks_frame = ttk.LabelFrame(self.privacy_tab, text="Chặn liên lạc", padding=10)
        blocks_frame.pack(fill="both", expand=True, pady=(10, 0))
        actions = ttk.Frame(blocks_frame)
        actions.pack(fill="x", pady=(0, 8))
        ttk.Label(actions, text="Mã người dùng:").pack(side="left")
        self.block_target_var = tk.StringVar()
        ttk.Entry(actions, textvariable=self.block_target_var, width=14).pack(side="left", padx=6)
        ttk.Button(actions, text="Chặn", command=self.block_user).pack(side="left")
        ttk.Button(actions, text="Gỡ chặn đã chọn", command=self.unblock_selected).pack(side="left", padx=6)
        ttk.Button(actions, text="Làm mới", command=self.load_blocks).pack(side="left")
        self.blocks_tree = ttk.Treeview(
            blocks_frame,
            columns=("user_id", "full_name"),
            show="headings",
            height=6,
        )
        self.blocks_tree.heading("user_id", text="Mã")
        self.blocks_tree.heading("full_name", text="Họ tên")
        self.blocks_tree.column("user_id", width=90, stretch=False)
        self.blocks_tree.column("full_name", width=260)
        self.blocks_tree.pack(fill="both", expand=True)

    def _request_async(self, method: str, path: str, payload: dict | None, on_success) -> None:
        token = self.token_provider().strip()
        server_url = self.server_url_provider().strip()
        if not token:
            self.status_var.set("Cần Access token hợp lệ để sử dụng M08.")
            return
        if not server_url:
            self.status_var.set("Cần nhập địa chỉ Server.")
            return

        def worker() -> None:
            try:
                result = request_json(server_url, method, path, token, payload)
            except ApiError as exc:
                self._events.put((None, None, str(exc)))
            else:
                self._events.put((on_success, result, None))

        threading.Thread(target=worker, name="m08-http", daemon=True).start()
        self.status_var.set("Đang kết nối Server…")

    def _drain_events(self) -> None:
        while True:
            try:
                callback, result, error = self._events.get_nowait()
            except queue.Empty:
                break
            if error:
                self.status_var.set(error)
            elif callback is not None:
                callback(result)
        if self.winfo_exists():
            self.after(100, self._drain_events)

    def refresh_feed(self) -> None:
        category = self.category_var.get()
        path = query_path(
            "/api/m08/feed",
            category=None if category == "Tất cả" else category,
            limit=50,
            offset=0,
        )
        self._request_async("GET", path, None, self._show_feed)

    def _show_feed(self, response: dict) -> None:
        items = response.get("items")
        if not isinstance(items, list):
            self.status_var.set("Dữ liệu bảng tin từ Server không hợp lệ.")
            return
        self.feed_text.configure(state="normal")
        self.feed_text.delete("1.0", "end")
        if not items:
            self.feed_text.insert("end", "Chưa có nội dung trong phạm vi cộng đồng của bạn.\n")
        for item in items:
            if not isinstance(item, dict):
                continue
            heading = item.get("title") or item.get("category") or item.get("item_type", "Nội dung")
            self.feed_text.insert(
                "end",
                f"{heading} · {item.get('author_name', 'Người dùng')} · "
                f"{item.get('community_name', 'Cộng đồng')}\n",
            )
            self.feed_text.insert("end", f"{item.get('content') or ''}\n")
            if item.get("attachment"):
                self.feed_text.insert("end", f"Tệp: {item['attachment']}\n")
            if item.get("item_type") == "BaiViet":
                self.feed_text.insert(
                    "end",
                    f"Thích: {item.get('likes_count', 0)} · Bình luận: "
                    f"{item.get('comments_count', 0)}\n",
                )
            self.feed_text.insert("end", f"Thời gian: {item.get('created_at', '')}\n")
            self.feed_text.insert("end", "─" * 56 + "\n")
        self.feed_text.configure(state="disabled")
        self.status_var.set(f"Đã tải {len(items)} nội dung.")

    def load_privacy(self) -> None:
        self._request_async("GET", "/api/m08/privacy", None, self._show_privacy)

    def on_session_changed(self) -> None:
        """Reload feed, privacy settings, and block list when auth session changes."""
        if self.token_provider().strip():
            self.load_privacy()
            self.refresh_feed()
            self.load_blocks()
        else:
            self.feed_text.configure(state="normal")
            self.feed_text.delete("1.0", "end")
            self.feed_text.configure(state="disabled")
            self.blocks_tree.delete(*self.blocks_tree.get_children())
            self.status_var.set("Nhập Access token để kết nối API.")

    def _show_privacy(self, response: dict) -> None:
        settings = response.get("settings", {})
        if not isinstance(settings, dict):
            self.status_var.set("Cài đặt quyền riêng tư từ Server không hợp lệ.")
            return
        for key, variable in self.privacy_vars.items():
            value = settings.get(key)
            if value in PRIVACY_LABELS:
                variable.set(PRIVACY_LABELS[value])
            elif value in PRIVACY_CODE_BY_LABEL:
                variable.set(value)
        self.status_var.set("Đã tải cài đặt quyền riêng tư.")

    def save_privacy(self) -> None:
        payload = {
            key: PRIVACY_CODE_BY_LABEL.get(variable.get(), variable.get())
            for key, variable in self.privacy_vars.items()
        }
        self._request_async("PUT", "/api/m08/privacy", payload, self._show_privacy)

    def load_blocks(self) -> None:
        self._request_async("GET", "/api/m08/blocks", None, self._show_blocks)

    def _show_blocks(self, response: dict) -> None:
        items = response.get("items")
        if not isinstance(items, list):
            self.status_var.set("Danh sách chặn từ Server không hợp lệ.")
            return
        self.blocks_tree.delete(*self.blocks_tree.get_children())
        for item in items:
            if not isinstance(item, dict):
                continue
            self.blocks_tree.insert(
                "",
                "end",
                values=(item.get("user_id", ""), item.get("full_name", "")),
            )
        self.status_var.set("Đã tải danh sách chặn.")

    def block_user(self) -> None:
        target_id = self.block_target_var.get().strip()
        if not target_id.isdecimal() or int(target_id) < 1:
            self.status_var.set("Mã người dùng cần chặn phải là số nguyên dương.")
            return
        self._request_async(
            "POST",
            f"/api/m08/block/{path_segment(target_id)}",
            {},
            self._block_updated,
        )

    def unblock_selected(self) -> None:
        selected = self.blocks_tree.selection()
        if not selected:
            self.status_var.set("Chọn một tài khoản trong danh sách để gỡ chặn.")
            return
        target_id = self.blocks_tree.item(selected[0], "values")[0]
        self._request_async(
            "DELETE",
            f"/api/m08/block/{path_segment(target_id)}",
            None,
            self._block_updated,
        )

    def _block_updated(self, response: dict) -> None:
        self.status_var.set("Đã cập nhật danh sách chặn.")
        self.load_blocks()
