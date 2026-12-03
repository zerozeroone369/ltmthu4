"""Minimalist Apple/Threads-style Social Feed, Profile, Privacy & Block UI for M08."""
from __future__ import annotations

import queue
import threading
import tkinter as tk
from tkinter import messagebox, ttk
from typing import Callable

import customtkinter as ctk

from client_ui import (
    PALETTE,
    UI_FONT,
    ReportViolationDialog,
    format_relative_time,
    release_tk_variables,
    ui_font,
)
from src.Shared.tcp_view_client import TCPClientError, tcp_request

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
    "BaiViet": ("Bài viết", "#F4F4F5", "#3F3F46"),
    "TaiLieu": ("Tài liệu", "#F0FDF4", "#15803D"),
    "CauHoi": ("Hỏi đáp", "#FFFBEB", "#B45309"),
    "TinTruong": ("Campus", "#F0F6FC", "#0A66C2"),
}


class _CommentsDialog(ctk.CTkToplevel):
    """Minimalist comments modal for a BaiViet directly from the M08 Social Feed."""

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
        self.title(f"Bình luận — {author_name}")
        self.geometry("540x480")
        self.minsize(440, 360)
        self.configure(fg_color=PALETTE["bg_card"])

        self._post_id = post_id
        self._server_url_provider = server_url_provider
        self._token_provider = token_provider
        self._get_current_user = get_current_user
        self._on_count_changed = on_count_changed

        body = ctk.CTkFrame(self, fg_color=PALETTE["bg_card"])
        body.pack(fill="both", expand=True, padx=18, pady=16)

        hdr = ctk.CTkFrame(body, fg_color="transparent")
        hdr.pack(fill="x", pady=(0, 10))
        ctk.CTkLabel(
            hdr,
            text=f"Bình luận · {author_name}",
            font=ui_font(15, "bold"),
            text_color=PALETTE["text_main"],
        ).pack(side="left")
        self.status_lbl = ctk.CTkLabel(hdr, text="Đang tải...", font=ui_font(11), text_color=PALETTE["text_light"])
        self.status_lbl.pack(side="right")

        self.items_frame = ctk.CTkScrollableFrame(
            body,
            fg_color=PALETTE["bg_canvas"],
            corner_radius=12,
            border_width=1,
            border_color=PALETTE["border"],
        )
        self.items_frame.pack(fill="both", expand=True)

        composer = ctk.CTkFrame(body, fg_color="transparent")
        composer.pack(fill="x", pady=(12, 0))
        self.input_var = tk.StringVar()
        entry = ctk.CTkEntry(
            composer,
            textvariable=self.input_var,
            placeholder_text="Viết bình luận...",
            height=38,
            corner_radius=19,
            fg_color=PALETTE["bg_subtle"],
            border_color=PALETTE["border"],
            text_color=PALETTE["text_main"],
            font=ui_font(12),
        )
        entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
        entry.bind("<Return>", lambda _e: self._send_comment())
        ctk.CTkButton(
            composer,
            text="Gửi",
            command=self._send_comment,
            fg_color=PALETTE["primary"],
            hover_color=PALETTE["primary_hover"],
            text_color="#FFFFFF",
            font=ui_font(12, "bold"),
            corner_radius=19,
            height=38,
            width=74,
        ).pack(side="left")

        self.transient(parent)
        self._load_comments()

    def _run_tcp(self, module: str, action: str, payload: dict | None, on_ok, *, retries: int = 0) -> None:
        tok = self._token_provider().strip()
        base = self._server_url_provider().strip()
        if not tok or not base:
            self.status_lbl.configure(text="Chưa đăng nhập.", text_color=PALETTE["danger"])
            return

        def worker():
            try:
                res = tcp_request(base, module, action, token=tok, payload=payload, retries=retries)
                err = None
            except TCPClientError as exc:
                res, err = None, str(exc)

            def apply():
                if not self.winfo_exists():
                    return
                if err:
                    self.status_lbl.configure(text=err, text_color=PALETTE["danger"])
                else:
                    on_ok(res)

            try:
                self.after(0, apply)
            except tk.TclError:
                pass

        threading.Thread(target=worker, daemon=True).start()

    def _load_comments(self) -> None:
        self._run_tcp("M03", "COMMENT_LIST", {"post_id": self._post_id}, self._render_comments, retries=2)

    def _render_comments(self, resp: dict) -> None:
        items = resp.get("items") or []
        for child in self.items_frame.winfo_children():
            child.destroy()

        me = self._get_current_user() or {}
        my_id = me.get("MaNguoiDung")

        if not items:
            ctk.CTkLabel(
                self.items_frame,
                text="Chưa có bình luận nào.",
                font=ui_font(12),
                text_color=PALETTE["text_light"],
            ).pack(pady=24)
        else:
            for c in items:
                card = ctk.CTkFrame(
                    self.items_frame,
                    fg_color="#FFFFFF",
                    corner_radius=10,
                    border_width=1,
                    border_color=PALETTE["border"],
                )
                card.pack(fill="x", pady=4, padx=2)
                inner = ctk.CTkFrame(card, fg_color="transparent")
                inner.pack(fill="x", padx=12, pady=8)

                top = ctk.CTkFrame(inner, fg_color="transparent")
                top.pack(fill="x")
                ctk.CTkLabel(
                    top,
                    text=c.get("TenNguoiBinhLuan") or f"Thành viên #{c.get('MaNguoiDung', '')}",
                    font=ui_font(12, "bold"),
                    text_color=PALETTE["text_main"],
                ).pack(side="left")
                ctk.CTkLabel(
                    top,
                    text=f"· {format_relative_time(c.get('NgayTao'))}",
                    font=ui_font(11),
                    text_color=PALETTE["text_light"],
                ).pack(side="left", padx=(6, 0))

                cid = c.get("MaBinhLuan")
                if my_id and c.get("MaNguoiDung") == my_id and cid:
                    ctk.CTkButton(
                        top,
                        text="Xóa",
                        command=lambda comment_id=cid: self._delete_comment(comment_id),
                        fg_color="transparent",
                        hover_color=PALETTE["danger_bg"],
                        text_color=PALETTE["danger"],
                        font=ui_font(11, "bold"),
                        height=22,
                        width=44,
                        corner_radius=6,
                    ).pack(side="right")

                ctk.CTkLabel(
                    inner,
                    text=c.get("NoiDung") or "",
                    font=ui_font(12),
                    text_color=PALETTE["text_main"],
                    wraplength=440,
                    justify="left",
                    anchor="w",
                ).pack(fill="x", pady=(4, 0))

        self.status_lbl.configure(text=f"{len(items)} bình luận", text_color=PALETTE["text_light"])
        if callable(self._on_count_changed):
            self._on_count_changed(len(items))

    def _send_comment(self) -> None:
        text = self.input_var.get().strip()
        if not text:
            return
        self.status_lbl.configure(text="Đang gửi...", text_color=PALETTE["text_muted"])

        def on_ok(_resp):
            self.input_var.set("")
            self._load_comments()

        self._run_tcp("M03", "COMMENT_CREATE", {"post_id": self._post_id, "noi_dung": text}, on_ok)

    def _delete_comment(self, comment_id: int) -> None:
        self._run_tcp(
            "M03",
            "COMMENT_DELETE",
            {"post_id": self._post_id, "comment_id": comment_id},
            lambda _resp: self._load_comments(),
        )


