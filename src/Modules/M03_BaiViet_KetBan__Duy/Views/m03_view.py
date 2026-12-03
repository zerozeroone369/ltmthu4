"""Tkinter + CustomTkinter Desktop View cho M3: Bài viết, Tương tác & Kết bạn (Duy)."""
from __future__ import annotations

import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import customtkinter as ctk

from client_ui import (
    PALETTE,
    UI_FONT,
    ReportViolationDialog,
    format_relative_time,
    release_tk_variables,
    style_tk_text,
    ui_font,
)
from src.Modules.M02_CongDong_5Cap__Duy.Views.view_helpers import SessionAwareViewMixin
from src.Shared.tcp_view_client import tcp_command

_CATEGORIES = ["HocTap", "ChiaSe", "ThaoLuan", "HoiDap", "Khac"]
_CAT_LABELS = {
    "HocTap": "Học tập",
    "ChiaSe": "Chia sẻ",
    "ThaoLuan": "Thảo luận",
    "HoiDap": "Hỏi đáp",
    "Khac": "Khác",
}
_REL_LABELS = {
    "ChuaKetBan": "Chưa kết bạn",
    "BanBe": "Bạn bè",
    "ChoDuyet": "Chờ duyệt",
    "ChoDuyet_Gui": "Đã gửi lời mời",
    "ChoDuyet_Nhan": "Chờ bạn duyệt",
    "DaChan": "Đã chặn",
}


