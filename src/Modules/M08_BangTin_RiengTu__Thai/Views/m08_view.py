"""Modern Social Feed, Profile Preview, Privacy & Block screens for M08."""
from __future__ import annotations

import queue
import threading
import tkinter as tk
from tkinter import ttk
from typing import Callable

from client_ui import (
    PALETTE,
    UI_FONT,
    FlatButton,
    ReportViolationDialog,
    format_relative_time,
    release_tk_variables,
)
from src.Shared.client_api import ApiError, path_segment, query_path, request_json

PRIVACY_LABELS = {
    "ChiMinhToi": "Chỉ mình tôi",
    "BanBe": "Bạn bè",
    "CongDong": "Cộng đồng cùng cấp đào tạo",
}
PRIVACY_CODE_BY_LABEL = {label: code for code, label in PRIVACY_LABELS.items()}

FEED_CATEGORIES: tuple[tuple[str, str], ...] = (
    ("Tất cả", "Tất cả chủ đề"),
    ("HocTap", "Học tập"),
    ("ChiaSe", "Chia sẻ"),
    ("ThaoLuan", "Thảo luận"),
    ("HoiDap", "Hỏi đáp (Bài viết)"),
    ("Khac", "Khác"),
    ("TaiLieu", "Kho tài liệu"),
    ("CauHoi", "Diễn đàn Q&A"),
    ("SuKien", "Sự kiện Campus"),
    ("HocBong", "Học bổng"),
    ("ThucTap", "Thực tập"),
    ("CLB", "Câu lạc bộ"),
    ("ThongBao", "Thông báo Trường"),
)
FEED_LABEL_TO_CODE = {label: code for code, label in FEED_CATEGORIES}
FEED_CODE_TO_LABEL = {code: label for code, label in FEED_CATEGORIES}

POST_COMPOSER_CATEGORIES: tuple[tuple[str, str], ...] = (
    ("HocTap", "Học tập"),
    ("ChiaSe", "Chia sẻ"),
    ("ThaoLuan", "Thảo luận"),
    ("HoiDap", "Hỏi đáp"),
    ("Khac", "Khác"),
)
POST_CAT_LABEL_TO_CODE = {label: code for code, label in POST_COMPOSER_CATEGORIES}

ITEM_TYPE_BADGES: dict[str, tuple[str, str, str]] = {
    "BaiViet": ("📝 Bài viết", "#eff6ff", "#1d4ed8"),
    "TaiLieu": ("📚 Tài liệu", "#ecfdf5", "#047857"),
    "CauHoi": ("❓ Hỏi đáp Q&A", "#fef3c7", "#b45309"),
    "TinTruong": ("🎓 Tin Campus", "#eef2ff", "#4338ca"),
}