class _UserProfileDialog(ctk.CTkToplevel):
    """Minimalist public student profile card using TCP command M08.USER_PROFILE."""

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
        self.title(f"Hồ sơ — {fallback_name}")
        self.resizable(False, False)
        self.configure(fg_color=PALETTE["bg_card"])

        self._user_id = user_id
        self._fallback_name = fallback_name
        self._server_url_provider = server_url_provider
        self._token_provider = token_provider
        self._on_open_chat = on_open_chat
        self._on_blocked = on_blocked

        body = ctk.CTkFrame(self, fg_color=PALETTE["bg_card"])
        body.pack(fill="both", expand=True, padx=22, pady=20)

        hdr = ctk.CTkFrame(body, fg_color="transparent")
        hdr.pack(fill="x", pady=(0, 12))
        initials = "".join(p[0] for p in fallback_name.split()[:2]).upper() or "SV"
        ctk.CTkLabel(
            hdr,
            text=initials,
            fg_color=PALETTE["primary"],
            text_color="#FFFFFF",
            font=ui_font(15, "bold"),
            corner_radius=999,
            width=44,
            height=44,
        ).pack(side="left", padx=(0, 12))
        self.name_lbl = ctk.CTkLabel(hdr, text=fallback_name, font=ui_font(17, "bold"), text_color=PALETTE["text_main"])
        self.name_lbl.pack(side="left")

        self.meta_lbl = ctk.CTkLabel(
            body,
            text="Đang tải hồ sơ...",
            font=ui_font(12),
            text_color=PALETTE["text_muted"],
            justify="left",
            wraplength=380,
            anchor="w",
        )
        self.meta_lbl.pack(fill="x", pady=(0, 12))

        self.feedback_lbl = ctk.CTkLabel(
            body,
            text="",
            font=ui_font(12, "bold"),
            text_color=PALETTE["accent"],
            wraplength=380,
            justify="left",
        )
        self.feedback_lbl.pack(anchor="w", pady=(0, 10))

        actions = ctk.CTkFrame(body, fg_color="transparent")
        actions.pack(fill="x")
        if callable(on_open_chat):
            ctk.CTkButton(
                actions,
                text="Nhắn tin",
                command=self._chat_now,
                fg_color=PALETTE["primary"],
                hover_color=PALETTE["primary_hover"],
                text_color="#FFFFFF",
                font=ui_font(12, "bold"),
                corner_radius=9,
                height=34,
                width=92,
            ).pack(side="left", padx=(0, 6))
        ctk.CTkButton(
            actions,
            text="Kết bạn",
            command=self._add_friend,
            fg_color=PALETTE["bg_subtle"],
            hover_color=PALETTE["bg_hover"],
            text_color=PALETTE["text_main"],
            border_width=1,
            border_color=PALETTE["border"],
            font=ui_font(12, "bold"),
            corner_radius=9,
            height=34,
            width=86,
        ).pack(side="left", padx=(0, 6))
        ctk.CTkButton(
            actions,
            text="Chặn",
            command=self._block_now,
            fg_color=PALETTE["danger_bg"],
            hover_color="#FEE2E2",
            text_color=PALETTE["danger"],
            font=ui_font(12, "bold"),
            corner_radius=9,
            height=34,
            width=68,
        ).pack(side="left", padx=(0, 6))
        ctk.CTkButton(
            actions,
            text="Đóng",
            command=self.destroy,
            fg_color="transparent",
            hover_color=PALETTE["bg_subtle"],
            text_color=PALETTE["text_muted"],
            font=ui_font(12),
            corner_radius=9,
            height=34,
            width=64,
        ).pack(side="right")

        self.transient(parent)
        self._load_profile()

    def _run_tcp(self, module: str, action: str, payload: dict | None, on_ok, *, retries: int = 0) -> None:
        tok = self._token_provider().strip()
        base = self._server_url_provider().strip()
        if not tok or not base:
            return

        def worker():
            try:
                res = tcp_request(base, module, action, token=tok, payload=payload, retries=retries)
                err = None
            except TCPClientError as exc:
                res, err = None, str(exc)

            def apply():
                if not self.winfo_exists():
                    return
                if err:
                    self.feedback_lbl.configure(text=err, text_color=PALETTE["danger"])
                else:
                    on_ok(res)

            try:
                self.after(0, apply)
            except tk.TclError:
                pass

        threading.Thread(target=worker, daemon=True).start()

    def _load_profile(self) -> None:
        def on_ok(resp: dict):
            prof = resp.get("profile") if isinstance(resp.get("profile"), dict) else (resp if isinstance(resp, dict) else {})
            full_name = prof.get("full_name") or prof.get("HoTen") or self._fallback_name
            self._fallback_name = full_name
            self.name_lbl.configure(text=full_name)
            lines = []
            mssv = prof.get("student_code") or prof.get("MaSinhVien")
            if mssv:
                lines.append(f"MSSV: {mssv}")
            lop = prof.get("class_name") or prof.get("TenLop")
            if lop:
                lines.append(f"Lớp sinh hoạt: {lop}")
            email = prof.get("email") if "email" in prof else prof.get("Email")
            phone = prof.get("phone") if "phone" in prof else prof.get("SoDienThoai")
            lines.append(f"Email: {email if email else 'Đã ẩn theo quyền riêng tư'}")
            lines.append(f"Số điện thoại: {phone if phone else 'Đã ẩn theo quyền riêng tư'}")
            bio = prof.get("bio") or prof.get("GioiThieu")
            if bio:
                lines.append(f"\nGiới thiệu: {bio}")
            self.meta_lbl.configure(text="\n".join(lines))

        self._run_tcp("M08", "USER_PROFILE", {"target_id": self._user_id}, on_ok, retries=2)

    def _chat_now(self) -> None:
        if callable(self._on_open_chat):
            self._on_open_chat("user", self._user_id, self._fallback_name)
            self.destroy()

    def _add_friend(self) -> None:
        self._run_tcp(
            "M03",
            "FRIEND_REQUEST",
            {"ma_nguoi_nhan": self._user_id},
            lambda r: self.feedback_lbl.configure(
                text=r.get("message", "Đã gửi lời mời kết bạn."),
                text_color=PALETTE["success"],
            ),
        )

    def _block_now(self) -> None:
        if not messagebox.askyesno(
            "Xác nhận chặn liên lạc",
            f"Bạn có chắc muốn chặn '{self._fallback_name}'?\nQuan hệ bạn bè (nếu có) sẽ bị hủy và hai bên không còn thấy bài viết của nhau.",
            parent=self,
        ):
            return

        def on_ok(_r):
            if callable(self._on_blocked):
                self._on_blocked()
            self.destroy()

        self._run_tcp("M08", "BLOCK_ADD", {"target_id": self._user_id}, on_ok)


class _EditPostDialog(ctk.CTkToplevel):
    """Minimalist inline modal for editing a student's own post (TCP M03.POST_UPDATE)."""

    def __init__(
        self,
        parent,
        *,
        post_id: int,
        initial_content: str,
        initial_category: str,
        server_url_provider: Callable[[], str],
        token_provider: Callable[[], str],
        on_saved: Callable[[], None] | None = None,
    ):
        super().__init__(parent)
        self.title(f"Chỉnh sửa bài viết #{post_id}")
        self.geometry("520x310")
        self.minsize(420, 260)
        self.configure(fg_color=PALETTE["bg_card"])

        self._post_id = post_id
        self._server_url_provider = server_url_provider
        self._token_provider = token_provider
        self._on_saved = on_saved

        body = ctk.CTkFrame(self, fg_color=PALETTE["bg_card"])
        body.pack(fill="both", expand=True, padx=20, pady=18)

        ctk.CTkLabel(
            body,
            text=f"Chỉnh sửa bài viết #{post_id}",
            font=ui_font(15, "bold"),
            text_color=PALETTE["text_main"],
            anchor="w",
        ).pack(fill="x", pady=(0, 10))

        cat_row = ctk.CTkFrame(body, fg_color="transparent")
        cat_row.pack(fill="x", pady=(0, 8))
        ctk.CTkLabel(cat_row, text="Chủ đề:", font=ui_font(12, "bold"), text_color=PALETTE["text_muted"]).pack(side="left")
        default_lbl = next(
            (lbl for code, lbl in POST_COMPOSER_CATEGORIES if code == initial_category),
            POST_COMPOSER_CATEGORIES[0][1],
        )
        self.cat_var = tk.StringVar(value=default_lbl)
        ctk.CTkOptionMenu(
            cat_row,
            variable=self.cat_var,
            values=[lbl for _, lbl in POST_COMPOSER_CATEGORIES],
            fg_color=PALETTE["bg_subtle"],
            button_color=PALETTE["bg_hover"],
            button_hover_color=PALETTE["border_strong"],
            text_color=PALETTE["text_main"],
            dropdown_fg_color="#FFFFFF",
            dropdown_hover_color=PALETTE["bg_subtle"],
            dropdown_text_color=PALETTE["text_main"],
            corner_radius=8,
            height=30,
            width=140,
            font=ui_font(12),
        ).pack(side="left", padx=(8, 0))

        self.txt = ctk.CTkTextbox(
            body,
            height=120,
            corner_radius=10,
            fg_color=PALETTE["bg_subtle"],
            border_width=1,
            border_color=PALETTE["border"],
            text_color=PALETTE["text_main"],
            font=ui_font(13),
        )
        self.txt.pack(fill="both", expand=True, pady=(0, 10))
        self.txt.insert("1.0", initial_content)

        foot = ctk.CTkFrame(body, fg_color="transparent")
        foot.pack(fill="x")
        self.err_lbl = ctk.CTkLabel(foot, text="", font=ui_font(11), text_color=PALETTE["danger"])
        self.err_lbl.pack(side="left")
        self.save_btn = ctk.CTkButton(
            foot,
            text="Lưu thay đổi",
            command=self._submit,
            fg_color=PALETTE["student_accent"],
            hover_color=PALETTE["accent_hover"],
            text_color="#FFFFFF",
            font=ui_font(12, "bold"),
            corner_radius=8,
            height=34,
            width=110,
        )
        self.save_btn.pack(side="right")
        ctk.CTkButton(
            foot,
            text="Hủy",
            command=self.destroy,
            fg_color="transparent",
            hover_color=PALETTE["bg_subtle"],
            text_color=PALETTE["text_muted"],
            font=ui_font(12),
            corner_radius=8,
            height=34,
            width=64,
        ).pack(side="right", padx=(0, 8))

        self.transient(parent)

    def _submit(self) -> None:
        content = self.txt.get("1.0", "end").strip()
        if not content:
            self.err_lbl.configure(text="Nội dung bài viết không được để trống.")
            return
        cat_code = POST_CAT_LABEL_TO_CODE.get(self.cat_var.get(), "HocTap")
        tok = self._token_provider().strip()
        base = self._server_url_provider().strip()
        self.save_btn.configure(state="disabled")
        self.err_lbl.configure(text="Đang lưu...", text_color=PALETTE["text_muted"])

        def worker():
            try:
                tcp_request(
                    base,
                    "M03",
                    "POST_UPDATE",
                    token=tok,
                    payload={"post_id": self._post_id, "noi_dung": content, "danh_muc": cat_code},
                )
                err = None
            except TCPClientError as exc:
                err = str(exc)

            def apply():
                if not self.winfo_exists():
                    return
                if err:
                    self.save_btn.configure(state="normal")
                    self.err_lbl.configure(text=err, text_color=PALETTE["danger"])
                else:
                    if callable(self._on_saved):
                        self._on_saved()
                    self.destroy()

            try:
                self.after(0, apply)
            except tk.TclError:
                pass

        threading.Thread(target=worker, daemon=True).start()