class Module03View(SessionAwareViewMixin, ttk.Frame):
    """Màn hình Desktop cho M3 — Đăng/Sửa/Xóa bài của bản thân, Bình luận bên dưới & Kết bạn."""

    def __init__(
        self,
        parent,
        server_url: str = "127.0.0.1:9000",
        auth_token: str = "",
        get_token=None,
        get_server_url=None,
        embedded_shell: bool = False,
        get_current_user=None,
        on_open_chat=None,
    ):
        super().__init__(parent, padding=10)
        self._embedded_shell = embedded_shell
        self._get_current_user = get_current_user
        self._on_open_chat = on_open_chat
        self._init_session_binding(
            server_url=server_url,
            auth_token=auth_token,
            get_token=get_token,
            get_server_url=get_server_url,
        )

        self._communities: list[dict] = []
        self._all_posts: list[dict] = []
        self._posts_by_id: dict[int, dict] = {}
        self._comments_data: list[dict] = []
        self._selected_post_id: int | None = None
        self._post_scope: str = "all"  # "all" | "mine"
        self._search_users_by_id: dict[int, dict] = {}
        self._rel_peer_by_kb_id: dict[int, dict] = {}
        self._rel_type_by_kb_id: dict[int, str] = {}

        self._build_header()
        self._build_notebook()
        if not self._embedded_shell:
            self.after(250, self.refresh_all)

    def destroy(self) -> None:
        release_tk_variables(self)
        super().destroy()

    def _current_user_id(self) -> int | None:
        me = self._get_current_user() if callable(self._get_current_user) else None
        if isinstance(me, dict) and me.get("MaNguoiDung") is not None:
            try:
                return int(me["MaNguoiDung"])
            except (TypeError, ValueError):
                return None
        return None

    def _is_own_post(self, post: dict | None) -> bool:
        if not isinstance(post, dict):
            return False
        if not callable(self._get_current_user):
            return True
        my_id = self._current_user_id()
        if my_id is None:
            return False
        author_id = post.get("MaNguoiDung")
        return author_id is not None and int(author_id) == my_id

    def _build_header(self) -> None:
        hdr = ttk.Frame(self)
        hdr.pack(fill="x", pady=(0, 6))
        self.manual_token_var = tk.StringVar()

        if not self._embedded_shell:
            left = ttk.Frame(hdr)
            left.pack(side="left", fill="x", expand=True)
            ttk.Label(
                left,
                text="M3: Bài viết Cộng đồng, Bình luận/Thích & Kết bạn 2 chiều",
                font=(UI_FONT, 12, "bold"),
            ).pack(anchor="w")
            ttk.Label(
                left,
                text="Phụ trách: Duy • Bảng PostgreSQL: BaiViet, BinhLuan, TuongTac, KetBan",
                foreground="#2563eb",
            ).pack(anchor="w")
            right = ttk.Frame(hdr)
            right.pack(side="right")
            ttk.Label(right, text="Token (nếu chạy lẻ):").pack(side="left")
            ttk.Entry(right, textvariable=self.manual_token_var, width=20, show="*").pack(side="left", padx=(4, 8))
            ttk.Button(right, text="Làm mới", command=self.refresh_all).pack(side="left")
            self.status_lbl = ttk.Label(self, text="Sẵn sàng khi đã đăng nhập tài khoản Sinh viên/Admin.", foreground="#475569")
            self.status_lbl.pack(fill="x", pady=(0, 6))
        else:
            self.status_lbl = ttk.Label(hdr, text="Chia sẻ bài viết, bình luận và kết nối bạn học", foreground="#475569")
            self.status_lbl.pack(side="left")
            ctk.CTkButton(
                hdr,
                text="Làm mới",
                command=self.refresh_all,
                fg_color=PALETTE["bg_subtle"],
                hover_color=PALETTE["bg_hover"],
                text_color=PALETTE["text_main"],
                border_width=1,
                border_color=PALETTE["border"],
                font=ui_font(11, "bold"),
                corner_radius=8,
                height=28,
                width=78,
            ).pack(side="right")

    def on_session_changed(self) -> None:
        """Reload posts/friends on login and clear all cached state cleanly on logout."""
        if not self._token():
            self._all_posts.clear()
            self._posts_by_id.clear()
            self._comments_data.clear()
            self._search_users_by_id.clear()
            self._rel_peer_by_kb_id.clear()
            for tree in (self.posts_tree, self.search_tree, self.rel_tree):
                for iid in tree.get_children():
                    tree.delete(iid)
            self._clear_post_form()
            self.comment_var.set("")
            self.p_search.set("")
            self.f_query.set("")
            self._set_status("Đã đăng xuất.", False)
            return
        self.refresh_all()

    def _build_notebook(self) -> None:
        self.notebook = ttk.Notebook(self)
        self.notebook.pack(fill="both", expand=True)

        self.posts_tab = ttk.Frame(self.notebook, padding=10)
        self.friends_tab = ttk.Frame(self.notebook, padding=10)

        self.notebook.add(self.posts_tab, text="Bài viết & Tương tác")
        self.notebook.add(self.friends_tab, text="Tìm bạn & Kết bạn")

        self._build_posts_tab()
        self._build_friends_tab()

    def _build_posts_tab(self) -> None:
        # 1. Composer Card (clean light inputs — zero dark macOS boxes)
        composer = ttk.LabelFrame(self.posts_tab, text="Soạn / Chỉnh sửa Bài viết của bạn", padding=8)
        composer.pack(fill="x", pady=(0, 8))

        self.post_edit_id = tk.StringVar(value="")
        self.post_comm_var = tk.StringVar()
        self.post_cat_var = tk.StringVar(value="HocTap")
        self.post_attach_var = tk.StringVar()

        row0 = ttk.Frame(composer)
        row0.pack(fill="x", pady=(0, 6))
        ttk.Label(row0, text="Cộng đồng:").pack(side="left")
        self.post_comm_cb = ttk.Combobox(row0, textvariable=self.post_comm_var, state="readonly", width=32)
        self.post_comm_cb.pack(side="left", padx=(4, 12))

        ttk.Label(row0, text="Danh mục:").pack(side="left")
        ttk.Combobox(row0, textvariable=self.post_cat_var, values=_CATEGORIES, state="readonly", width=11).pack(
            side="left", padx=(4, 12)
        )
        ttk.Label(row0, text="Đính kèm:").pack(side="left")
        ttk.Entry(row0, textvariable=self.post_attach_var, width=22).pack(side="left", padx=4)
        ttk.Button(row0, text="Chọn tệp", command=self._choose_attachment).pack(side="left")

        self.post_text = tk.Text(composer, height=3, width=80, wrap="word")
        style_tk_text(self.post_text)
        self.post_text.pack(fill="x", pady=(0, 8))

        btn_row = ttk.Frame(composer)
        btn_row.pack(fill="x")
        ctk.CTkButton(
            btn_row,
            text="Đăng bài mới",
            command=self._handle_create_post,
            fg_color=PALETTE["student_accent"],
            hover_color=PALETTE["accent_hover"],
            text_color="#FFFFFF",
            font=ui_font(12, "bold"),
            corner_radius=8,
            height=30,
            width=108,
        ).pack(side="left")
        self.btn_update_post = ctk.CTkButton(
            btn_row,
            text="Lưu chỉnh sửa",
            command=self._handle_update_post,
            fg_color=PALETTE["bg_subtle"],
            hover_color=PALETTE["bg_hover"],
            text_color=PALETTE["text_main"],
            border_width=1,
            border_color=PALETTE["border"],
            font=ui_font(12, "bold"),
            corner_radius=8,
            height=30,
            width=110,
            state="disabled",
        )
        self.btn_update_post.pack(side="left", padx=(8, 0))
        self.btn_delete_post = ctk.CTkButton(
            btn_row,
            text="Xóa bài của tôi",
            command=self._handle_delete_post,
            fg_color=PALETTE["danger_bg"],
            hover_color="#FEE2E2",
            text_color=PALETTE["danger"],
            border_width=1,
            border_color="#FECACA",
            font=ui_font(12, "bold"),
            corner_radius=8,
            height=30,
            width=116,
            state="disabled",
        )
        self.btn_delete_post.pack(side="left", padx=(8, 0))
        ctk.CTkButton(
            btn_row,
            text="Xóa trắng",
            command=self._clear_post_form,
            fg_color="transparent",
            hover_color=PALETTE["bg_subtle"],
            text_color=PALETTE["text_muted"],
            font=ui_font(12),
            corner_radius=8,
            height=30,
            width=76,
        ).pack(side="left", padx=(6, 0))

        self.owner_hint_lbl = ttk.Label(btn_row, text="", foreground="#64748b")
        self.owner_hint_lbl.pack(side="right")

        # 2. Filter Bar with "Tất cả bài viết" / "Bài viết của tôi" switch
        flt = ttk.Frame(self.posts_tab)
        flt.pack(fill="x", pady=(0, 6))

        self.post_scope_seg = ctk.CTkSegmentedButton(
            flt,
            values=["Tất cả bài viết", "Bài viết của tôi"],
            command=self._on_scope_changed,
            fg_color=PALETTE["bg_subtle"],
            selected_color="#FFFFFF",
            selected_hover_color="#FFFFFF",
            unselected_color=PALETTE["bg_subtle"],
            unselected_hover_color=PALETTE["bg_hover"],
            text_color=PALETTE["text_main"],
            corner_radius=8,
            height=30,
            width=240,
            font=ui_font(11, "bold"),
        )
        self.post_scope_seg.set("Tất cả bài viết")
        self.post_scope_seg.pack(side="left", padx=(0, 12))

        ttk.Label(flt, text="Tìm kiếm:").pack(side="left")
        self.p_search = tk.StringVar()
        p_ent = ttk.Entry(flt, textvariable=self.p_search, width=24)
        p_ent.pack(side="left", padx=(6, 8))
        p_ent.bind("<Return>", lambda _e: self.load_posts())
        ctk.CTkButton(
            flt,
            text="Tải danh sách",
            command=self.load_posts,
            fg_color=PALETTE["bg_subtle"],
            hover_color=PALETTE["bg_hover"],
            text_color=PALETTE["text_main"],
            border_width=1,
            border_color=PALETTE["border"],
            font=ui_font(11, "bold"),
            corner_radius=8,
            height=28,
            width=96,
        ).pack(side="left")

        # 3. Posts List Table
        posts_wrap = ttk.Frame(self.posts_tab)
        posts_wrap.pack(fill="both", expand=True, pady=(0, 8))
        cols = ("id", "tac_gia", "cong_dong", "danh_muc", "thich", "binh_luan", "noi_dung")
        self.posts_tree = ttk.Treeview(posts_wrap, columns=cols, show="headings", height=5)
        for key, label, width in [
            ("id", "Mã", 44),
            ("tac_gia", "Tác giả", 145),
            ("cong_dong", "Cộng đồng", 155),
            ("danh_muc", "Danh mục", 82),
            ("thich", "Thích", 52),
            ("binh_luan", "B.luận", 52),
            ("noi_dung", "Nội dung", 310),
        ]:
            self.posts_tree.heading(key, text=label)
            self.posts_tree.column(key, width=width)
        sb_posts = ttk.Scrollbar(posts_wrap, orient="vertical", command=self.posts_tree.yview)
        self.posts_tree.configure(yscrollcommand=sb_posts.set)
        self.posts_tree.pack(side="left", fill="both", expand=True)
        sb_posts.pack(side="right", fill="y")
        self.posts_tree.bind("<<TreeviewSelect>>", self._on_select_post)

        # 4. Selected Post Detail & Comments Underneath (Light Cards — zero black Listbox!)
        interact = ttk.LabelFrame(self.posts_tab, text="Chi tiết bài viết & Bình luận bên dưới", padding=8)
        interact.pack(fill="both", expand=True)

        bar = ttk.Frame(interact)
        bar.pack(fill="x", pady=(0, 6))
        self.like_btn = ttk.Button(bar, text="Thích bài viết", command=self._handle_toggle_like, state="disabled")
        self.like_btn.pack(side="left")
        self.btn_report_post = ttk.Button(bar, text="Báo cáo", command=self._handle_report_post, state="disabled")
        self.btn_report_post.pack(side="left", padx=(6, 0))
        self.post_meta_lbl = ttk.Label(
            bar,
            text="Chọn một bài viết bên trên để xem chi tiết và bình luận.",
            foreground="#475569",
        )
        self.post_meta_lbl.pack(side="left", padx=10)

        # Full post content preview strip (clean soft card inside dedicated slot above comments)
        self._preview_slot = ttk.Frame(interact)
        self._preview_slot.pack(fill="x")
        self.post_preview_lbl = ctk.CTkLabel(
            self._preview_slot,
            text="",
            fg_color=PALETTE["bg_subtle"],
            text_color=PALETTE["text_main"],
            font=ui_font(12),
            corner_radius=8,
            anchor="w",
            justify="left",
            wraplength=760,
            padx=10,
            pady=6,
        )

        # Scrollable light comment cards container
        self.comments_cards_frame = ctk.CTkScrollableFrame(
            interact,
            fg_color=PALETTE["bg_canvas"],
            corner_radius=10,
            border_width=1,
            border_color=PALETTE["border"],
            height=115,
            scrollbar_button_color=PALETTE["border_strong"],
        )
        self.comments_cards_frame.pack(fill="both", expand=True, pady=(0, 6))
        self._render_comment_cards()

        # Hidden compatibility Listbox ref (styled light so it's never dark even if inspected)
        self.comments_list = tk.Listbox(
            interact,
            height=1,
            bg="#FFFFFF",
            fg=PALETTE["text_main"],
            font=(UI_FONT, 10),
            relief="flat",
        )

        # Comment composer row (never clipped on the right!)
        c_row = ctk.CTkFrame(interact, fg_color="transparent")
        c_row.pack(fill="x")
        self.comment_var = tk.StringVar()
        c_ent = ctk.CTkEntry(
            c_row,
            textvariable=self.comment_var,
            placeholder_text="Viết bình luận cho bài viết đang chọn...",
            height=34,
            corner_radius=17,
            fg_color="#FFFFFF",
            border_color=PALETTE["border_strong"],
            text_color=PALETTE["text_main"],
            font=ui_font(12),
        )
        c_ent.pack(side="left", fill="x", expand=True, padx=(0, 8))
        c_ent.bind("<Return>", lambda _e: self._handle_add_comment())
        ctk.CTkButton(
            c_row,
            text="Gửi bình luận",
            command=self._handle_add_comment,
            fg_color=PALETTE["student_accent"],
            hover_color=PALETTE["accent_hover"],
            text_color="#FFFFFF",
            font=ui_font(12, "bold"),
            corner_radius=17,
            height=34,
            width=112,
        ).pack(side="right")

    def _build_friends_tab(self) -> None:
        search_box = ttk.LabelFrame(self.friends_tab, text="Tìm bạn học & Gửi lời mời kết bạn", padding=8)
        search_box.pack(fill="x", pady=(0, 8))

        flt = ttk.Frame(search_box)
        flt.pack(fill="x", pady=(0, 6))
        ttk.Label(flt, text="Tên / MSSV / Email:").pack(side="left")
        self.f_query = tk.StringVar()
        f_ent = ttk.Entry(flt, textvariable=self.f_query, width=32)
        f_ent.pack(side="left", padx=(6, 8))
        f_ent.bind("<Return>", lambda _e: self.search_students())
        ttk.Button(flt, text="Tìm kiếm", command=self.search_students).pack(side="left")
        self.btn_send_fr = ttk.Button(
            flt,
            text="Gửi lời mời kết bạn",
            command=self._handle_send_friend_request,
            state="disabled",
        )
        self.btn_send_fr.pack(side="left", padx=8)

        search_wrap = ttk.Frame(search_box)
        search_wrap.pack(fill="x")
        cols = ("id", "ho_ten", "mssv", "lop", "quan_he")
        self.search_tree = ttk.Treeview(search_wrap, columns=cols, show="headings", height=5)
        for key, label, width in [
            ("id", "Mã SV", 60),
            ("ho_ten", "Họ và tên", 200),
            ("mssv", "MSSV", 110),
            ("lop", "Lớp", 190),
            ("quan_he", "Trạng thái quan hệ", 150),
        ]:
            self.search_tree.heading(key, text=label)
            self.search_tree.column(key, width=width)
        sb_search = ttk.Scrollbar(search_wrap, orient="vertical", command=self.search_tree.yview)
        self.search_tree.configure(yscrollcommand=sb_search.set)
        self.search_tree.pack(side="left", fill="x", expand=True)
        sb_search.pack(side="right", fill="y")
        self.search_tree.bind("<<TreeviewSelect>>", self._on_select_search_student)

        rel_box = ttk.LabelFrame(self.friends_tab, text="Lời mời Kết bạn & Danh sách Bạn bè", padding=8)
        rel_box.pack(fill="both", expand=True)

        rel_wrap = ttk.Frame(rel_box)
        rel_wrap.pack(fill="both", expand=True, pady=(0, 6))
        rel_cols = ("kb_id", "loai", "ho_ten", "mssv", "lop", "trang_thai")
        self.rel_tree = ttk.Treeview(rel_wrap, columns=rel_cols, show="headings", height=7)
        for key, label, width in [
            ("kb_id", "Mã KB", 60),
            ("loai", "Phân loại", 120),
            ("ho_ten", "Bạn học", 190),
            ("mssv", "MSSV", 110),
            ("lop", "Lớp", 160),
            ("trang_thai", "Trạng thái", 110),
        ]:
            self.rel_tree.heading(key, text=label)
            self.rel_tree.column(key, width=width)
        sb_rel = ttk.Scrollbar(rel_wrap, orient="vertical", command=self.rel_tree.yview)
        self.rel_tree.configure(yscrollcommand=sb_rel.set)
        self.rel_tree.pack(side="left", fill="both", expand=True)
        sb_rel.pack(side="right", fill="y")
        self.rel_tree.bind("<<TreeviewSelect>>", self._on_select_relation)

        act = ttk.Frame(rel_box)
        act.pack(fill="x")
        ttk.Button(act, text="Tải lại bạn bè", command=self.load_friends).pack(side="left")
        self.btn_accept_fr = ttk.Button(
            act, text="Chấp nhận lời mời", command=lambda: self._handle_respond_friend(True), state="disabled"
        )
        self.btn_accept_fr.pack(side="left", padx=6)
        self.btn_reject_fr = ttk.Button(
            act, text="Từ chối lời mời", command=lambda: self._handle_respond_friend(False), state="disabled"
        )
        self.btn_reject_fr.pack(side="left")
        self.btn_remove_fr = ttk.Button(
            act, text="Hủy kết bạn / Thu hồi", command=self._handle_remove_friend, state="disabled"
        )
        self.btn_remove_fr.pack(side="left", padx=6)
        self.btn_chat_fr = None
        if callable(self._on_open_chat):
            self.btn_chat_fr = ttk.Button(
                act, text="Nhắn tin", command=self._handle_chat_selected_friend, state="disabled"
            )
            self.btn_chat_fr.pack(side="right")

    def _on_select_search_student(self, _event=None) -> None:
        sel = self.search_tree.selection()
        if not sel:
            self.btn_send_fr.configure(state="disabled")
            return
        u = self._search_users_by_id.get(int(sel[0])) or {}
        can_send = u.get("QuanHe") == "ChuaKetBan"
        self.btn_send_fr.configure(state="normal" if can_send else "disabled")

    def _on_select_relation(self, _event=None) -> None:
        sel = self.rel_tree.selection()
        if not sel:
            self.btn_accept_fr.configure(state="disabled")
            self.btn_reject_fr.configure(state="disabled")
            self.btn_remove_fr.configure(state="disabled")
            if self.btn_chat_fr is not None:
                self.btn_chat_fr.configure(state="disabled")
            return
        rel_type = self._rel_type_by_kb_id.get(int(sel[0]), "")
        is_incoming = rel_type == "Lời mời đến"
        can_remove = rel_type in {"Đã gửi", "Bạn bè"}
        self.btn_accept_fr.configure(state="normal" if is_incoming else "disabled")
        self.btn_reject_fr.configure(state="normal" if is_incoming else "disabled")
        self.btn_remove_fr.configure(state="normal" if can_remove else "disabled")
        if self.btn_chat_fr is not None:
            self.btn_chat_fr.configure(state="normal")

    def _on_scope_changed(self, label: str) -> None:
        self._post_scope = "mine" if label == "Bài viết của tôi" else "all"
        if self._token():
            self.load_posts()
        else:
            self._render_posts_tree()

    def set_posts_scope(self, scope: str) -> None:
        """Programmatically switch between 'all' and 'mine' posts filter."""
        self._post_scope = "mine" if scope == "mine" else "all"
        try:
            self.post_scope_seg.set("Bài viết của tôi" if self._post_scope == "mine" else "Tất cả bài viết")
        except Exception:
            pass
        self._render_posts_tree()

    def _update_owner_buttons(self, *, is_owner: bool, has_selection: bool) -> None:
        can_edit = bool(has_selection and is_owner)
        self.btn_update_post.configure(state="normal" if can_edit else "disabled")
        self.btn_delete_post.configure(state="normal" if can_edit else "disabled")
        self.like_btn.configure(state="normal" if has_selection else "disabled")
        if not has_selection:
            self.owner_hint_lbl.config(text="")
            self.btn_report_post.configure(state="disabled")
        elif is_owner:
            self.owner_hint_lbl.config(text="Bài viết của bạn — có thể chỉnh sửa hoặc xóa.", foreground="#15803d")
            self.btn_report_post.configure(state="disabled")
        else:
            self.owner_hint_lbl.config(
                text="Chỉ tác giả mới có quyền sửa hoặc xóa bài viết này.",
                foreground="#64748b",
            )
            self.btn_report_post.configure(state="normal")

    def refresh_all(self) -> None:
        self._load_communities()
        if self._token():
            self.load_posts()
            self.load_friends()

    def _choose_attachment(self) -> None:
        path = filedialog.askopenfilename(title="Chọn tệp đính kèm minh họa")
        if path:
            self.post_attach_var.set(path)

    def _load_communities(self) -> None:
        base = self._server_url()

        def on_done(res):
            status, data = res
            if status != 200:
                return
            items = data.get("items", [])
            self._communities = items
            labels = [f"#{it['MaCongDong']} [{it['CapDo']}] {it['TenCongDong']}" for it in items]
            self.post_comm_cb["values"] = labels
            if labels and not self.post_comm_var.get():
                me = self._get_current_user() if callable(self._get_current_user) else None
                my_lop = me.get("MaLop") if isinstance(me, dict) else None
                default_idx = 0
                if my_lop is not None:
                    for i, it in enumerate(items):
                        if int(it["MaCongDong"]) == int(my_lop):
                            default_idx = i
                            break
                self.post_comm_cb.current(default_idx)

        self._run_async(lambda: tcp_command(base, "M02", "COMMUNITIES_TREE", retries=2), on_done)

    def _selected_community_id(self) -> int | None:
        idx = self.post_comm_cb.current()
        if 0 <= idx < len(self._communities):
            return int(self._communities[idx]["MaCongDong"])
        return None

    def _clear_post_form(self) -> None:
        self._selected_post_id = None
        if self.posts_tree.selection():
            self.posts_tree.selection_remove(*self.posts_tree.selection())
        self.post_edit_id.set("")
        self.post_attach_var.set("")
        self.post_text.delete("1.0", tk.END)
        self._comments_data = []
        self.comments_list.delete(0, tk.END)
        self._render_comment_cards()
        self.post_preview_lbl.pack_forget()
        self.post_meta_lbl.config(text="Chọn một bài viết bên trên để xem chi tiết và bình luận.")
        self.like_btn.config(text="Thích bài viết")
        self._update_owner_buttons(is_owner=False, has_selection=False)

    def _render_posts_tree(self) -> None:
        for iid in self.posts_tree.get_children():
            self.posts_tree.delete(iid)
        my_id = self._current_user_id()
        rows = self._all_posts
        if self._post_scope == "mine" and my_id is not None:
            rows = [p for p in rows if p.get("MaNguoiDung") is not None and int(p["MaNguoiDung"]) == my_id]
        self._posts_by_id = {int(p["MaBaiViet"]): p for p in self._all_posts}
        for post in rows:
            pid = int(post["MaBaiViet"])
            preview = (post.get("NoiDung") or "").replace("\n", " ")[:68]
            cat_vi = _CAT_LABELS.get(post.get("DanhMuc") or "", post.get("DanhMuc") or "")
            author_txt = post.get("TenTacGia") or ""
            if my_id is not None and post.get("MaNguoiDung") is not None and int(post["MaNguoiDung"]) == my_id:
                author_txt = f"{author_txt} (Bạn)"
            self.posts_tree.insert(
                "",
                "end",
                iid=str(pid),
                values=(
                    pid,
                    author_txt,
                    post.get("TenCongDong") or "",
                    cat_vi,
                    post.get("SoLuotThich", 0),
                    post.get("SoBinhLuan", 0),
                    preview,
                ),
            )
        if self._selected_post_id and str(self._selected_post_id) in self.posts_tree.get_children():
            post = self._posts_by_id[self._selected_post_id]
            self.posts_tree.selection_set(str(self._selected_post_id))
            self.like_btn.config(text="Đã thích" if post.get("liked_by_me") else "Thích bài viết")
            self.post_meta_lbl.config(
                text=f"Bài #{self._selected_post_id} • {post.get('TenTacGia')} • Thích: {post.get('SoLuotThich', 0)} • Bình luận: {post.get('SoBinhLuan', 0)}"
            )
            full_body = (post.get("NoiDung") or "").strip()
            if full_body:
                self.post_preview_lbl.configure(text=full_body)
                self.post_preview_lbl.pack(fill="x", pady=(0, 6))
            self._update_owner_buttons(is_owner=self._is_own_post(post), has_selection=True)
        elif self._selected_post_id:
            self._clear_post_form()
        scope_txt = "bài viết của bạn" if self._post_scope == "mine" else "bài viết"
        self._set_status(f"Đang hiển thị {len(rows)} {scope_txt}.", False)

    def load_posts(self) -> None:
        tok = self._token()
        if not tok:
            self._set_status("Cần đăng nhập tài khoản trước khi xem bài viết.", True)
            return
        params: dict[str, object] = {"limit": 100}
        if self._post_scope == "mine":
            params["mine"] = True
        if self.p_search.get().strip():
            params["search"] = self.p_search.get().strip()
        addr = self._server_url()

        def on_done(res):
            status, data = res
            if status != 200:
                self._set_status(data.get("detail", f"Không tải được bài viết (mã {status})."), True)
                return
            self._all_posts = [p for p in (data.get("items") or []) if isinstance(p, dict)]
            self._render_posts_tree()

        self._run_async(lambda: tcp_command(addr, "M03", "POST_LIST", params, token=tok, retries=2), on_done)

    def _on_select_post(self, _event=None) -> None:
        sel = self.posts_tree.selection()
        if not sel:
            return
        pid = int(sel[0])
        self._selected_post_id = pid
        post = self._posts_by_id.get(pid)
        if not post:
            return
        is_owner = self._is_own_post(post)
        if is_owner:
            self.post_edit_id.set(str(pid))
            comm_id = post.get("MaCongDong")
            if comm_id is not None:
                matched = False
                for idx, comm in enumerate(self._communities):
                    if int(comm["MaCongDong"]) == int(comm_id):
                        self.post_comm_cb.current(idx)
                        matched = True
                        break
                if not matched:
                    self.post_comm_var.set("")
            self.post_cat_var.set(post.get("DanhMuc") or "HocTap")
            self.post_attach_var.set(post.get("TepDinhKem") or "")
            self.post_text.delete("1.0", tk.END)
            self.post_text.insert("1.0", post.get("NoiDung") or "")
        else:
            # Preserve any unsaved draft in post_text when viewing another student's post; only clear edit target!
            if self.post_edit_id.get().strip():
                self.post_edit_id.set("")
                self.post_text.delete("1.0", tk.END)
                self.post_attach_var.set("")

        self._update_owner_buttons(is_owner=is_owner, has_selection=True)
        self.like_btn.config(text="Đã thích" if post.get("liked_by_me") else "Thích bài viết")
        created_txt = format_relative_time(post.get("NgayTao"))
        ts_part = f" • {created_txt}" if created_txt else ""
        self.post_meta_lbl.config(
            text=f"Bài #{pid} • {post.get('TenTacGia')}{ts_part} • Thích: {post.get('SoLuotThich', 0)} • Bình luận: {post.get('SoBinhLuan', 0)}"
        )
        full_body = (post.get("NoiDung") or "").strip()
        if full_body:
            self.post_preview_lbl.configure(text=full_body)
            self.post_preview_lbl.pack(fill="x", pady=(0, 6))
        else:
            self.post_preview_lbl.pack_forget()
        self._load_comments(pid)

    def _render_comment_cards(self) -> None:
        for child in self.comments_cards_frame.winfo_children():
            child.destroy()

        if not self._selected_post_id:
            ctk.CTkLabel(
                self.comments_cards_frame,
                text="Chọn một bài viết ở bảng trên để xem và gửi bình luận.",
                font=ui_font(11),
                text_color=PALETTE["text_light"],
            ).pack(pady=18)
            return

        if not self._comments_data:
            ctk.CTkLabel(
                self.comments_cards_frame,
                text="Chưa có bình luận nào. Hãy viết bình luận đầu tiên ở ô bên dưới!",
                font=ui_font(11),
                text_color=PALETTE["text_light"],
            ).pack(pady=18)
            return

        my_id = self._current_user_id()
        post = self._posts_by_id.get(self._selected_post_id) or {}
        post_owner_id = post.get("MaNguoiDung")

        for c in self._comments_data:
            card = ctk.CTkFrame(
                self.comments_cards_frame,
                fg_color="#FFFFFF",
                corner_radius=10,
                border_width=1,
                border_color=PALETTE["border"],
            )
            card.pack(fill="x", pady=3, padx=2)
            inner = ctk.CTkFrame(card, fg_color="transparent")
            inner.pack(fill="x", padx=10, pady=7)

            top = ctk.CTkFrame(inner, fg_color="transparent")
            top.pack(fill="x")
            author_nm = c.get("TenNguoiBinhLuan") or f"Thành viên #{c.get('MaNguoiDung', '')}"
            ctk.CTkLabel(
                top,
                text=author_nm,
                font=ui_font(11, "bold"),
                text_color=PALETTE["text_main"],
            ).pack(side="left")
            rel_t = format_relative_time(c.get("NgayTao"))
            if rel_t:
                ctk.CTkLabel(
                    top,
                    text=f"· {rel_t}",
                    font=ui_font(10),
                    text_color=PALETTE["text_light"],
                ).pack(side="left", padx=(6, 0))

            cid = c.get("MaBinhLuan")
            cmt_uid = c.get("MaNguoiDung")
            can_del = (
                cid is not None
                and my_id is not None
                and (
                    (cmt_uid is not None and int(cmt_uid) == my_id)
                    or (post_owner_id is not None and int(post_owner_id) == my_id)
                )
            )
            if can_del:
                ctk.CTkButton(
                    top,
                    text="Xóa",
                    command=lambda comment_id=int(cid): self._delete_comment_by_id(comment_id),
                    fg_color="transparent",
                    hover_color=PALETTE["danger_bg"],
                    text_color=PALETTE["danger"],
                    font=ui_font(10, "bold"),
                    corner_radius=6,
                    height=20,
                    width=40,
                ).pack(side="right")

            ctk.CTkLabel(
                inner,
                text=c.get("NoiDung") or "",
                font=ui_font(12),
                text_color=PALETTE["text_main"],
                wraplength=700,
                justify="left",
                anchor="w",
            ).pack(fill="x", pady=(3, 0))

    def _load_comments(self, post_id: int) -> None:
        tok = self._token()
        if not tok:
            return
        addr = self._server_url()

        def on_done(res):
            status, data = res
            if status != 200:
                return
            if self._selected_post_id != post_id:
                return
            self._comments_data = data.get("items", [])
            self.comments_list.delete(0, tk.END)
            for c in self._comments_data:
                self.comments_list.insert(tk.END, f"[{c.get('TenNguoiBinhLuan')}] {c.get('NoiDung')}")
            self._render_comment_cards()

        self._run_async(
            lambda: tcp_command(addr, "M03", "COMMENT_LIST", {"post_id": post_id}, token=tok, retries=2),
            on_done,
        )

    def _handle_report_post(self) -> None:
        pid = self._selected_post_id
        if not pid:
            self._set_status("Chọn một bài viết trước khi báo cáo vi phạm.", True)
            return
        post = self._posts_by_id.get(pid) or {}
        if self._is_own_post(post):
            self._set_status("Bạn không cần báo cáo bài viết của chính mình.", True)
            return
        ReportViolationDialog(
            self,
            get_server_url=self._server_url,
            get_token=self._token,
            loai_noi_dung="BaiViet",
            id_noi_dung=pid,
            target_label=f"Bài viết #{pid} của {post.get('TenTacGia', 'thành viên')}",
            on_submitted=lambda msg: self._set_status(msg, False),
        )

    def _delete_comment_by_id(self, comment_id: int) -> None:
        tok = self._token()
        pid = self._selected_post_id
        if not tok or not pid:
            return
        addr = self._server_url()

        def on_done(res):
            status, data = res
            if status == 200:
                self._set_status("Đã xóa bình luận.", False)
                self._load_comments(pid)
                self.load_posts()
            else:
                self._set_status(data.get("detail", f"Không thể xóa bình luận (mã {status})."), True)

        self._run_async(
            lambda: tcp_command(addr, "M03", "COMMENT_DELETE", {"post_id": pid, "comment_id": comment_id}, token=tok),
            on_done,
        )

    def _handle_delete_comment(self) -> None:
        sel = self.comments_list.curselection()
        if not sel:
            self._set_status("Bấm nút 'Xóa' ngay bên phải bình luận của bạn để xóa.", True)
            return
        idx = sel[0]
        if 0 <= idx < len(self._comments_data):
            cid = self._comments_data[idx].get("MaBinhLuan")
            if cid:
                self._delete_comment_by_id(int(cid))

    def _handle_create_post(self) -> None:
        tok = self._token()
        cid = self._selected_community_id()
        if not tok or not cid:
            self._set_status("Vui lòng đăng nhập và chọn Cộng đồng trước khi đăng bài.", True)
            return
        content = self.post_text.get("1.0", tk.END).strip()
        if not content:
            self._set_status("Nội dung bài viết không được để trống.", True)
            return
        payload = {
            "cong_dong_id": cid,
            "danh_muc": self.post_cat_var.get(),
            "noi_dung": content,
            "tep_dinh_kem": self.post_attach_var.get().strip() or None,
        }
        addr = self._server_url()

        def on_done(res):
            status, data = res
            if status == 201:
                self._set_status(data.get("message", "Đã đăng bài viết."), False)
                self._clear_post_form()
                self.load_posts()
            else:
                self._set_status(data.get("detail", f"Đăng bài thất bại (mã {status})."), True)

        self._run_async(lambda: tcp_command(addr, "M03", "POST_CREATE", payload, token=tok), on_done)

    def _handle_update_post(self) -> None:
        tok = self._token()
        pid = self.post_edit_id.get().strip()
        if not tok or not pid:
            self._set_status("Chọn bài viết của chính bạn để chỉnh sửa.", True)
            return
        post = self._posts_by_id.get(int(pid))
        if post and not self._is_own_post(post):
            self._set_status("Bạn chỉ có thể chỉnh sửa bài viết của chính mình.", True)
            return
        payload = {
            "post_id": int(pid),
            "danh_muc": self.post_cat_var.get(),
            "noi_dung": self.post_text.get("1.0", tk.END).strip(),
            "tep_dinh_kem": self.post_attach_var.get().strip() or None,
        }
        cid = self._selected_community_id()
        if cid is not None:
            payload["cong_dong_id"] = cid
        addr = self._server_url()

        def on_done(res):
            status, data = res
            if status == 200:
                self._set_status(data.get("message", "Đã cập nhật bài viết."), False)
                self.load_posts()
            else:
                self._set_status(data.get("detail", f"Cập nhật thất bại (mã {status})."), True)

        self._run_async(lambda: tcp_command(addr, "M03", "POST_UPDATE", payload, token=tok), on_done)

    def _handle_delete_post(self) -> None:
        tok = self._token()
        pid = self.post_edit_id.get().strip()
        if not tok or not pid:
            self._set_status("Chọn bài viết của chính bạn để xóa.", True)
            return
        post = self._posts_by_id.get(int(pid))
        if post and not self._is_own_post(post):
            self._set_status("Bạn chỉ có thể xóa bài viết của chính mình.", True)
            return
        if not messagebox.askyesno("Xác nhận xóa bài viết", f"Bạn có chắc muốn xóa bài viết #{pid} của mình?"):
            return
        addr = self._server_url()

        def on_done(res):
            status, data = res
            if status == 200:
                self._set_status(data.get("message", "Đã xóa bài viết."), False)
                self._clear_post_form()
                self.load_posts()
            else:
                self._set_status(data.get("detail", f"Xóa bài thất bại (mã {status})."), True)

        self._run_async(lambda: tcp_command(addr, "M03", "POST_DELETE", {"post_id": int(pid)}, token=tok), on_done)

    def _handle_toggle_like(self) -> None:
        tok = self._token()
        pid = self._selected_post_id
        if not tok or not pid:
            self._set_status("Chọn một bài viết trước khi bấm Thích.", True)
            return
        addr = self._server_url()

        def on_done(res):
            status, data = res
            if status == 200:
                self._set_status(data.get("message", "Đã cập nhật tương tác."), False)
                self.load_posts()
            else:
                self._set_status(data.get("detail", f"Lỗi thao tác Thích (mã {status})."), True)

        self._run_async(lambda: tcp_command(addr, "M03", "POST_LIKE", {"post_id": pid}, token=tok), on_done)

    def _handle_add_comment(self) -> None:
        tok = self._token()
        pid = self._selected_post_id
        text = self.comment_var.get().strip()
        if not tok or not pid or not text:
            self._set_status("Chọn bài viết và nhập nội dung bình luận.", True)
            return
        addr = self._server_url()

        def on_done(res):
            status, data = res
            if status == 201:
                self.comment_var.set("")
                self._load_comments(pid)
                self.load_posts()
                self._set_status("Đã gửi bình luận.", False)
            else:
                self._set_status(data.get("detail", f"Bình luận thất bại (mã {status})."), True)

        self._run_async(
            lambda: tcp_command(addr, "M03", "COMMENT_CREATE", {"post_id": pid, "noi_dung": text}, token=tok),
            on_done,
        )

    def search_students(self) -> None:
        tok = self._token()
        if not tok:
            self._set_status("Cần đăng nhập trước khi tìm bạn học.", True)
            return
        q = self.f_query.get().strip()
        payload = {"q": q} if q else {}
        addr = self._server_url()

        def on_done(res):
            status, data = res
            if status != 200:
                self._set_status(data.get("detail", f"Tìm kiếm thất bại (mã {status})."), True)
                return
            for iid in self.search_tree.get_children():
                self.search_tree.delete(iid)
            self._search_users_by_id.clear()
            for u in data.get("items", []):
                uid = int(u["MaNguoiDung"])
                self._search_users_by_id[uid] = u
                self.search_tree.insert(
                    "",
                    "end",
                    iid=str(uid),
                    values=(
                        uid,
                        u.get("HoTen") or "",
                        u.get("MaSinhVien") or "-",
                        u.get("TenLop") or "-",
                        _REL_LABELS.get(u.get("QuanHe") or "", u.get("QuanHe") or ""),
                    ),
                )
            self._on_select_search_student()
            self._set_status(f"Tìm thấy {len(data.get('items', []))} bạn học.", False)

        self._run_async(lambda: tcp_command(addr, "M03", "FRIEND_SEARCH", payload, token=tok, retries=2), on_done)

    def load_friends(self) -> None:
        tok = self._token()
        if not tok:
            return
        addr = self._server_url()

        def on_done(res):
            status, data = res
            if status != 200:
                return
            for iid in self.rel_tree.get_children():
                self.rel_tree.delete(iid)
            self._rel_peer_by_kb_id.clear()
            self._rel_type_by_kb_id.clear()
            groups = [
                ("Lời mời đến", data.get("incoming_requests", [])),
                ("Đã gửi", data.get("outgoing_requests", [])),
                ("Bạn bè", data.get("friends", [])),
            ]
            for label, rows in groups:
                for row in rows:
                    peer = row.get("peer", {})
                    kb_id = int(row["MaKetBan"])
                    self._rel_peer_by_kb_id[kb_id] = peer
                    self._rel_type_by_kb_id[kb_id] = label
                    self.rel_tree.insert(
                        "",
                        "end",
                        iid=str(kb_id),
                        values=(
                            kb_id,
                            label,
                            peer.get("HoTen") or "",
                            peer.get("MaSinhVien") or "-",
                            peer.get("TenLop") or "-",
                            _REL_LABELS.get(row.get("TrangThai") or "", row.get("TrangThai") or ""),
                        ),
                    )
            self._on_select_relation()

        self._run_async(lambda: tcp_command(addr, "M03", "FRIEND_LIST", token=tok, retries=2), on_done)

    def _handle_send_friend_request(self) -> None:
        tok = self._token()
        sel = self.search_tree.selection()
        if not tok or not sel:
            self._set_status("Chọn một sinh viên trong danh sách tìm kiếm để gửi lời mời.", True)
            return
        target_id = int(sel[0])
        addr = self._server_url()

        def on_done(res):
            status, data = res
            if status == 201:
                self._set_status(data.get("message", "Đã gửi lời mời kết bạn."), False)
                self.search_students()
                self.load_friends()
            else:
                self._set_status(data.get("detail", f"Gửi lời mời thất bại (mã {status})."), True)

        self._run_async(
            lambda: tcp_command(addr, "M03", "FRIEND_REQUEST", {"ma_nguoi_nhan": target_id}, token=tok),
            on_done,
        )

    def _handle_respond_friend(self, accept: bool) -> None:
        tok = self._token()
        sel = self.rel_tree.selection()
        if not tok or not sel:
            self._set_status("Chọn một lời mời đến trong bảng bên dưới.", True)
            return
        fid = int(sel[0])
        addr = self._server_url()

        def on_done(res):
            status, data = res
            if status == 200:
                self._set_status(data.get("message", "Đã phản hồi lời mời."), False)
                self.load_friends()
                if self.f_query.get().strip() or self.search_tree.get_children():
                    self.search_students()
            else:
                self._set_status(data.get("detail", f"Phản hồi thất bại (mã {status})."), True)

        self._run_async(
            lambda: tcp_command(addr, "M03", "FRIEND_RESPOND", {"friendship_id": fid, "chap_nhan": accept}, token=tok),
            on_done,
        )

    def _handle_chat_selected_friend(self) -> None:
        sel = self.rel_tree.selection()
        if not sel:
            self._set_status("Chọn một người bạn trong danh sách để mở nhắn tin.", True)
            return
        peer = self._rel_peer_by_kb_id.get(int(sel[0])) or {}
        uid = peer.get("MaNguoiDung")
        if uid and callable(self._on_open_chat):
            self._on_open_chat("user", int(uid), peer.get("HoTen") or f"Bạn #{uid}")

    def _handle_remove_friend(self) -> None:
        tok = self._token()
        sel = self.rel_tree.selection()
        if not tok or not sel:
            self._set_status("Chọn một dòng kết bạn trong bảng để hủy.", True)
            return
        if not messagebox.askyesno("Xác nhận", "Bạn có chắc muốn hủy kết bạn hoặc thu hồi lời mời này?"):
            return
        fid = int(sel[0])
        addr = self._server_url()

        def on_done(res):
            status, data = res
            if status == 200:
                self._set_status(data.get("message", "Đã xóa quan hệ kết bạn."), False)
                self.load_friends()
                if self.f_query.get().strip() or self.search_tree.get_children():
                    self.search_students()
            else:
                self._set_status(data.get("detail", f"Thao tác thất bại (mã {status})."), True)

        self._run_async(lambda: tcp_command(addr, "M03", "FRIEND_REMOVE", {"friendship_id": fid}, token=tok), on_done)