class _CommentsDialog(tk.Toplevel):
    """Modal comments drawer for a BaiViet directly from the M08 Social Feed."""

    def __init__(
        self,
        parent,
        *,
        post_id: int,
        author_name: str,
        server_url_provider: Callable[[], str],
        token_provider: Callable[[], str],
        get_current_user: Callable[[], dict | None],
        on_count_changed: Callable[[int], None] | None = None,
    ):
        super().__init__(parent)
        self.title(f"💬 Bình luận bài viết của {author_name}")
        self.geometry("560x480")
        self.minsize(460, 380)
        self.configure(bg=PALETTE["bg_card"], padx=14, pady=12)

        self._post_id = post_id
        self._server_url_provider = server_url_provider
        self._token_provider = token_provider
        self._get_current_user = get_current_user
        self._on_count_changed = on_count_changed
        self._comments: list[dict] = []

        hdr = tk.Frame(self, bg=PALETTE["bg_card"])
        hdr.pack(fill="x", pady=(0, 8))
        tk.Label(
            hdr,
            text=f"Bình luận · Bài viết của {author_name}",
            bg=PALETTE["bg_card"],
            fg=PALETTE["text_main"],
            font=(UI_FONT, 12, "bold"),
        ).pack(side="left")
        self.status_lbl = tk.Label(
            hdr,
            text="Đang tải...",
            bg=PALETTE["bg_card"],
            fg=PALETTE["text_muted"],
            font=(UI_FONT, 9),
        )
        self.status_lbl.pack(side="right")

        list_wrap = tk.Frame(
            self,
            bg=PALETTE["bg_subtle"],
            highlightthickness=1,
            highlightbackground=PALETTE["border"],
        )
        list_wrap.pack(fill="both", expand=True)

        self.canvas = tk.Canvas(list_wrap, bg=PALETTE["bg_subtle"], highlightthickness=0)
        sb = ttk.Scrollbar(list_wrap, orient="vertical", command=self.canvas.yview)
        self.items_frame = tk.Frame(self.canvas, bg=PALETTE["bg_subtle"], padx=8, pady=8)
        self._win_id = self.canvas.create_window((0, 0), window=self.items_frame, anchor="nw")
        self.canvas.configure(yscrollcommand=sb.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.items_frame.bind("<Configure>", lambda _e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self._win_id, width=e.width))

        composer = tk.Frame(self, bg=PALETTE["bg_card"])
        composer.pack(fill="x", pady=(10, 0))
        self.input_var = tk.StringVar()
        entry = ttk.Entry(composer, textvariable=self.input_var)
        entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
        entry.bind("<Return>", lambda _e: self._send_comment())
        FlatButton(
            composer,
            "Gửi bình luận",
            self._send_comment,
            bg=PALETTE["primary"],
            hover_bg=PALETTE["primary_hover"],
            padx=12,
            pady=6,
        ).pack(side="left")

        self.transient(parent)
        self._load_comments()

    def _run_api(self, method: str, path: str, payload: dict | None, on_ok) -> None:
        tok = self._token_provider().strip()
        base = self._server_url_provider().strip()
        if not tok or not base:
            self.status_lbl.configure(text="Chưa đăng nhập.", fg=PALETTE["danger"])
            return

        def worker():
            try:
                res = request_json(base, method, path, tok, payload)
                err = None
            except ApiError as exc:
                res, err = None, str(exc)

            def apply():
                if not self.winfo_exists():
                    return
                if err:
                    self.status_lbl.configure(text=err, fg=PALETTE["danger"])
                else:
                    on_ok(res)

            try:
                self.after(0, apply)
            except tk.TclError:
                pass

        threading.Thread(target=worker, daemon=True).start()

    def _load_comments(self) -> None:
        self._run_api("GET", f"/api/m03/posts/{self._post_id}/comments", None, self._render_comments)

    def _render_comments(self, resp: dict) -> None:
        items = resp.get("items") or []
        self._comments = items
        for child in self.items_frame.winfo_children():
            child.destroy()

        me = self._get_current_user() or {}
        my_id = me.get("MaNguoiDung")

        if not items:
            tk.Label(
                self.items_frame,
                text="Chưa có bình luận nào. Hãy mở đầu cuộc thảo luận!",
                bg=PALETTE["bg_subtle"],
                fg=PALETTE["text_muted"],
                font=(UI_FONT, 10),
                pady=18,
            ).pack()
        else:
            for c in items:
                card = tk.Frame(
                    self.items_frame,
                    bg=PALETTE["bg_card"],
                    highlightthickness=1,
                    highlightbackground=PALETTE["border"],
                    padx=10,
                    pady=8,
                )
                card.pack(fill="x", pady=4)
                top = tk.Frame(card, bg=PALETTE["bg_card"])
                top.pack(fill="x")
                tk.Label(
                    top,
                    text=c.get("TenNguoiBinhLuan") or f"Thành viên #{c.get('MaNguoiDung', '')}",
                    bg=PALETTE["bg_card"],
                    fg=PALETTE["text_main"],
                    font=(UI_FONT, 10, "bold"),
                ).pack(side="left")
                tk.Label(
                    top,
                    text=f" · {format_relative_time(c.get('NgayTao'))}",
                    bg=PALETTE["bg_card"],
                    fg=PALETTE["text_light"],
                    font=(UI_FONT, 9),
                ).pack(side="left")

                cid = c.get("MaBinhLuan")
                if my_id and c.get("MaNguoiDung") == my_id and cid:
                    del_lbl = tk.Label(
                        top,
                        text="Xóa",
                        bg=PALETTE["bg_card"],
                        fg=PALETTE["danger"],
                        font=(UI_FONT, 9, "bold"),
                        cursor="hand2",
                    )
                    del_lbl.pack(side="right")
                    del_lbl.bind("<Button-1>", lambda _e, comment_id=cid: self._delete_comment(comment_id))

                tk.Label(
                    card,
                    text=c.get("NoiDung") or "",
                    bg=PALETTE["bg_card"],
                    fg=PALETTE["text_main"],
                    font=(UI_FONT, 10),
                    wraplength=470,
                    justify="left",
                    anchor="w",
                ).pack(fill="x", pady=(4, 0))

        self.status_lbl.configure(text=f"{len(items)} bình luận", fg=PALETTE["text_muted"])
        if callable(self._on_count_changed):
            self._on_count_changed(len(items))

    def _send_comment(self) -> None:
        text = self.input_var.get().strip()
        if not text:
            return
        self.status_lbl.configure(text="Đang gửi...", fg=PALETTE["text_muted"])

        def on_ok(_resp):
            self.input_var.set("")
            self._load_comments()

        self._run_api("POST", f"/api/m03/posts/{self._post_id}/comments", {"noi_dung": text}, on_ok)

    def _delete_comment(self, comment_id: int) -> None:
        self.status_lbl.configure(text="Đang xóa...", fg=PALETTE["text_muted"])
        self._run_api(
            "DELETE",
            f"/api/m03/posts/{self._post_id}/comments/{comment_id}",
            None,
            lambda _resp: self._load_comments(),
        )