class Module08View(ttk.Frame):
    """Minimalist Apple/Threads-style Social Feed, Quick Composer & Privacy screen for M08."""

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
        super().__init__(parent)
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
        self._my_posts_items: list[dict] = []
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
        self.status_var = tk.StringVar(
            value="" if self._embedded_shell else "Nhập Access token để kết nối API."
        )

        root_bg = ctk.CTkFrame(self, fg_color=PALETTE["bg_canvas"], corner_radius=0)
        root_bg.pack(fill="both", expand=True)

        # Clean Sub-navigation Bar (Segmented pill switch)
        subbar = ctk.CTkFrame(root_bg, fg_color=PALETTE["bg_app"], corner_radius=0)
        subbar.pack(fill="x")
        sub_inner = ctk.CTkFrame(subbar, fg_color="transparent")
        sub_inner.pack(fill="x", padx=22, pady=10)

        self.tab_segment = ctk.CTkSegmentedButton(
            sub_inner,
            values=["Bảng tin", "Bài viết của tôi", "Riêng tư & Chặn"],
            command=self._switch_subtab,
            fg_color=PALETTE["bg_subtle"],
            selected_color="#FFFFFF",
            selected_hover_color="#FFFFFF",
            unselected_color=PALETTE["bg_subtle"],
            unselected_hover_color=PALETTE["bg_hover"],
            text_color=PALETTE["text_main"],
            corner_radius=9,
            height=32,
            width=370,
            font=ui_font(12, "bold"),
        )
        self.tab_segment.set("Bảng tin")
        self.tab_segment.pack(side="left")

        ctk.CTkLabel(
            sub_inner,
            textvariable=self.status_var,
            font=ui_font(11),
            text_color=PALETTE["text_light"],
        ).pack(side="right")

        ctk.CTkFrame(root_bg, fg_color=PALETTE["border"], height=1, corner_radius=0).pack(fill="x")

        self.stage = ctk.CTkFrame(root_bg, fg_color=PALETTE["bg_canvas"], corner_radius=0)
        self.stage.pack(fill="both", expand=True)

        self.feed_tab = ctk.CTkFrame(self.stage, fg_color=PALETTE["bg_canvas"], corner_radius=0)
        self.my_posts_tab = ctk.CTkFrame(self.stage, fg_color=PALETTE["bg_canvas"], corner_radius=0)
        self.privacy_tab = ctk.CTkFrame(self.stage, fg_color=PALETTE["bg_canvas"], corner_radius=0)

        self._build_feed()
        self._build_my_posts()
        self._build_privacy()
        self._switch_subtab("Bảng tin")

    def show_section(self, section: str) -> None:
        """Switch subtab cleanly from sidebar ('feed' | 'my_posts' | 'privacy')."""
        mapping = {
            "feed": "Bảng tin",
            "my_posts": "Bài viết của tôi",
            "privacy": "Riêng tư & Chặn",
        }
        name = mapping.get(section, "Bảng tin")
        try:
            self.tab_segment.set(name)
        except Exception:
            pass
        self._switch_subtab(name)

    def _switch_subtab(self, name: str) -> None:
        for tab in (self.feed_tab, self.my_posts_tab, self.privacy_tab):
            tab.pack_forget()
        if name == "Riêng tư & Chặn":
            self.privacy_tab.pack(fill="both", expand=True)
        elif name == "Bài viết của tôi":
            self.my_posts_tab.pack(fill="both", expand=True)
            if self.token_provider().strip():
                self.refresh_my_posts()
        else:
            self.feed_tab.pack(fill="both", expand=True)

    def _build_feed(self) -> None:
        # 2-column Editorial Layout: Main Feed (center-left) + Quiet Right Context Rail
        shell = ctk.CTkFrame(self.feed_tab, fg_color="transparent")
        shell.pack(fill="both", expand=True, padx=22, pady=16)

        main_col = ctk.CTkFrame(shell, fg_color="transparent")
        main_col.pack(side="left", fill="both", expand=True)

        rail = ctk.CTkFrame(shell, fg_color="transparent", width=248)
        rail.pack(side="right", fill="y", padx=(18, 0))
        rail.pack_propagate(False)

        # RIGHT RAIL: Role-Adaptive Context Card (Light Indigo for Student / Dark Slate for Admin)
        self._rail_class_card = ctk.CTkFrame(
            rail,
            fg_color="#FFFFFF",
            corner_radius=14,
            border_width=1,
            border_color=PALETTE["border"],
        )
        self._rail_class_card.pack(fill="x", pady=(0, 12))
        rc_in = ctk.CTkFrame(self._rail_class_card, fg_color="transparent")
        rc_in.pack(fill="x", padx=14, pady=14)
        self.rail_role_pill = ctk.CTkLabel(
            rc_in,
            text="KHÔNG GIAN LỚP HỌC",
            font=ui_font(9, "bold"),
            fg_color=PALETTE["student_soft"],
            text_color=PALETTE["student_text"],
            corner_radius=999,
            padx=9,
            pady=2,
        )
        self.rail_role_pill.pack(anchor="w", pady=(0, 8))
        self.rail_title_lbl = ctk.CTkLabel(
            rc_in,
            text="Cộng đồng của bạn",
            font=ui_font(13, "bold"),
            text_color=PALETTE["text_main"],
        )
        self.rail_title_lbl.pack(anchor="w", pady=(0, 6))
        self.rail_chain_lbl = ctk.CTkLabel(
            rc_in,
            text="Đang đồng bộ thông tin lớp...",
            font=ui_font(11),
            text_color=PALETTE["text_muted"],
            wraplength=216,
            justify="left",
            anchor="w",
        )
        self.rail_chain_lbl.pack(fill="x")
        self.rail_admin_cta = ctk.CTkButton(
            rc_in,
            text="Mở Trung tâm Kiểm duyệt  ↗",
            command=lambda: self._on_open_page("m10") if callable(self._on_open_page) else None,
            fg_color=PALETTE["admin_accent"],
            hover_color=PALETTE["admin_accent_hover"],
            text_color="#FFFFFF",
            font=ui_font(11, "bold"),
            corner_radius=8,
            height=30,
        )

        quick_card = ctk.CTkFrame(
            rail,
            fg_color="#FFFFFF",
            corner_radius=14,
            border_width=1,
            border_color=PALETTE["border"],
        )
        quick_card.pack(fill="x")
        qc_in = ctk.CTkFrame(quick_card, fg_color="transparent")
        qc_in.pack(fill="x", padx=12, pady=12)
        ctk.CTkLabel(qc_in, text="Lối tắt học tập", font=ui_font(12, "bold"), text_color=PALETTE["text_main"]).pack(
            anchor="w", padx=4, pady=(0, 8)
        )
        for pkey, plbl in (
            ("m04", "Kho tài liệu môn học"),
            ("m05", "Diễn đàn Hỏi đáp Q&A"),
            ("m06", "Nhóm học tập"),
            ("m07", "Tin tức & Sự kiện Campus"),
            ("m03", "Tìm bạn học cùng lớp"),
        ):
            ctk.CTkButton(
                qc_in,
                text=f"{plbl}  ↗",
                command=lambda k=pkey: self._on_open_page(k) if callable(self._on_open_page) else None,
                fg_color="transparent",
                hover_color=PALETTE["bg_subtle"],
                text_color=PALETTE["text_muted"],
                font=ui_font(12),
                anchor="w",
                corner_radius=8,
                height=32,
            ).pack(fill="x", pady=1)

        # MAIN COLUMN: Quick Composer Card + Filter Bar + Scrollable Feed Cards
        composer = ctk.CTkFrame(
            main_col,
            fg_color="#FFFFFF",
            corner_radius=14,
            border_width=1,
            border_color=PALETTE["border"],
        )
        composer.pack(fill="x", pady=(0, 12))
        comp_in = ctk.CTkFrame(composer, fg_color="transparent")
        comp_in.pack(fill="x", padx=16, pady=14)

        self.composer_title_lbl = ctk.CTkLabel(
            comp_in,
            text="Chia sẻ ghi chú, câu hỏi hoặc thảo luận với lớp học",
            font=ui_font(12, "bold"),
            text_color=PALETTE["text_muted"],
            anchor="w",
        )
        self.composer_title_lbl.pack(anchor="w", pady=(0, 8))

        self.composer_text = ctk.CTkTextbox(
            comp_in,
            height=68,
            corner_radius=10,
            fg_color=PALETTE["bg_subtle"],
            border_width=1,
            border_color=PALETTE["border"],
            text_color=PALETTE["text_main"],
            font=ui_font(13),
        )
        self.composer_text.pack(fill="x", pady=(0, 10))
        self.composer_text.insert("1.0", "")

        comp_bar = ctk.CTkFrame(comp_in, fg_color="transparent")
        comp_bar.pack(fill="x")

        self.comp_comm_var = tk.StringVar(value="Chọn cộng đồng")
        self.comp_comm_menu = ctk.CTkOptionMenu(
            comp_bar,
            variable=self.comp_comm_var,
            values=["Chọn cộng đồng"],
            fg_color=PALETTE["bg_subtle"],
            button_color=PALETTE["bg_hover"],
            button_hover_color=PALETTE["border_strong"],
            text_color=PALETTE["text_main"],
            dropdown_fg_color="#FFFFFF",
            dropdown_hover_color=PALETTE["bg_subtle"],
            dropdown_text_color=PALETTE["text_main"],
            corner_radius=8,
            height=32,
            width=210,
            font=ui_font(12),
        )
        self.comp_comm_menu.pack(side="left", padx=(0, 8))

        self.comp_cat_var = tk.StringVar(value=POST_COMPOSER_CATEGORIES[0][1])
        ctk.CTkOptionMenu(
            comp_bar,
            variable=self.comp_cat_var,
            values=[lbl for _, lbl in POST_COMPOSER_CATEGORIES],
            fg_color=PALETTE["bg_subtle"],
            button_color=PALETTE["bg_hover"],
            button_hover_color=PALETTE["border_strong"],
            text_color=PALETTE["text_main"],
            dropdown_fg_color="#FFFFFF",
            dropdown_hover_color=PALETTE["bg_subtle"],
            dropdown_text_color=PALETTE["text_main"],
            corner_radius=8,
            height=32,
            width=126,
            font=ui_font(12),
        ).pack(side="left")

        self.btn_publish = ctk.CTkButton(
            comp_bar,
            text="Đăng bài",
            command=self._submit_quick_post,
            fg_color=PALETTE["primary"],
            hover_color=PALETTE["primary_hover"],
            text_color="#FFFFFF",
            font=ui_font(12, "bold"),
            corner_radius=999,
            height=34,
            width=96,
        )
        self.btn_publish.pack(side="right")

        # Filter Strip
        flt = ctk.CTkFrame(main_col, fg_color="transparent")
        flt.pack(fill="x", pady=(0, 10))

        cat_values = [lbl for _, lbl in FEED_CATEGORIES] if self._embedded_shell else [code for code, _ in FEED_CATEGORIES]
        self.category_var = tk.StringVar(value=cat_values[0])
        self.category_box = ttk.Combobox(
            flt,
            textvariable=self.category_var,
            values=cat_values,
            state="readonly",
            width=22,
        )
        self.category_box.pack(side="left")
        self.category_box.bind("<<ComboboxSelected>>", lambda _e: self.refresh_feed())

        ctk.CTkButton(
            flt,
            text="Làm mới",
            command=self.refresh_feed,
            fg_color="#FFFFFF",
            hover_color=PALETTE["bg_subtle"],
            text_color=PALETTE["text_main"],
            border_width=1,
            border_color=PALETTE["border"],
            font=ui_font(12),
            corner_radius=8,
            height=30,
            width=84,
        ).pack(side="left", padx=(8, 0))

        # Modern Scrollable Feed Viewport
        self.cards_container = ctk.CTkScrollableFrame(
            main_col,
            fg_color="transparent",
            corner_radius=0,
            scrollbar_button_color=PALETTE["border_strong"],
            scrollbar_button_hover_color=PALETTE["text_light"],
        )
        self.cards_container.pack(fill="both", expand=True)

        # Compatibility ref
        self.feed_text = tk.Text(self, state="disabled", height=1)

    def _build_my_posts(self) -> None:
        shell = ctk.CTkFrame(self.my_posts_tab, fg_color="transparent")
        shell.pack(fill="both", expand=True, padx=22, pady=16)

        hdr_card = ctk.CTkFrame(
            shell,
            fg_color="#FFFFFF",
            corner_radius=14,
            border_width=1,
            border_color=PALETTE["border"],
        )
        hdr_card.pack(fill="x", pady=(0, 12))
        h_in = ctk.CTkFrame(hdr_card, fg_color="transparent")
        h_in.pack(fill="x", padx=16, pady=12)

        left = ctk.CTkFrame(h_in, fg_color="transparent")
        left.pack(side="left", fill="x", expand=True)
        ctk.CTkLabel(
            left,
            text="Bài viết của tôi",
            font=ui_font(15, "bold"),
            text_color=PALETTE["text_main"],
            anchor="w",
        ).pack(anchor="w")
        self.my_posts_sub_lbl = ctk.CTkLabel(
            left,
            text="Quản lý, chỉnh sửa, xóa bài viết của chính bạn và xem bình luận bên dưới.",
            font=ui_font(11),
            text_color=PALETTE["text_muted"],
            anchor="w",
        )
        self.my_posts_sub_lbl.pack(anchor="w")

        ctk.CTkButton(
            h_in,
            text="+ Viết bài mới",
            command=self.focus_composer,
            fg_color=PALETTE["student_accent"],
            hover_color=PALETTE["accent_hover"],
            text_color="#FFFFFF",
            font=ui_font(12, "bold"),
            corner_radius=999,
            height=32,
            width=112,
        ).pack(side="right", padx=(8, 0))
        ctk.CTkButton(
            h_in,
            text="Làm mới",
            command=self.refresh_my_posts,
            fg_color=PALETTE["bg_subtle"],
            hover_color=PALETTE["bg_hover"],
            text_color=PALETTE["text_main"],
            border_width=1,
            border_color=PALETTE["border"],
            font=ui_font(12),
            corner_radius=8,
            height=32,
            width=82,
        ).pack(side="right")

        self.my_posts_container = ctk.CTkScrollableFrame(
            shell,
            fg_color="transparent",
            corner_radius=0,
            scrollbar_button_color=PALETTE["border_strong"],
            scrollbar_button_hover_color=PALETTE["text_light"],
        )
        self.my_posts_container.pack(fill="both", expand=True)

    def _build_privacy(self) -> None:
        scroll = ctk.CTkScrollableFrame(self.privacy_tab, fg_color="transparent")
        scroll.pack(fill="both", expand=True, padx=22, pady=16)

        # Privacy Card
        p_card = ctk.CTkFrame(
            scroll,
            fg_color="#FFFFFF",
            corner_radius=14,
            border_width=1,
            border_color=PALETTE["border"],
        )
        p_card.pack(fill="x", pady=(0, 14))
        p_in = ctk.CTkFrame(p_card, fg_color="transparent")
        p_in.pack(fill="x", padx=18, pady=16)

        ctk.CTkLabel(
            p_in,
            text="Quyền riêng tư hiển thị",
            font=ui_font(15, "bold"),
            text_color=PALETTE["text_main"],
        ).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 10))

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
        for idx, (label, key) in enumerate(fields, start=1):
            ctk.CTkLabel(p_in, text=label, font=ui_font(13), text_color=PALETTE["text_muted"]).grid(
                row=idx, column=0, sticky="w", padx=(0, 20), pady=6
            )
            ctk.CTkOptionMenu(
                p_in,
                variable=self.privacy_vars[key],
                values=list(PRIVACY_LABELS.values()),
                fg_color=PALETTE["bg_subtle"],
                button_color=PALETTE["bg_hover"],
                button_hover_color=PALETTE["border_strong"],
                text_color=PALETTE["text_main"],
                dropdown_fg_color="#FFFFFF",
                dropdown_hover_color=PALETTE["bg_subtle"],
                dropdown_text_color=PALETTE["text_main"],
                corner_radius=8,
                height=34,
                width=260,
                font=ui_font(12),
            ).grid(row=idx, column=1, sticky="w", pady=6)

        p_btns = ctk.CTkFrame(p_in, fg_color="transparent")
        p_btns.grid(row=len(fields) + 1, column=0, columnspan=2, sticky="w", pady=(14, 0))
        ctk.CTkButton(
            p_btns,
            text="Lưu thay đổi",
            command=self.save_privacy,
            fg_color=PALETTE["primary"],
            hover_color=PALETTE["primary_hover"],
            text_color="#FFFFFF",
            font=ui_font(12, "bold"),
            corner_radius=9,
            height=36,
            width=120,
        ).pack(side="left", padx=(0, 8))
        ctk.CTkButton(
            p_btns,
            text="Tải lại",
            command=self.load_privacy,
            fg_color=PALETTE["bg_subtle"],
            hover_color=PALETTE["bg_hover"],
            text_color=PALETTE["text_main"],
            font=ui_font(12),
            corner_radius=9,
            height=36,
            width=80,
        ).pack(side="left")

        # Block Card
        b_card = ctk.CTkFrame(
            scroll,
            fg_color="#FFFFFF",
            corner_radius=14,
            border_width=1,
            border_color=PALETTE["border"],
        )
        b_card.pack(fill="both", expand=True)
        b_in = ctk.CTkFrame(b_card, fg_color="transparent")
        b_in.pack(fill="both", expand=True, padx=18, pady=16)

        ctk.CTkLabel(
            b_in,
            text="Danh sách chặn liên lạc",
            font=ui_font(15, "bold"),
            text_color=PALETTE["text_main"],
        ).pack(anchor="w", pady=(0, 10))

        search_row = ctk.CTkFrame(b_in, fg_color="transparent")
        search_row.pack(fill="x", pady=(0, 10))
        self.block_search_var = tk.StringVar()
        se = ctk.CTkEntry(
            search_row,
            textvariable=self.block_search_var,
            placeholder_text="Tìm theo tên, email hoặc MSSV...",
            height=34,
            width=230,
            corner_radius=9,
            fg_color=PALETTE["bg_subtle"],
            border_color=PALETTE["border"],
            text_color=PALETTE["text_main"],
            font=ui_font(12),
        )
        se.pack(side="left", padx=(0, 8))
        se.bind("<Return>", lambda _e: self._search_user_to_block())
        ctk.CTkButton(
            search_row,
            text="Tìm",
            command=self._search_user_to_block,
            fg_color=PALETTE["bg_subtle"],
            hover_color=PALETTE["bg_hover"],
            text_color=PALETTE["text_main"],
            border_width=1,
            border_color=PALETTE["border"],
            font=ui_font(12, "bold"),
            corner_radius=8,
            height=34,
            width=60,
        ).pack(side="left", padx=(0, 8))

        self.block_pick_var = tk.StringVar()
        self.block_pick_cb = ttk.Combobox(search_row, textvariable=self.block_pick_var, state="readonly", width=28)
        self.block_pick_cb.pack(side="left", padx=(0, 8))
        self.block_pick_cb.bind("<<ComboboxSelected>>", self._on_block_pick)

        actions = ctk.CTkFrame(b_in, fg_color="transparent")
        actions.pack(fill="x", pady=(0, 10))
        ctk.CTkLabel(actions, text="Mã người dùng:", font=ui_font(12), text_color=PALETTE["text_muted"]).pack(side="left")
        self.block_target_var = tk.StringVar()
        ctk.CTkEntry(
            actions,
            textvariable=self.block_target_var,
            width=84,
            height=32,
            corner_radius=8,
            fg_color=PALETTE["bg_subtle"],
            border_color=PALETTE["border"],
            text_color=PALETTE["text_main"],
            font=ui_font(12),
        ).pack(side="left", padx=8)
        ctk.CTkButton(
            actions,
            text="Chặn tài khoản",
            command=self.block_user,
            fg_color=PALETTE["danger"],
            hover_color="#B91C1C",
            text_color="#FFFFFF",
            font=ui_font(12, "bold"),
            corner_radius=8,
            height=32,
            width=116,
        ).pack(side="left", padx=(0, 8))
        ctk.CTkButton(
            actions,
            text="Gỡ chặn đã chọn",
            command=self.unblock_selected,
            fg_color=PALETTE["bg_subtle"],
            hover_color=PALETTE["bg_hover"],
            text_color=PALETTE["text_main"],
            font=ui_font(12),
            corner_radius=8,
            height=32,
            width=124,
        ).pack(side="left", padx=(0, 8))
        ctk.CTkButton(
            actions,
            text="Làm mới",
            command=self.load_blocks,
            fg_color="transparent",
            hover_color=PALETTE["bg_subtle"],
            text_color=PALETTE["text_muted"],
            font=ui_font(12),
            corner_radius=8,
            height=32,
            width=74,
        ).pack(side="left")

        tree_wrap = ttk.Frame(b_in)
        tree_wrap.pack(fill="both", expand=True)
        self.blocks_tree = ttk.Treeview(tree_wrap, columns=("user_id", "full_name"), show="headings", height=6)
        self.blocks_tree.heading("user_id", text="Mã tài khoản")
        self.blocks_tree.heading("full_name", text="Họ và tên")
        self.blocks_tree.column("user_id", width=110, stretch=False)
        self.blocks_tree.column("full_name", width=320)
        sb_blk = ttk.Scrollbar(tree_wrap, orient="vertical", command=self.blocks_tree.yview)
        self.blocks_tree.configure(yscrollcommand=sb_blk.set)
        self.blocks_tree.pack(side="left", fill="both", expand=True)
        sb_blk.pack(side="right", fill="y")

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
                self._events.put((req_seq, None, None, str(exc)))
            else:
                self._events.put((req_seq, on_success, result, None))

        threading.Thread(target=worker, name="m08-tcp", daemon=True).start()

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

    def focus_composer(self) -> None:
        """Switch to Feed tab and focus the quick post textbox."""
        self._switch_subtab("Bảng tin")
        try:
            self.tab_segment.set("Bảng tin")
            self.composer_text.focus_set()
        except Exception:
            pass

    def _refresh_rail_context(self) -> None:
        me = self._get_current_user() or {}
        chain = me.get("community_chain") or []
        is_admin = me.get("VaiTro") == "QuanTriVien"
        if is_admin:
            self._rail_class_card.configure(fg_color=PALETTE["admin_sidebar"], border_color=PALETTE["admin_sidebar_border"])
            self.rail_role_pill.configure(text="GIÁM SÁT HỆ THỐNG", fg_color="#1E3A8A", text_color="#BFDBFE")
            self.rail_title_lbl.configure(text="Chế độ Quản trị viên", text_color=PALETTE["admin_text"])
            self.rail_chain_lbl.configure(
                text="Đang theo dõi toàn bộ bảng tin trên tất cả cộng đồng Trường → Lớp.",
                text_color=PALETTE["admin_text_muted"],
            )
            self.rail_admin_cta.pack(fill="x", pady=(10, 0))
            self.composer_title_lbl.configure(text="Đăng thông báo hoặc bài viết với vai trò Quản trị viên")
            self.btn_publish.configure(fg_color=PALETTE["admin"], hover_color=PALETTE["admin_hover"])
        else:
            self._rail_class_card.configure(fg_color="#FFFFFF", border_color=PALETTE["border"])
            self.rail_role_pill.configure(
                text="KHÔNG GIAN LỚP HỌC",
                fg_color=PALETTE["student_soft"],
                text_color=PALETTE["student_text"],
            )
            self.rail_title_lbl.configure(text="Cộng đồng của bạn", text_color=PALETTE["text_main"])
            self.rail_admin_cta.pack_forget()
            self.composer_title_lbl.configure(text="Chia sẻ ghi chú, câu hỏi hoặc thảo luận với lớp học")
            self.btn_publish.configure(fg_color=PALETTE["student_accent"], hover_color=PALETTE["accent_hover"])
            if chain:
                lines = [f"• {item.get('TenCongDong', '')}" for item in chain]
                self.rail_chain_lbl.configure(text="\n".join(lines), text_color=PALETTE["text_muted"])
            else:
                self.rail_chain_lbl.configure(text="Chưa gắn lớp sinh hoạt", text_color=PALETTE["text_muted"])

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
            labels = [f"{c.get('TenCongDong', '')}" for c in self._communities]
            if labels:
                self.comp_comm_menu.configure(values=labels)
                me = self._get_current_user() or {}
                my_lop = me.get("MaLop")
                chosen = labels[0]
                if my_lop:
                    for c, lbl in zip(self._communities, labels):
                        if c.get("MaCongDong") == my_lop:
                            chosen = lbl
                            break
                self.comp_comm_var.set(chosen)

        self._request_async("M02", "COMMUNITIES_TREE", None, on_ok, retries=2)

    def _submit_quick_post(self) -> None:
        content = self.composer_text.get("1.0", "end").strip()
        if not content:
            self.status_var.set("Nhập nội dung trước khi đăng bài.")
            return
        chosen_lbl = self.comp_comm_var.get()
        found = next((c for c in self._communities if c.get("TenCongDong") == chosen_lbl), None)
        me = self._get_current_user() or {}
        comm_id = int(found["MaCongDong"]) if found else int(me.get("MaLop") or 1)
        cat_code = POST_CAT_LABEL_TO_CODE.get(self.comp_cat_var.get(), "HocTap")

        self.btn_publish.configure(state="disabled")
        self.status_var.set("Đang đăng bài...")

        def on_ok(_resp: dict) -> None:
            self.btn_publish.configure(state="normal")
            self.composer_text.delete("1.0", "end")
            self.status_var.set("Đã đăng bài viết mới.")
            self.refresh_feed()
            self.refresh_my_posts()

        def worker() -> None:
            token = self.token_provider().strip()
            base = self.server_url_provider().strip()
            req_seq = self._session_seq
            try:
                res = tcp_request(
                    base,
                    "M03",
                    "POST_CREATE",
                    token=token,
                    payload={"cong_dong_id": comm_id, "danh_muc": cat_code, "noi_dung": content},
                )
                self._events.put((req_seq, on_ok, res, None))
            except TCPClientError as exc:
                self._events.put(
                    (req_seq, lambda _r: (self.btn_publish.configure(state="normal"), self.status_var.set(str(exc))), {}, None)
                )

        threading.Thread(target=worker, daemon=True).start()

    def refresh_feed(self) -> None:
        selected_label = self.category_var.get()
        cat_code = FEED_LABEL_TO_CODE.get(selected_label, selected_label)
        payload: dict[str, object] = {"limit": 50, "offset": 0}
        if cat_code not in {"", "Tất cả"}:
            payload["category"] = cat_code
        self.status_var.set("Đang tải...")
        self._request_async("M08", "FEED", payload, self._show_feed, retries=2)

    def _clear_cards(self) -> None:
        for child in self.cards_container.winfo_children():
            child.destroy()

    def _clear_my_posts_cards(self) -> None:
        if hasattr(self, "my_posts_container"):
            for child in self.my_posts_container.winfo_children():
                child.destroy()

    def _current_user_id(self) -> int | None:
        me = self._get_current_user() or {}
        uid = me.get("MaNguoiDung")
        if uid is None:
            return None
        try:
            return int(uid)
        except (TypeError, ValueError):
            return None

    def refresh_my_posts(self) -> None:
        if not self.token_provider().strip():
            return
        self._request_async("M03", "POST_LIST", {"mine": True, "limit": 100}, self._show_my_posts, retries=2)

    def _show_my_posts(self, response: dict) -> None:
        raw_items = response.get("items")
        if not isinstance(raw_items, list):
            return
        my_id = self._current_user_id()
        mine: list[dict] = []
        for p in raw_items:
            if not isinstance(p, dict):
                continue
            uid = p.get("MaNguoiDung")
            if my_id is not None and uid is not None and int(uid) == my_id:
                mine.append(
                    {
                        "item_type": "BaiViet",
                        "item_id": p.get("MaBaiViet"),
                        "author_id": uid,
                        "author_name": p.get("TenTacGia") or "Bạn",
                        "community_name": p.get("TenCongDong") or "Cộng đồng",
                        "category": p.get("DanhMuc") or "HocTap",
                        "title": "",
                        "content": p.get("NoiDung") or "",
                        "attachment": p.get("TepDinhKem") or "",
                        "created_at": p.get("NgayTao"),
                        "likes_count": p.get("SoLuotThich", 0),
                        "comments_count": p.get("SoBinhLuan", 0),
                        "liked_by_me": bool(p.get("liked_by_me")),
                    }
                )
        self._my_posts_items = mine
        self._clear_my_posts_cards()
        self.my_posts_sub_lbl.configure(
            text=f"Bạn đã đăng {len(mine)} bài viết · Có thể chỉnh sửa, xóa bài của mình và theo dõi bình luận bên dưới."
        )
        if not mine:
            empty = ctk.CTkFrame(
                self.my_posts_container,
                fg_color="#FFFFFF",
                corner_radius=14,
                border_width=1,
                border_color=PALETTE["border"],
            )
            empty.pack(fill="x", pady=6)
            ctk.CTkLabel(
                empty,
                text="Bạn chưa đăng bài viết nào",
                font=ui_font(14, "bold"),
                text_color=PALETTE["text_main"],
            ).pack(pady=(28, 4))
            ctk.CTkLabel(
                empty,
                text="Bấm '+ Viết bài mới' để chia sẻ ghi chú, câu hỏi hoặc thảo luận đầu tiên với lớp học.",
                font=ui_font(12),
                text_color=PALETTE["text_light"],
            ).pack(pady=(0, 28))
            return
        for item in mine:
            self._render_feed_card(item, container=self.my_posts_container)

    def _delete_own_post(self, post_id: int) -> None:
        if not messagebox.askyesno("Xác nhận xóa bài viết", f"Bạn có chắc muốn xóa bài viết #{post_id} của mình?"):
            return

        def on_ok(_resp: dict) -> None:
            self.status_var.set(f"Đã xóa bài viết #{post_id}.")
            self.refresh_feed()
            self.refresh_my_posts()

        self._request_async("M03", "POST_DELETE", {"post_id": post_id}, on_ok)

    def _open_edit_post(self, post_id: int, content: str, category: str) -> None:
        _EditPostDialog(
            self,
            post_id=post_id,
            initial_content=content,
            initial_category=category,
            server_url_provider=self.server_url_provider,
            token_provider=self.token_provider,
            on_saved=lambda: (
                self.status_var.set(f"Đã cập nhật bài viết #{post_id}."),
                self.refresh_feed(),
                self.refresh_my_posts(),
            ),
        )

    def _show_feed(self, response: dict) -> None:
        items = response.get("items")
        if not isinstance(items, list):
            self.status_var.set("Dữ liệu bảng tin không hợp lệ.")
            return
        self._feed_items = [it for it in items if isinstance(it, dict)]
        self._clear_cards()

        if not self._feed_items:
            empty = ctk.CTkFrame(
                self.cards_container,
                fg_color="#FFFFFF",
                corner_radius=14,
                border_width=1,
                border_color=PALETTE["border"],
            )
            empty.pack(fill="x", pady=6)
            ctk.CTkLabel(
                empty,
                text="Chưa có bài viết nào trong chủ đề này",
                font=ui_font(14, "bold"),
                text_color=PALETTE["text_main"],
            ).pack(pady=(28, 4))
            ctk.CTkLabel(
                empty,
                text="Hãy chia sẻ một ghi chú, câu hỏi hoặc tài liệu ở khung trên để bắt đầu.",
                font=ui_font(12),
                text_color=PALETTE["text_light"],
            ).pack(pady=(0, 28))
        else:
            for item in self._feed_items:
                self._render_feed_card(item, container=self.cards_container)

        self.status_var.set(f"{len(self._feed_items)} bài viết")

    def _render_feed_card(self, item: dict, container=None) -> None:
        host = container or self.cards_container
        card = ctk.CTkFrame(
            host,
            fg_color="#FFFFFF",
            corner_radius=14,
            border_width=1,
            border_color=PALETTE["border"],
        )
        card.pack(fill="x", pady=(0, 10))
        inner = ctk.CTkFrame(card, fg_color="transparent")
        inner.pack(fill="x", padx=16, pady=14)

        item_type = item.get("item_type") or "BaiViet"
        item_id = int(item.get("item_id") or 0)
        author_id = item.get("author_id")
        my_id = self._current_user_id()
        is_mine = my_id is not None and author_id is not None and int(author_id) == my_id
        author_name = item.get("author_name") or "Thành viên"
        community_name = item.get("community_name") or "Cộng đồng"
        created_text = format_relative_time(item.get("created_at"))
        category_code = str(item.get("category") or "HocTap")
        category_label = FEED_CODE_TO_LABEL.get(category_code, category_code)

        # Card Header
        hdr = ctk.CTkFrame(inner, fg_color="transparent")
        hdr.pack(fill="x")

        initials = "".join(p[0] for p in author_name.split()[:2]).upper() or "SV"
        clickable_profile = bool(author_id and not is_mine)
        av = ctk.CTkLabel(
            hdr,
            text=initials,
            fg_color=PALETTE["student_soft"] if is_mine else PALETTE["bg_subtle"],
            text_color=PALETTE["student_text"] if is_mine else PALETTE["text_main"],
            font=ui_font(11, "bold"),
            corner_radius=999,
            width=34,
            height=34,
            cursor="hand2" if clickable_profile else "arrow",
        )
        av.pack(side="left", padx=(0, 10))

        meta = ctk.CTkFrame(hdr, fg_color="transparent")
        meta.pack(side="left", fill="x", expand=True)
        name_lbl = ctk.CTkLabel(
            meta,
            text=f"{author_name} (Bạn)" if is_mine else author_name,
            font=ui_font(13, "bold"),
            text_color=PALETTE["text_main"],
            anchor="w",
            cursor="hand2" if clickable_profile else "arrow",
        )
        name_lbl.pack(anchor="w")
        if clickable_profile:
            for w in (av, name_lbl):
                w.bind("<Button-1>", lambda _e, uid=int(author_id), nm=author_name: self._open_profile(uid, nm))

        sub_parts = [community_name]
        if category_label and category_label != ITEM_TYPE_BADGES.get(item_type, ("",))[0]:
            sub_parts.append(category_label)
        if created_text:
            sub_parts.append(created_text)
        ctk.CTkLabel(
            meta,
            text="  ·  ".join(sub_parts),
            font=ui_font(11),
            text_color=PALETTE["text_light"],
            anchor="w",
        ).pack(anchor="w")

        badge_text, badge_bg, badge_fg = ITEM_TYPE_BADGES.get(item_type, ("Nội dung", "#F4F4F5", "#52525B"))
        ctk.CTkLabel(
            hdr,
            text=badge_text,
            fg_color=badge_bg,
            text_color=badge_fg,
            font=ui_font(11, "bold"),
            corner_radius=999,
            padx=10,
            pady=3,
        ).pack(side="right", anchor="n")

        # Title & Body
        title = (item.get("title") or "").strip()
        if title:
            ctk.CTkLabel(
                inner,
                text=title,
                font=ui_font(14, "bold"),
                text_color=PALETTE["text_main"],
                wraplength=600,
                justify="left",
                anchor="w",
            ).pack(fill="x", pady=(10, 2))

        content = (item.get("content") or "").strip()
        if content:
            ctk.CTkLabel(
                inner,
                text=content,
                font=ui_font(13),
                text_color="#27272A",
                wraplength=600,
                justify="left",
                anchor="w",
            ).pack(fill="x", pady=(8, 4))

        attachment = (item.get("attachment") or "").strip()
        if attachment:
            att = ctk.CTkFrame(inner, fg_color=PALETTE["bg_subtle"], corner_radius=8)
            att.pack(fill="x", pady=(6, 4))
            ctk.CTkLabel(
                att,
                text=f"Tệp đính kèm: {attachment}",
                font=ui_font(11),
                text_color=PALETTE["text_muted"],
                anchor="w",
            ).pack(fill="x", padx=10, pady=5)

        # Hairline + Action Footer
        ctk.CTkFrame(inner, fg_color=PALETTE["border"], height=1).pack(fill="x", pady=(10, 8))
        act = ctk.CTkFrame(inner, fg_color="transparent")
        act.pack(fill="x")

        cmt_section = None
        cmt_list_box = None
        cmt_entry = None

        if item_type == "BaiViet" and item_id:
            st = {"liked": bool(item.get("liked_by_me")), "count": int(item.get("likes_count") or 0)}

            like_btn = ctk.CTkButton(
                act,
                text=f"{'♥ Đã thích' if st['liked'] else '♡ Thích'} · {st['count']}",
                fg_color=PALETTE["rose_bg"] if st["liked"] else "transparent",
                hover_color="#FFE4E6" if st["liked"] else PALETTE["bg_subtle"],
                text_color=PALETTE["rose"] if st["liked"] else PALETTE["text_muted"],
                font=ui_font(12, "bold"),
                corner_radius=8,
                height=30,
                width=96,
            )

            def _toggle_like(pid=item_id, state=st, btn=like_btn):
                def on_ok(resp: dict):
                    state["liked"] = bool(resp.get("liked", not state["liked"]))
                    if "so_luot_thich" in resp:
                        state["count"] = int(resp["so_luot_thich"])
                    elif "likes_count" in resp:
                        state["count"] = int(resp["likes_count"])
                    else:
                        state["count"] = max(0, state["count"] + (1 if state["liked"] else -1))
                    btn.configure(
                        text=f"{'♥ Đã thích' if state['liked'] else '♡ Thích'} · {state['count']}",
                        fg_color=PALETTE["rose_bg"] if state["liked"] else "transparent",
                        hover_color="#FFE4E6" if state["liked"] else PALETTE["bg_subtle"],
                        text_color=PALETTE["rose"] if state["liked"] else PALETTE["text_muted"],
                    )

                self._request_async("M03", "POST_LIKE", {"post_id": pid}, on_ok)

            like_btn.configure(command=_toggle_like)
            like_btn.pack(side="left", padx=(0, 6))

            cmt_count = int(item.get("comments_count") or 0)
            cmt_btn = ctk.CTkButton(
                act,
                text=f"Bình luận · {cmt_count}",
                fg_color="transparent",
                hover_color=PALETTE["bg_subtle"],
                text_color=PALETTE["text_muted"],
                font=ui_font(12, "bold"),
                corner_radius=8,
                height=30,
                width=102,
            )
            cmt_btn.pack(side="left", padx=(0, 6))

            # Inline comments area rendered directly below each BaiViet card!
            cmt_section = ctk.CTkFrame(
                inner,
                fg_color=PALETTE["bg_canvas"],
                corner_radius=10,
                border_width=1,
                border_color=PALETTE["border"],
            )
            cmt_section.pack(fill="x", pady=(8, 0))
            cmt_inner = ctk.CTkFrame(cmt_section, fg_color="transparent")
            cmt_inner.pack(fill="x", padx=10, pady=8)

            cmt_list_box = ctk.CTkFrame(cmt_inner, fg_color="transparent")
            cmt_list_box.pack(fill="x")

            def _render_inline_comments(resp: dict, box=cmt_list_box, btn=cmt_btn, pid=item_id, owner_flag=is_mine):
                if not box.winfo_exists():
                    return
                for ch in box.winfo_children():
                    ch.destroy()
                c_items = resp.get("items") or []
                btn.configure(text=f"Bình luận · {len(c_items)}")
                cur_uid = self._current_user_id()
                for c in c_items:
                    row = ctk.CTkFrame(
                        box,
                        fg_color="#FFFFFF",
                        corner_radius=8,
                        border_width=1,
                        border_color=PALETTE["border"],
                    )
                    row.pack(fill="x", pady=(0, 5))
                    r_in = ctk.CTkFrame(row, fg_color="transparent")
                    r_in.pack(fill="x", padx=10, pady=6)
                    r_top = ctk.CTkFrame(r_in, fg_color="transparent")
                    r_top.pack(fill="x")
                    ctk.CTkLabel(
                        r_top,
                        text=c.get("TenNguoiBinhLuan") or f"Thành viên #{c.get('MaNguoiDung', '')}",
                        font=ui_font(11, "bold"),
                        text_color=PALETTE["text_main"],
                    ).pack(side="left")
                    rel = format_relative_time(c.get("NgayTao"))
                    if rel:
                        ctk.CTkLabel(
                            r_top,
                            text=f"· {rel}",
                            font=ui_font(10),
                            text_color=PALETTE["text_light"],
                        ).pack(side="left", padx=(6, 0))
                    cid = c.get("MaBinhLuan")
                    cuid = c.get("MaNguoiDung")
                    can_del_c = (
                        cid is not None
                        and cur_uid is not None
                        and (owner_flag or (cuid is not None and int(cuid) == cur_uid))
                    )
                    if can_del_c:
                        ctk.CTkButton(
                            r_top,
                            text="Xóa",
                            command=lambda comment_id=int(cid), p=pid, r_cb=_reload_inline: self._request_async(
                                "M03",
                                "COMMENT_DELETE",
                                {"post_id": p, "comment_id": comment_id},
                                lambda _r: r_cb(),
                            ),
                            fg_color="transparent",
                            hover_color=PALETTE["danger_bg"],
                            text_color=PALETTE["danger"],
                            font=ui_font(10, "bold"),
                            corner_radius=6,
                            height=20,
                            width=38,
                        ).pack(side="right")
                    ctk.CTkLabel(
                        r_in,
                        text=c.get("NoiDung") or "",
                        font=ui_font(12),
                        text_color=PALETTE["text_main"],
                        wraplength=560,
                        justify="left",
                        anchor="w",
                    ).pack(fill="x", pady=(2, 0))

            def _reload_inline(pid=item_id, cb=_render_inline_comments):
                self._request_async("M03", "COMMENT_LIST", {"post_id": pid}, cb, retries=2)

            c_comp = ctk.CTkFrame(cmt_inner, fg_color="transparent")
            c_comp.pack(fill="x", pady=(2, 0))
            c_var = tk.StringVar()
            cmt_entry = ctk.CTkEntry(
                c_comp,
                textvariable=c_var,
                placeholder_text="Viết bình luận...",
                height=32,
                corner_radius=16,
                fg_color="#FFFFFF",
                border_color=PALETTE["border"],
                text_color=PALETTE["text_main"],
                font=ui_font(12),
            )
            cmt_entry.pack(side="left", fill="x", expand=True, padx=(0, 6))

            def _send_inline(pid=item_id, var=c_var, r_cb=_reload_inline):
                txt = var.get().strip()
                if not txt:
                    return

                def on_sent(_resp):
                    var.set("")
                    r_cb()

                self._request_async("M03", "COMMENT_CREATE", {"post_id": pid, "noi_dung": txt}, on_sent)

            cmt_entry.bind("<Return>", lambda _e, fn=_send_inline: fn())
            ctk.CTkButton(
                c_comp,
                text="Gửi",
                command=_send_inline,
                fg_color=PALETTE["student_accent"],
                hover_color=PALETTE["accent_hover"],
                text_color="#FFFFFF",
                font=ui_font(11, "bold"),
                corner_radius=16,
                height=32,
                width=58,
            ).pack(side="right")

            cmt_btn.configure(command=lambda e=cmt_entry, r_cb=_reload_inline: (r_cb(), e.focus_set()))
            if cmt_count > 0:
                _reload_inline()
        elif callable(self._on_open_page):
            jump_map = {
                "TaiLieu": ("m04", "Mở Kho tài liệu ↗"),
                "CauHoi": ("m05", "Mở Hỏi đáp Q&A ↗"),
                "TinTruong": ("m07", "Mở Tin tức Campus ↗"),
            }
            if item_type in jump_map:
                pkey, lbl = jump_map[item_type]
                ctk.CTkButton(
                    act,
                    text=lbl,
                    command=lambda k=pkey: self._on_open_page(k),
                    fg_color=PALETTE["bg_subtle"],
                    hover_color=PALETTE["bg_hover"],
                    text_color=PALETTE["text_main"],
                    font=ui_font(12, "bold"),
                    corner_radius=8,
                    height=30,
                    width=136,
                ).pack(side="left", padx=(0, 6))

        if author_id and not is_mine:
            ctk.CTkButton(
                act,
                text="Hồ sơ",
                command=lambda uid=int(author_id), nm=author_name: self._open_profile(uid, nm),
                fg_color="transparent",
                hover_color=PALETTE["bg_subtle"],
                text_color=PALETTE["text_muted"],
                font=ui_font(12),
                corner_radius=8,
                height=30,
                width=60,
            ).pack(side="left")

        # Owner-only Edit & Delete on BaiViet; Report only on others' posts
        if item_type == "BaiViet" and item_id and is_mine:
            ctk.CTkButton(
                act,
                text="Xóa bài",
                command=lambda pid=item_id: self._delete_own_post(pid),
                fg_color=PALETTE["danger_bg"],
                hover_color="#FEE2E2",
                text_color=PALETTE["danger"],
                font=ui_font(11, "bold"),
                corner_radius=8,
                height=28,
                width=68,
            ).pack(side="right")
            ctk.CTkButton(
                act,
                text="Sửa",
                command=lambda pid=item_id, body=content, cat=category_code: self._open_edit_post(pid, body, cat),
                fg_color=PALETTE["bg_subtle"],
                hover_color=PALETTE["bg_hover"],
                text_color=PALETTE["text_main"],
                font=ui_font(11, "bold"),
                corner_radius=8,
                height=28,
                width=52,
            ).pack(side="right", padx=(0, 6))
        elif item_id and not is_mine:
            ctk.CTkButton(
                act,
                text="Báo cáo",
                command=lambda lt=item_type, tid=item_id, nm=author_name: ReportViolationDialog(
                    self,
                    get_server_url=self.server_url_provider,
                    get_token=self.token_provider,
                    loai_noi_dung=lt,
                    id_noi_dung=tid,
                    target_label=f"{badge_text} của {nm} (#{tid})",
                    on_submitted=lambda msg: self.status_var.set(msg),
                ),
                fg_color="transparent",
                hover_color=PALETTE["danger_bg"],
                text_color=PALETTE["text_light"],
                font=ui_font(11),
                corner_radius=8,
                height=28,
                width=68,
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
        payload: dict[str, object] = {"limit": 20}
        if q:
            payload["q"] = q

        def on_ok(resp: dict) -> None:
            rows = resp.get("items") or []
            self._search_users_data = rows
            labels = [f"{r.get('HoTen', '')} · {r.get('MaSinhVien') or r.get('Email') or ''}" for r in rows]
            self.block_pick_cb["values"] = labels
            if labels:
                self.block_pick_cb.current(0)
                self._on_block_pick()
                self.status_var.set(f"Tìm thấy {len(rows)} tài khoản.")
            else:
                self.block_pick_cb["values"] = []
                self.block_pick_var.set("")
                self.block_target_var.set("")
                self.status_var.set("Không tìm thấy tài khoản phù hợp.")

        self._request_async("M03", "FRIEND_SEARCH", payload, on_ok, retries=2)

    def _on_block_pick(self, _event=None) -> None:
        idx = self.block_pick_cb.current()
        if 0 <= idx < len(self._search_users_data):
            self.block_target_var.set(str(self._search_users_data[idx].get("MaNguoiDung", "")))

    def load_privacy(self) -> None:
        self._request_async("M08", "PRIVACY_GET", None, lambda r: self._show_privacy(r, saved=False), retries=2)

    def on_session_changed(self) -> None:
        self._session_seq += 1
        try:
            self.btn_publish.configure(state="normal")
        except Exception:
            pass
        if self.token_provider().strip():
            self._refresh_rail_context()
            self._load_communities()
            self.load_privacy()
            self.refresh_feed()
            self.refresh_my_posts()
            self.load_blocks()
        else:
            self._communities = []
            self._feed_items = []
            self._my_posts_items = []
            self._search_users_data = []
            self._clear_cards()
            self._clear_my_posts_cards()
            self.composer_text.delete("1.0", "end")
            self.comp_comm_var.set("Chọn cộng đồng")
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
                "Vui lòng đăng nhập để xem bảng tin." if self._embedded_shell else "Nhập Access token để kết nối Máy chủ TCP."
            )

    def _show_privacy(self, response: dict, *, saved: bool = False) -> None:
        settings = response.get("settings", {})
        if not isinstance(settings, dict):
            self.status_var.set("Cài đặt quyền riêng tư không hợp lệ.")
            return
        for key, variable in self.privacy_vars.items():
            value = settings.get(key)
            if value in PRIVACY_LABELS:
                variable.set(PRIVACY_LABELS[value])
            elif value in PRIVACY_CODE_BY_LABEL:
                variable.set(value)
        if saved:
            self.status_var.set("Đã lưu cài đặt quyền riêng tư.")

    def save_privacy(self) -> None:
        payload = {
            key: PRIVACY_CODE_BY_LABEL.get(variable.get(), variable.get())
            for key, variable in self.privacy_vars.items()
        }
        self._request_async("M08", "PRIVACY_UPDATE", payload, lambda r: self._show_privacy(r, saved=True))

    def load_blocks(self) -> None:
        self._request_async("M08", "BLOCK_LIST", None, self._show_blocks, retries=2)

    def _show_blocks(self, response: dict) -> None:
        items = response.get("items")
        if not isinstance(items, list):
            return
        self.blocks_tree.delete(*self.blocks_tree.get_children())
        for item in items:
            if isinstance(item, dict):
                self.blocks_tree.insert("", "end", values=(item.get("user_id", ""), item.get("full_name", "")))

    def block_user(self) -> None:
        target_id = self.block_target_var.get().strip()
        if not target_id.isdecimal() or int(target_id) < 1:
            self.status_var.set("Hãy chọn tài khoản hoặc nhập mã số hợp lệ.")
            return
        if not messagebox.askyesno(
            "Xác nhận chặn tài khoản",
            f"Bạn có chắc muốn chặn tài khoản #{target_id}?\nQuan hệ bạn bè (nếu có) sẽ bị hủy và hai bên sẽ không thấy bài viết của nhau.",
            parent=self.winfo_toplevel(),
        ):
            return
        self._request_async("M08", "BLOCK_ADD", {"target_id": int(target_id)}, self._block_updated)

    def unblock_selected(self) -> None:
        selected = self.blocks_tree.selection()
        if not selected:
            self.status_var.set("Chọn tài khoản trong danh sách để gỡ chặn.")
            return
        target_id = self.blocks_tree.item(selected[0], "values")[0]
        self._request_async("M08", "BLOCK_REMOVE", {"target_id": int(target_id)}, self._block_updated)

    def _block_updated(self, _response: dict) -> None:
        self.block_target_var.set("")
        self.status_var.set("Đã cập nhật danh sách chặn.")
        self.load_blocks()
        self.refresh_feed()