class _UserProfileDialog(tk.Toplevel):
    """Public student profile card using GET /api/m08/users/{id}/profile."""

    def __init__(
        self,
        parent,
        *,
        user_id: int,
        fallback_name: str,
        server_url_provider: Callable[[], str],
        token_provider: Callable[[], str],
        on_open_chat: Callable[[str, int, str], None] | None = None,
        on_blocked: Callable[[], None] | None = None,
    ):
        super().__init__(parent)
        self.title(f"👤 Hồ sơ — {fallback_name}")
        self.resizable(False, False)
        self.configure(bg=PALETTE["bg_card"], padx=18, pady=16)

        self._user_id = user_id
        self._fallback_name = fallback_name
        self._server_url_provider = server_url_provider
        self._token_provider = token_provider
        self._on_open_chat = on_open_chat
        self._on_blocked = on_blocked

        self.name_lbl = tk.Label(
            self,
            text=fallback_name,
            bg=PALETTE["bg_card"],
            fg=PALETTE["text_main"],
            font=(UI_FONT, 14, "bold"),
        )
        self.name_lbl.pack(anchor="w")

        self.meta_lbl = tk.Label(
            self,
            text="Đang tải hồ sơ sinh viên...",
            bg=PALETTE["bg_card"],
            fg=PALETTE["text_muted"],
            font=(UI_FONT, 10),
            justify="left",
            wraplength=400,
        )
        self.meta_lbl.pack(anchor="w", pady=(6, 12))

        self.feedback_lbl = tk.Label(
            self,
            text="",
            bg=PALETTE["bg_card"],
            fg=PALETTE["primary"],
            font=(UI_FONT, 9, "bold"),
            wraplength=400,
            justify="left",
        )
        self.feedback_lbl.pack(anchor="w", pady=(0, 8))

        actions = tk.Frame(self, bg=PALETTE["bg_card"])
        actions.pack(fill="x")
        if callable(on_open_chat):
            FlatButton(
                actions,
                "💬 Nhắn tin",
                self._chat_now,
                bg=PALETTE["primary"],
                hover_bg=PALETTE["primary_hover"],
                padx=12,
                pady=6,
            ).pack(side="left", padx=(0, 6))
        FlatButton(
            actions,
            "➕ Kết bạn",
            self._add_friend,
            bg=PALETTE["student_soft"],
            hover_bg="#dbeafe",
            fg=PALETTE["primary"],
            border_color="#bfdbfe",
            padx=12,
            pady=6,
        ).pack(side="left", padx=(0, 6))
        FlatButton(
            actions,
            "🚫 Chặn",
            self._block_now,
            bg=PALETTE["danger_bg"],
            hover_bg="#fecaca",
            fg=PALETTE["danger"],
            padx=12,
            pady=6,
        ).pack(side="left", padx=(0, 6))
        FlatButton(
            actions,
            "Đóng",
            self.destroy,
            bg="#e2e8f0",
            hover_bg="#cbd5e1",
            fg=PALETTE["text_main"],
            padx=12,
            pady=6,
        ).pack(side="right")

        self.transient(parent)
        self._load_profile()

    def _run_api(self, method: str, path: str, payload: dict | None, on_ok) -> None:
        tok = self._token_provider().strip()
        base = self._server_url_provider().strip()
        if not tok or not base:
            return

        def worker():
            try:
                res = request_json(base, method, path, tok, payload)
                err = None
            except ApiError as exc:
                res, err = None, str(exc)

            def apply():
                if not self.winfo_exists():
                    return
                if err:
                    self.feedback_lbl.configure(text=err, fg=PALETTE["danger"])
                else:
                    on_ok(res)

            try:
                self.after(0, apply)
            except tk.TclError:
                pass

        threading.Thread(target=worker, daemon=True).start()

    def _load_profile(self) -> None:
        def on_ok(resp: dict):
            prof = resp.get("profile") or {}
            full_name = prof.get("HoTen") or self._fallback_name
            self._fallback_name = full_name
            self.name_lbl.configure(text=full_name)
            lines = []
            if prof.get("MaSinhVien"):
                lines.append(f"MSSV: {prof['MaSinhVien']}")
            if prof.get("TenLop"):
                lines.append(f"Lớp sinh hoạt: {prof['TenLop']}")
            email = prof.get("Email")
            phone = prof.get("SoDienThoai")
            lines.append(f"Email: {email if email else 'Đã ẩn theo quyền riêng tư'}")
            lines.append(f"Số điện thoại: {phone if phone else 'Đã ẩn theo quyền riêng tư'}")
            if prof.get("GioiThieu"):
                lines.append(f"\nGiới thiệu: {prof['GioiThieu']}")
            self.meta_lbl.configure(text="\n".join(lines))

        self._run_api("GET", f"/api/m08/users/{self._user_id}/profile", None, on_ok)

    def _chat_now(self) -> None:
        if callable(self._on_open_chat):
            self._on_open_chat("user", self._user_id, self._fallback_name)
            self.destroy()

    def _add_friend(self) -> None:
        self._run_api(
            "POST",
            "/api/m03/friends/request",
            {"ma_nguoi_nhan": self._user_id},
            lambda r: self.feedback_lbl.configure(
                text=r.get("message", "Đã gửi lời mời kết bạn."),
                fg=PALETTE["success"],
            ),
        )

    def _block_now(self) -> None:
        def on_ok(_r):
            self.feedback_lbl.configure(text="Đã chặn người dùng này.", fg=PALETTE["success"])
            if callable(self._on_blocked):
                self._on_blocked()
            self.destroy()

        self._run_api("POST", f"/api/m08/block/{self._user_id}", {}, on_ok)


class Module08View(ttk.Frame):
    """Social card-based News Feed, Quick Composer, Privacy, and Block UI for M08."""

    def __init__(
        self,
        parent,
        server_url: str = "",
        token_provider: Callable[[], str] | None = None,
        server_url_provider: Callable[[], str] | None = None,
        get_current_user: Callable[[], dict | None] | None = None,
        on_open_chat: Callable[[str, int, str], None] | None = None,
        on_open_page: Callable[[str], None] | None = None,
        embedded_shell: bool = False,
    ):
        super().__init__(parent, padding=10)
        self.server_url = server_url
        self.token_provider = token_provider or (lambda: "")
        self.server_url_provider = server_url_provider or (lambda: self.server_url)
        self._get_current_user = get_current_user or (lambda: None)
        self._on_open_chat = on_open_chat
        self._on_open_page = on_open_page
        self._embedded_shell = embedded_shell

        self._events: queue.Queue = queue.Queue()
        self._session_seq = 0
        self._communities: list[dict] = []
        self._feed_items: list[dict] = []
        self._search_users_data: list[dict] = []
        self._drain_after_id: str | None = None

        self._build_ui()
        self.bind("<Destroy>", self._on_destroy_event)
        self._drain_after_id = self.after(100, self._drain_events)
        if self.token_provider().strip():
            self.on_session_changed()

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
        while not self._events.empty():
            try:
                self._events.get_nowait()
            except queue.Empty:
                break
        release_tk_variables(self)

    def destroy(self) -> None:
        self._cleanup_resources()
        super().destroy()

    def _build_ui(self) -> None:
        self.status_var = tk.StringVar(value="Chào mừng đến Bảng tin StudentLife")

        self.tabs = ttk.Notebook(self)
        self.tabs.pack(fill="both", expand=True)
        self.feed_tab = ttk.Frame(self.tabs, padding=8)
        self.privacy_tab = ttk.Frame(self.tabs, padding=10)
        self.tabs.add(self.feed_tab, text="🏠 Bảng tin Cộng đồng")
        self.tabs.add(self.privacy_tab, text="🔒 Quyền riêng tư & Chặn")
        self._build_feed()
        self._build_privacy()

    def _build_feed(self) -> None:
        # 1. Quick Post Composer Card
        composer_card = tk.Frame(
            self.feed_tab,
            bg=PALETTE["bg_card"],
            highlightthickness=1,
            highlightbackground=PALETTE["border"],
            padx=12,
            pady=10,
        )
        composer_card.pack(fill="x", pady=(0, 10))

        tk.Label(
            composer_card,
            text="✍️ Đăng bài nhanh lên cộng đồng",
            bg=PALETTE["bg_card"],
            fg=PALETTE["text_main"],
            font=(UI_FONT, 10, "bold"),
        ).pack(anchor="w", pady=(0, 6))

        self.composer_text = tk.Text(
            composer_card,
            height=3,
            wrap="word",
            bg=PALETTE["bg_subtle"],
            fg=PALETTE["text_main"],
            font=(UI_FONT, 10),
            relief="solid",
            bd=1,
            highlightthickness=0,
            padx=8,
            pady=6,
        )
        self.composer_text.pack(fill="x", pady=(0, 8))

        comp_bar = tk.Frame(composer_card, bg=PALETTE["bg_card"])
        comp_bar.pack(fill="x")
        tk.Label(comp_bar, text="Đăng vào:", bg=PALETTE["bg_card"], fg=PALETTE["text_muted"], font=(UI_FONT, 9)).pack(side="left")
        self.comp_comm_var = tk.StringVar()
        self.comp_comm_cb = ttk.Combobox(comp_bar, textvariable=self.comp_comm_var, state="readonly", width=30)
        self.comp_comm_cb.pack(side="left", padx=(6, 12))

        tk.Label(comp_bar, text="Chủ đề:", bg=PALETTE["bg_card"], fg=PALETTE["text_muted"], font=(UI_FONT, 9)).pack(side="left")
        self.comp_cat_var = tk.StringVar(value=POST_COMPOSER_CATEGORIES[0][1])
        ttk.Combobox(
            comp_bar,
            textvariable=self.comp_cat_var,
            values=[lbl for _, lbl in POST_COMPOSER_CATEGORIES],
            state="readonly",
            width=14,
        ).pack(side="left", padx=(6, 12))

        self.btn_publish = FlatButton(
            comp_bar,
            "Đăng bài ngay",
            self._submit_quick_post,
            bg=PALETTE["primary"],
            hover_bg=PALETTE["primary_hover"],
            font=(UI_FONT, 9, "bold"),
            padx=14,
            pady=6,
        )
        self.btn_publish.pack(side="right")

        # 2. Filter Bar
        controls = tk.Frame(self.feed_tab, bg=PALETTE["bg_card"])
        controls.pack(fill="x", pady=(0, 8))
        tk.Label(
            controls,
            text="Lọc bảng tin:",
            bg=PALETTE["bg_card"],
            fg=PALETTE["text_main"],
            font=(UI_FONT, 9, "bold"),
        ).pack(side="left")
        cat_values = [lbl for _, lbl in FEED_CATEGORIES] if self._embedded_shell else [code for code, _ in FEED_CATEGORIES]
        self.category_var = tk.StringVar(value=cat_values[0])
        self.category_box = ttk.Combobox(
            controls,
            textvariable=self.category_var,
            values=cat_values,
            state="readonly",
            width=22,
        )
        self.category_box.pack(side="left", padx=8)
        self.category_box.bind("<<ComboboxSelected>>", lambda _e: self.refresh_feed())

        FlatButton(
            controls,
            "🔄 Làm mới",
            self.refresh_feed,
            bg=PALETTE["bg_subtle"],
            hover_bg="#e2e8f0",
            fg=PALETTE["text_main"],
            border_color=PALETTE["border_strong"],
            font=(UI_FONT, 9, "bold"),
            padx=10,
            pady=5,
        ).pack(side="left")

        tk.Label(
            controls,
            textvariable=self.status_var,
            bg=PALETTE["bg_card"],
            fg=PALETTE["text_muted"],
            font=(UI_FONT, 9),
        ).pack(side="right")

        # 3. Scrollable Social Cards Viewport
        body = tk.Frame(self.feed_tab, bg=PALETTE["bg_app"])
        body.pack(fill="both", expand=True)

        self.feed_canvas = tk.Canvas(body, bg=PALETTE["bg_app"], highlightthickness=0)
        scrollbar = ttk.Scrollbar(body, orient="vertical", command=self.feed_canvas.yview)
        self.cards_container = tk.Frame(self.feed_canvas, bg=PALETTE["bg_app"], padx=8, pady=8)
        self._canvas_win = self.feed_canvas.create_window((0, 0), window=self.cards_container, anchor="nw")
        self.feed_canvas.configure(yscrollcommand=scrollbar.set)
        self.feed_canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        self.cards_container.bind(
            "<Configure>",
            lambda _e: self.feed_canvas.configure(scrollregion=self.feed_canvas.bbox("all")),
        )
        self.feed_canvas.bind("<Configure>", self._on_canvas_resize)
        self._bind_mousewheel(self.feed_canvas)

        # Compatibility dummy widget (never mapped) in case legacy callers inspect feed_text
        self.feed_text = tk.Text(self, state="disabled", height=1)

    def _on_canvas_resize(self, event) -> None:
        self.feed_canvas.itemconfigure(self._canvas_win, width=event.width)

    def _bind_mousewheel(self, widget: tk.Widget) -> None:
        def _scroll(event):
            try:
                delta = -1 * int(event.delta) if abs(event.delta) < 10 else -1 * int(event.delta / 120)
                self.feed_canvas.yview_scroll(delta, "units")
            except Exception:
                pass

        widget.bind("<Enter>", lambda _e: self.feed_canvas.bind_all("<MouseWheel>", _scroll))
        widget.bind("<Leave>", lambda _e: self.feed_canvas.unbind_all("<MouseWheel>"))

    def _build_privacy(self) -> None:
        settings_frame = ttk.LabelFrame(self.privacy_tab, text="Ai được xem thông tin của bạn", padding=12)
        settings_frame.pack(fill="x", anchor="n")
        self.privacy_vars = {
            "hienSdt": tk.StringVar(value=PRIVACY_LABELS["BanBe"]),
            "hienEmail": tk.StringVar(value=PRIVACY_LABELS["CongDong"]),
            "hienBaiViet": tk.StringVar(value=PRIVACY_LABELS["CongDong"]),
        }
        fields = (
            ("Số điện thoại", "hienSdt"),
            ("Email sinh viên", "hienEmail"),
            ("Bài viết của tôi", "hienBaiViet"),
        )
        for row, (label, key) in enumerate(fields):
            ttk.Label(settings_frame, text=label).grid(row=row, column=0, sticky="w", padx=(0, 14), pady=5)
            ttk.Combobox(
                settings_frame,
                textvariable=self.privacy_vars[key],
                values=tuple(PRIVACY_LABELS.values()),
                state="readonly",
                width=32,
            ).grid(row=row, column=1, sticky="ew", pady=5)
        settings_frame.columnconfigure(1, weight=1)

        settings_buttons = ttk.Frame(settings_frame)
        settings_buttons.grid(row=len(fields), column=0, columnspan=2, sticky="w", pady=(10, 0))
        FlatButton(
            settings_buttons,
            "Lưu cài đặt riêng tư",
            self.save_privacy,
            bg=PALETTE["primary"],
            hover_bg=PALETTE["primary_hover"],
            font=(UI_FONT, 9, "bold"),
            padx=14,
            pady=6,
        ).pack(side="left", padx=(0, 8))
        FlatButton(
            settings_buttons,
            "Tải lại",
            self.load_privacy,
            bg=PALETTE["bg_subtle"],
            hover_bg="#e2e8f0",
            fg=PALETTE["text_main"],
            border_color=PALETTE["border_strong"],
            font=(UI_FONT, 9, "bold"),
            padx=12,
            pady=6,
        ).pack(side="left")

        blocks_frame = ttk.LabelFrame(self.privacy_tab, text="Chặn liên lạc", padding=12)
        blocks_frame.pack(fill="both", expand=True, pady=(12, 0))

        # Search by name / email / MSSV instead of guessing ID
        search_row = ttk.Frame(blocks_frame)
        search_row.pack(fill="x", pady=(0, 8))
        ttk.Label(search_row, text="Tìm người cần chặn (Tên / Email / MSSV):").pack(side="left")
        self.block_search_var = tk.StringVar()
        se = ttk.Entry(search_row, textvariable=self.block_search_var, width=26)
        se.pack(side="left", padx=6)
        se.bind("<Return>", lambda _e: self._search_user_to_block())
        ttk.Button(search_row, text="Tìm", command=self._search_user_to_block).pack(side="left", padx=(0, 8))

        self.block_pick_var = tk.StringVar()
        self.block_pick_cb = ttk.Combobox(search_row, textvariable=self.block_pick_var, state="readonly", width=28)
        self.block_pick_cb.pack(side="left", padx=(0, 6))
        self.block_pick_cb.bind("<<ComboboxSelected>>", self._on_block_pick)

        actions = ttk.Frame(blocks_frame)
        actions.pack(fill="x", pady=(0, 8))
        ttk.Label(actions, text="Hoặc mã người dùng:").pack(side="left")
        self.block_target_var = tk.StringVar()
        ttk.Entry(actions, textvariable=self.block_target_var, width=10).pack(side="left", padx=6)
        FlatButton(
            actions,
            "🚫 Chặn tài khoản",
            self.block_user,
            bg=PALETTE["danger"],
            hover_bg="#b91c1c",
            font=(UI_FONT, 9, "bold"),
            padx=10,
            pady=5,
        ).pack(side="left", padx=(0, 8))
        FlatButton(
            actions,
            "Gỡ chặn đã chọn",
            self.unblock_selected,
            bg=PALETTE["bg_subtle"],
            hover_bg="#e2e8f0",
            fg=PALETTE["text_main"],
            border_color=PALETTE["border_strong"],
            font=(UI_FONT, 9, "bold"),
            padx=10,
            pady=5,
        ).pack(side="left", padx=(0, 8))
        ttk.Button(actions, text="Làm mới", command=self.load_blocks).pack(side="left")

        tree_wrap = ttk.Frame(blocks_frame)
        tree_wrap.pack(fill="both", expand=True)
        self.blocks_tree = ttk.Treeview(
            tree_wrap,
            columns=("user_id", "full_name"),
            show="headings",
            height=6,
        )
        self.blocks_tree.heading("user_id", text="Mã tài khoản")
        self.blocks_tree.heading("full_name", text="Họ và tên")
        self.blocks_tree.column("user_id", width=110, stretch=False)
        self.blocks_tree.column("full_name", width=300)
        sb_blk = ttk.Scrollbar(tree_wrap, orient="vertical", command=self.blocks_tree.yview)
        self.blocks_tree.configure(yscrollcommand=sb_blk.set)
        self.blocks_tree.pack(side="left", fill="both", expand=True)
        sb_blk.pack(side="right", fill="y")

    def _request_async(self, method: str, path: str, payload: dict | None, on_success) -> None:
        token = self.token_provider().strip()
        server_url = self.server_url_provider().strip()
        if not token:
            self.status_var.set("Vui lòng đăng nhập để xem bảng tin.")
            return
        if not server_url:
            self.status_var.set("Chưa cấu hình địa chỉ máy chủ.")
            return

        req_seq = self._session_seq

        def worker() -> None:
            try:
                result = request_json(server_url, method, path, token, payload)
            except ApiError as exc:
                self._events.put((req_seq, None, None, str(exc)))
            else:
                self._events.put((req_seq, on_success, result, None))

        threading.Thread(target=worker, name="m08-http", daemon=True).start()

    def _drain_events(self) -> None:
        while True:
            try:
                req_seq, callback, result, error = self._events.get_nowait()
            except queue.Empty:
                break
            if req_seq != self._session_seq:
                continue
            if error:
                self.status_var.set(error)
            elif callback is not None:
                callback(result)
        if self.winfo_exists():
            self._drain_after_id = self.after(100, self._drain_events)

    def _load_communities(self) -> None:
        def on_ok(resp: dict) -> None:
            flat = resp.get("items") or []
            if not flat and resp.get("roots"):
                stack = list(resp.get("roots") or [])
                while stack:
                    node = stack.pop(0)
                    flat.append(node)
                    stack = list(node.get("children") or []) + stack
            self._communities = [c for c in flat if c.get("TrangThai", "DangHoatDong") == "DangHoatDong"]
            labels = [f"{c.get('TenCongDong', '')} ({c.get('CapDo', '')})" for c in self._communities]
            self.comp_comm_cb["values"] = labels
            me = self._get_current_user() or {}
            my_lop = me.get("MaLop")
            selected_idx = 0
            if my_lop:
                for idx, c in enumerate(self._communities):
                    if c.get("MaCongDong") == my_lop:
                        selected_idx = idx
                        break
            if labels:
                self.comp_comm_cb.current(selected_idx)

        self._request_async("GET", "/api/m02/communities/tree", None, on_ok)

    def _submit_quick_post(self) -> None:
        content = self.composer_text.get("1.0", "end").strip()
        if not content:
            self.status_var.set("Hãy nhập nội dung bài viết trước khi đăng.")
            return
        idx = self.comp_comm_cb.current()
        if not (0 <= idx < len(self._communities)):
            me = self._get_current_user() or {}
            comm_id = me.get("MaLop") or 1
        else:
            comm_id = int(self._communities[idx]["MaCongDong"])
        cat_code = POST_CAT_LABEL_TO_CODE.get(self.comp_cat_var.get(), "HocTap")
        self.btn_publish.set_enabled(False)
        self.status_var.set("Đang đăng bài viết...")

        def on_ok(_resp: dict) -> None:
            self.btn_publish.set_enabled(True)
            self.composer_text.delete("1.0", "end")
            self.status_var.set("Đã đăng bài viết mới thành công!")
            self.refresh_feed()

        def worker() -> None:
            token = self.token_provider().strip()
            base = self.server_url_provider().strip()
            req_seq = self._session_seq
            try:
                res = request_json(
                    base,
                    "POST",
                    "/api/m03/posts",
                    token,
                    {"cong_dong_id": comm_id, "danh_muc": cat_code, "noi_dung": content},
                )
                self._events.put((req_seq, on_ok, res, None))
            except ApiError as exc:
                self._events.put(
                    (
                        req_seq,
                        lambda _r: (self.btn_publish.set_enabled(True), self.status_var.set(str(exc))),
                        {},
                        None,
                    )
                )

        threading.Thread(target=worker, daemon=True).start()

    def refresh_feed(self) -> None:
        selected_label = self.category_var.get()
        cat_code = FEED_LABEL_TO_CODE.get(selected_label, selected_label)
        path = query_path(
            "/api/m08/feed",
            category=None if cat_code in {"", "Tất cả"} else cat_code,
            limit=50,
            offset=0,
        )
        self.status_var.set("Đang tải bảng tin...")
        self._request_async("GET", path, None, self._show_feed)

    def _clear_cards(self) -> None:
        for child in self.cards_container.winfo_children():
            child.destroy()

    def _show_feed(self, response: dict) -> None:
        items = response.get("items")
        if not isinstance(items, list):
            self.status_var.set("Dữ liệu bảng tin từ máy chủ không hợp lệ.")
            return
        self._feed_items = [it for it in items if isinstance(it, dict)]
        self._clear_cards()

        if not self._feed_items:
            empty = tk.Frame(
                self.cards_container,
                bg=PALETTE["bg_card"],
                highlightthickness=1,
                highlightbackground=PALETTE["border"],
                padx=24,
                pady=28,
            )
            empty.pack(fill="x", pady=8)
            tk.Label(
                empty,
                text="Chưa có bài viết hoặc thông báo nào trong mục này.",
                bg=PALETTE["bg_card"],
                fg=PALETTE["text_muted"],
                font=(UI_FONT, 11, "bold"),
            ).pack()
            tk.Label(
                empty,
                text="Hãy chia sẻ một bài viết đầu tiên ở khung phía trên để khởi động cộng đồng!",
                bg=PALETTE["bg_card"],
                fg=PALETTE["text_light"],
                font=(UI_FONT, 9),
            ).pack(pady=(4, 0))
        else:
            for item in self._feed_items:
                self._render_feed_card(item)

        self.feed_canvas.yview_moveto(0.0)
        self.status_var.set(f"Hiển thị {len(self._feed_items)} nội dung mới nhất")

    def _render_feed_card(self, item: dict) -> None:
        card = tk.Frame(
            self.cards_container,
            bg=PALETTE["bg_card"],
            highlightthickness=1,
            highlightbackground=PALETTE["border"],
            padx=14,
            pady=12,
        )
        card.pack(fill="x", pady=(0, 10))

        item_type = item.get("item_type") or "BaiViet"
        item_id = int(item.get("item_id") or 0)
        author_id = item.get("author_id")
        author_name = item.get("author_name") or "Thành viên"
        community_name = item.get("community_name") or "Cộng đồng"
        created_text = format_relative_time(item.get("created_at"))
        category_label = FEED_CODE_TO_LABEL.get(str(item.get("category") or ""), str(item.get("category") or ""))

        # Card Header
        hdr = tk.Frame(card, bg=PALETTE["bg_card"])
        hdr.pack(fill="x")

        initials = "".join(p[0] for p in author_name.split()[:2]).upper() or "SV"
        av = tk.Label(
            hdr,
            text=initials,
            bg=PALETTE["primary"],
            fg="#ffffff",
            font=(UI_FONT, 9, "bold"),
            padx=8,
            pady=5,
            cursor="hand2" if author_id else "arrow",
        )
        av.pack(side="left", padx=(0, 10))

        meta_col = tk.Frame(hdr, bg=PALETTE["bg_card"])
        meta_col.pack(side="left", fill="x", expand=True)
        name_lbl = tk.Label(
            meta_col,
            text=author_name,
            bg=PALETTE["bg_card"],
            fg=PALETTE["text_main"],
            font=(UI_FONT, 10, "bold"),
            cursor="hand2" if author_id else "arrow",
        )
        name_lbl.pack(anchor="w")
        if author_id:
            for w in (av, name_lbl):
                w.bind(
                    "<Button-1>",
                    lambda _e, uid=int(author_id), nm=author_name: self._open_profile(uid, nm),
                )

        sub_parts = [f"🏫 {community_name}"]
        if category_label:
            sub_parts.append(category_label)
        if created_text:
            sub_parts.append(created_text)
        tk.Label(
            meta_col,
            text="  ·  ".join(sub_parts),
            bg=PALETTE["bg_card"],
            fg=PALETTE["text_light"],
            font=(UI_FONT, 8),
        ).pack(anchor="w")

        badge_text, badge_bg, badge_fg = ITEM_TYPE_BADGES.get(item_type, ("📌 Nội dung", "#f1f5f9", "#334155"))
        tk.Label(
            hdr,
            text=badge_text,
            bg=badge_bg,
            fg=badge_fg,
            font=(UI_FONT, 8, "bold"),
            padx=8,
            pady=3,
        ).pack(side="right", anchor="n")

        # Card Title & Content
        title = (item.get("title") or "").strip()
        if title:
            tk.Label(
                card,
                text=title,
                bg=PALETTE["bg_card"],
                fg=PALETTE["text_main"],
                font=(UI_FONT, 11, "bold"),
                wraplength=760,
                justify="left",
                anchor="w",
            ).pack(fill="x", pady=(8, 2))

        content = (item.get("content") or "").strip()
        if content:
            tk.Label(
                card,
                text=content,
                bg=PALETTE["bg_card"],
                fg="#1e293b",
                font=(UI_FONT, 10),
                wraplength=760,
                justify="left",
                anchor="w",
            ).pack(fill="x", pady=(6, 4))

        attachment = (item.get("attachment") or "").strip()
        if attachment:
            tk.Label(
                card,
                text=f"📎 Đính kèm: {attachment}",
                bg=PALETTE["bg_subtle"],
                fg=PALETTE["text_muted"],
                font=(UI_FONT, 9),
                padx=8,
                pady=4,
                anchor="w",
            ).pack(fill="x", pady=(4, 4))

        # Divider + Action Bar
        tk.Frame(card, bg=PALETTE["border"], height=1).pack(fill="x", pady=(8, 8))
        act = tk.Frame(card, bg=PALETTE["bg_card"])
        act.pack(fill="x")

        if item_type == "BaiViet" and item_id:
            liked_state = {"liked": bool(item.get("liked_by_me")), "count": int(item.get("likes_count") or 0)}

            def _like_text() -> str:
                icon = "💙 Đã thích" if liked_state["liked"] else "👍 Thích"
                return f"{icon} ({liked_state['count']})"

            like_btn = FlatButton(
                act,
                _like_text(),
                lambda: None,
                bg=PALETTE["student_soft"] if liked_state["liked"] else PALETTE["bg_subtle"],
                hover_bg="#dbeafe" if liked_state["liked"] else "#e2e8f0",
                fg=PALETTE["primary"] if liked_state["liked"] else PALETTE["text_main"],
                font=(UI_FONT, 9, "bold"),
                padx=10,
                pady=4,
            )

            def _toggle_like(pid=item_id, st=liked_state, btn=like_btn):
                def on_ok(resp: dict):
                    st["liked"] = bool(resp.get("liked", not st["liked"]))
                    if "likes_count" in resp:
                        st["count"] = int(resp["likes_count"])
                    else:
                        st["count"] = max(0, st["count"] + (1 if st["liked"] else -1))
                    btn.set_text(
                        f"{'💙 Đã thích' if st['liked'] else '👍 Thích'} ({st['count']})"
                    )
                    btn.configure_style(
                        bg=PALETTE["student_soft"] if st["liked"] else PALETTE["bg_subtle"],
                        hover_bg="#dbeafe" if st["liked"] else "#e2e8f0",
                        fg=PALETTE["primary"] if st["liked"] else PALETTE["text_main"],
                    )

                self._request_async("POST", f"/api/m03/posts/{pid}/like", {}, on_ok)

            like_btn._command = _toggle_like
            like_btn.pack(side="left", padx=(0, 6))

            cmt_count = int(item.get("comments_count") or 0)
            cmt_btn = FlatButton(
                act,
                f"💬 Bình luận ({cmt_count})",
                lambda: None,
                bg=PALETTE["bg_subtle"],
                hover_bg="#e2e8f0",
                fg=PALETTE["text_main"],
                font=(UI_FONT, 9, "bold"),
                padx=10,
                pady=4,
            )
            cmt_btn._command = lambda pid=item_id, nm=author_name, btn=cmt_btn: _CommentsDialog(
                self,
                post_id=pid,
                author_name=nm,
                server_url_provider=self.server_url_provider,
                token_provider=self.token_provider,
                get_current_user=self._get_current_user,
                on_count_changed=lambda cnt, b=btn: b.set_text(f"💬 Bình luận ({cnt})"),
            )
            cmt_btn.pack(side="left", padx=(0, 6))
        elif callable(self._on_open_page):
            jump_map = {
                "TaiLieu": ("m04", "📚 Mở Kho tài liệu →"),
                "CauHoi": ("m05", "❓ Mở Diễn đàn Q&A →"),
                "TinTruong": ("m07", "🎓 Mở Tin tức Campus →"),
            }
            if item_type in jump_map:
                page_key, btn_lbl = jump_map[item_type]
                FlatButton(
                    act,
                    btn_lbl,
                    lambda k=page_key: self._on_open_page(k),
                    bg=PALETTE["student_soft"],
                    hover_bg="#dbeafe",
                    fg=PALETTE["primary"],
                    font=(UI_FONT, 9, "bold"),
                    padx=10,
                    pady=4,
                ).pack(side="left", padx=(0, 6))

        if author_id:
            FlatButton(
                act,
                "👤 Hồ sơ",
                lambda uid=int(author_id), nm=author_name: self._open_profile(uid, nm),
                bg=PALETTE["bg_subtle"],
                hover_bg="#e2e8f0",
                fg=PALETTE["text_muted"],
                font=(UI_FONT, 9, "bold"),
                padx=10,
                pady=4,
            ).pack(side="left", padx=(0, 6))

        if item_id:
            FlatButton(
                act,
                "🚩 Báo cáo",
                lambda lt=item_type, tid=item_id, nm=author_name: ReportViolationDialog(
                    self,
                    get_server_url=self.server_url_provider,
                    get_token=self.token_provider,
                    loai_noi_dung=lt,
                    id_noi_dung=tid,
                    target_label=f"{badge_text} của {nm} (#{tid})",
                    on_submitted=lambda msg: self.status_var.set(msg),
                ),
                bg=PALETTE["bg_subtle"],
                hover_bg=PALETTE["danger_bg"],
                fg=PALETTE["text_muted"],
                font=(UI_FONT, 9, "bold"),
                padx=10,
                pady=4,
            ).pack(side="right")

    def _open_profile(self, user_id: int, fallback_name: str) -> None:
        _UserProfileDialog(
            self,
            user_id=user_id,
            fallback_name=fallback_name,
            server_url_provider=self.server_url_provider,
            token_provider=self.token_provider,
            on_open_chat=self._on_open_chat,
            on_blocked=lambda: (self.load_blocks(), self.refresh_feed()),
        )

    def _search_user_to_block(self) -> None:
        q = self.block_search_var.get().strip()
        path = query_path("/api/m03/friends/search", q=q, limit=20)

        def on_ok(resp: dict) -> None:
            rows = resp.get("items") or []
            self._search_users_data = rows
            labels = [f"{r.get('HoTen', '')} · {r.get('MaSinhVien') or r.get('Email') or ''}" for r in rows]
            self.block_pick_cb["values"] = labels
            if labels:
                self.block_pick_cb.current(0)
                self._on_block_pick()
                self.status_var.set(f"Tìm thấy {len(rows)} tài khoản phù hợp.")
            else:
                self.block_pick_var.set("")
                self.status_var.set("Không tìm thấy tài khoản nào khớp từ khóa.")

        self._request_async("GET", path, None, on_ok)

    def _on_block_pick(self, _event=None) -> None:
        idx = self.block_pick_cb.current()
        if 0 <= idx < len(self._search_users_data):
            self.block_target_var.set(str(self._search_users_data[idx].get("MaNguoiDung", "")))

    def load_privacy(self) -> None:
        self._request_async("GET", "/api/m08/privacy", None, self._show_privacy)

    def on_session_changed(self) -> None:
        """Reload feed, communities, privacy settings, and block list when auth session changes."""
        self._session_seq += 1
        if self.token_provider().strip():
            self._load_communities()
            self.load_privacy()
            self.refresh_feed()
            self.load_blocks()
        else:
            self._communities = []
            self._feed_items = []
            self._search_users_data = []
            self._clear_cards()
            self.composer_text.delete("1.0", "end")
            self.comp_comm_cb["values"] = []
            self.comp_comm_var.set("")
            self.category_var.set(FEED_CATEGORIES[0][1] if self._embedded_shell else "Tất cả")
            self.block_search_var.set("")
            self.block_pick_var.set("")
            self.block_pick_cb["values"] = []
            self.block_target_var.set("")
            self.blocks_tree.delete(*self.blocks_tree.get_children())
            self.privacy_vars["hienSdt"].set(PRIVACY_LABELS["BanBe"])
            self.privacy_vars["hienEmail"].set(PRIVACY_LABELS["CongDong"])
            self.privacy_vars["hienBaiViet"].set(PRIVACY_LABELS["CongDong"])
            self.status_var.set(
                "Vui lòng đăng nhập để xem bảng tin." if self._embedded_shell else "Nhập Access token để kết nối API."
            )

    def _show_privacy(self, response: dict) -> None:
        settings = response.get("settings", {})
        if not isinstance(settings, dict):
            self.status_var.set("Cài đặt quyền riêng tư từ máy chủ không hợp lệ.")
            return
        for key, variable in self.privacy_vars.items():
            value = settings.get(key)
            if value in PRIVACY_LABELS:
                variable.set(PRIVACY_LABELS[value])
            elif value in PRIVACY_CODE_BY_LABEL:
                variable.set(value)
        self.status_var.set("Đã đồng bộ cài đặt quyền riêng tư.")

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
            self.status_var.set("Danh sách chặn từ máy chủ không hợp lệ.")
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

    def block_user(self) -> None:
        target_id = self.block_target_var.get().strip()
        if not target_id.isdecimal() or int(target_id) < 1:
            self.status_var.set("Hãy chọn người dùng cần chặn hoặc nhập mã số hợp lệ.")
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

    def _block_updated(self, _response: dict) -> None:
        self.block_target_var.set("")
        self.status_var.set("Đã cập nhật danh sách chặn & làm mới bảng tin.")
        self.load_blocks()
        self.refresh_feed()
