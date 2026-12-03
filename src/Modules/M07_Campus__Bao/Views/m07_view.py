"""Tkinter Desktop View cho M7: Campus (Tin tức, Học bổng, Sự kiện) và ủy quyền chuyên mục (Bảo)."""
from __future__ import annotations

import tkinter as tk
from datetime import datetime, timedelta
from tkinter import messagebox, ttk

from client_ui import ReportViolationDialog
from src.Shared.tcp_view_client import tcp_command

from src.Modules.M06_NhomHoc__Bao.Views.view_helpers import (
    CAMPUS_CATEGORY_LABELS,
    CAMPUS_STATUS_LABELS,
    ROLE_LABELS,
    QuickAuthBar,
    code_from_label,
    format_community_label,
    format_short_dt,
    format_tcp_error,
    label_from_code,
    resolve_auth_token,
    resolve_server_url,
    run_async_tk,
    run_standalone_view,
)

_CATEGORIES = ["SuKien", "HocBong", "ThucTap", "CLB", "ThongBao"]
_STATUSES = ["CongBo", "BanNhap", "DaAn"]
_CATEGORY_LABELS = [CAMPUS_CATEGORY_LABELS[c] for c in _CATEGORIES]
_STATUS_LABELS = [CAMPUS_STATUS_LABELS[s] for s in _STATUSES]


class Module07View(ttk.Frame):
    """Màn hình Desktop Tkinter cho Bảng tin Campus — gọn gàng, phân quyền theo chuyên mục."""

    def __init__(
        self,
        parent,
        server_url: str = "127.0.0.1:9000",
        auth_token: str = "",
        get_token=None,
        get_server_url=None,
        embedded_shell: bool = False,
    ):
        super().__init__(parent, padding=10)
        self.server_url = server_url or "127.0.0.1:9000"
        self.auth_token = auth_token
        self._get_token_cb = get_token
        self._get_server_url_cb = get_server_url
        self._embedded_shell = embedded_shell

        self._communities: list[dict] = []
        self._student_news: dict[int, dict] = {}
        self._admin_news: dict[int, dict] = {}
        self._selected_admin_id: int | None = None
        self._editing_news_id: int | None = None
        self._page_offset: int = 0
        self._page_limit: int = 12
        self._total_student_news: int = 0
        self._quick_auth: QuickAuthBar | None = None
        self._active_section: str = "student"

        self._my_permissions: dict = {
            "is_super_admin": False,
            "allowed_categories": [],
            "can_manage_any": False,
            "can_delegate": False,
        }

        self._create_dialog: tk.Toplevel | None = None
        self.dlg_cat_cb: ttk.Combobox | None = None
        self.dlg_comm_cb: ttk.Combobox | None = None
        self.dlg_body_text: tk.Text | None = None
        self.dlg_title_var = tk.StringVar()
        self.dlg_cat_var = tk.StringVar(value=CAMPUS_CATEGORY_LABELS["SuKien"])
        self.dlg_comm_var = tk.StringVar()
        self.dlg_status_var = tk.StringVar(value=CAMPUS_STATUS_LABELS["CongBo"])
        self.dlg_exp_var = tk.StringVar(value=(datetime.now() + timedelta(days=30)).strftime("%Y-%m-%d"))

        self._perm_dialog: tk.Toplevel | None = None
        self.perm_tree: ttk.Treeview | None = None
        self.perm_selected_lbl: ttk.Label | None = None
        self._perm_users: dict[int, dict] = {}
        self._selected_perm_uid: int | None = None
        self._perm_cat_vars: dict[str, tk.BooleanVar] = {c: tk.BooleanVar(value=False) for c in _CATEGORIES}

        self._build_header()
        if not self._has_external_token_provider():
            self._quick_auth = QuickAuthBar(self, self._server_url, on_login=self._on_quick_login)
            self._quick_auth.pack(fill="x", pady=(0, 8))
        self._build_nav_bar()
        self._build_pages()

        self.show_section("admin" if (self._is_embedded_in_admin() and self._token()) else "student")
        self._apply_permission_visibility()
        if not self._embedded_shell:
            self.after(200, self.load_initial_data)

    def _has_external_token_provider(self) -> bool:
        if self._get_token_cb or self.auth_token:
            return True
        cur = getattr(self, "master", None)
        while cur is not None:
            for attr in ("_get_token_cb", "get_token", "_token", "auth_token", "access_token"):
                if getattr(cur, attr, None) is not None:
                    return True
            cur = getattr(cur, "master", None)
        return False

    def _is_embedded_in_admin(self) -> bool:
        cur = getattr(self, "master", None)
        while cur is not None:
            if hasattr(cur, "reports_tree") and hasattr(cur, "users_tree"):
                return True
            cur = getattr(cur, "master", None)
        return False

    def _server_url(self) -> str:
        if self._get_server_url_cb:
            return str(self._get_server_url_cb() or self.server_url).strip().rstrip("/")
        return resolve_server_url(self.master, self.server_url)

    def _token(self) -> str:
        if self._get_token_cb:
            return str(self._get_token_cb() or "").strip()
        if self._quick_auth and self._quick_auth.token:
            return self._quick_auth.token
        return resolve_auth_token(self, self.auth_token)

    def _on_quick_login(self, token: str, _user: dict) -> None:
        self.auth_token = token
        self.load_student_news(reset_page=True)
        self.load_my_permissions()

    def _set_status(self, message: str, is_error: bool = False) -> None:
        self.status_lbl.config(text=message, foreground="#dc2626" if is_error else "#15803d")

    def load_initial_data(self) -> None:
        self.load_meta()
        self.load_student_news(reset_page=True)
        self.load_my_permissions()

    def refresh(self) -> None:
        self.load_initial_data()

    def on_session_changed(self) -> None:
        """Refresh Campus news and role/category permissions after login or logout."""
        if not self._token():
            self._close_create_dialog()
            if self._perm_dialog is not None and self._perm_dialog.winfo_exists():
                self._perm_dialog.destroy()
            self._perm_dialog = None
            self._perm_users.clear()
            self._editing_news_id = None
            self._selected_admin_id = None
            self.admin_preview_text.config(state="normal")
            self.admin_preview_text.delete("1.0", tk.END)
            self.admin_preview_text.config(state="disabled")
            self.load_my_permissions()
            self.show_section("student")
            return
        self.load_meta()
        self.load_student_news(reset_page=True)
        self.load_my_permissions()

    def _build_header(self) -> None:
        hdr = ttk.Frame(self)
        hdr.pack(fill="x", pady=(0, 6))

        self.menu_btn = ttk.Button(
            hdr,
            text="⋮",
            width=3,
            command=self._show_action_menu,
        )
        self.menu_btn.pack(side="left", padx=(0, 8))

        self.action_menu = tk.Menu(self, tearoff=0)
        self._rebuild_action_menu()

        ttk.Label(
            hdr,
            text="Bảng tin Campus",
            font=("Segoe UI", 12, "bold"),
        ).pack(side="left")
        ttk.Button(hdr, text="Làm mới", command=self.load_initial_data).pack(side="right")

        self.status_lbl = ttk.Label(
            self,
            text="Xem thông báo, sự kiện, học bổng và tin câu lạc bộ theo cộng đồng.",
            foreground="#475569",
            wraplength=860,
        )
        self.status_lbl.pack(fill="x", pady=(0, 6))

    def _rebuild_action_menu(self) -> None:
        self.action_menu.delete(0, "end")
        self.action_menu.add_command(
            label="Tin Campus",
            command=lambda: self.show_section("student"),
        )
        can_manage = bool(self._my_permissions.get("can_manage_any")) or self._is_embedded_in_admin()
        if can_manage:
            self.action_menu.add_command(
                label="Đăng tin Campus mới...",
                command=self.open_create_news_dialog,
            )
            self.action_menu.add_command(
                label="Quản trị chuyên mục",
                command=lambda: self.show_section("admin"),
            )
        if self._my_permissions.get("can_delegate"):
            self.action_menu.add_command(
                label="Ủy quyền chuyên mục...",
                command=self.open_delegation_dialog,
            )
        self.action_menu.add_separator()
        self.action_menu.add_command(
            label="Làm mới",
            command=self.load_initial_data,
        )

    def _show_action_menu(self) -> None:
        self._rebuild_action_menu()
        x = self.menu_btn.winfo_rootx()
        y = self.menu_btn.winfo_rooty() + self.menu_btn.winfo_height()
        try:
            self.action_menu.tk_popup(x, y)
        finally:
            self.action_menu.grab_release()

    def _build_nav_bar(self) -> None:
        self.nav_bar = ttk.Frame(self, padding=(2, 2))
        self.nav_bar.pack(fill="x", pady=(0, 8))

        self.nav_student_btn = ttk.Button(
            self.nav_bar,
            text="Tin Campus",
            command=lambda: self.show_section("student"),
        )
        self.nav_student_btn.pack(side="left")

        self.nav_admin_btn = ttk.Button(
            self.nav_bar,
            text="Quản trị chuyên mục",
            command=lambda: self.show_section("admin"),
        )

        self.scope_badge = ttk.Label(
            self.nav_bar,
            text="",
            foreground="#475569",
        )
        self.scope_badge.pack(side="right")

    def _build_pages(self) -> None:
        self.page_container = ttk.Frame(self)
        self.page_container.pack(fill="both", expand=True)

        self.student_page = ttk.Frame(self.page_container)
        self.admin_page = ttk.Frame(self.page_container)

        self._build_student_page()
        self._build_admin_page()

    def _apply_permission_visibility(self) -> None:
        can_manage = bool(self._my_permissions.get("can_manage_any")) or self._is_embedded_in_admin()
        can_delegate = bool(self._my_permissions.get("can_delegate"))

        if can_manage:
            if not self.nav_admin_btn.winfo_manager():
                self.nav_admin_btn.pack(side="left", padx=(8, 0), after=self.nav_student_btn)
        else:
            self.nav_admin_btn.pack_forget()
            if self._active_section == "admin":
                self.show_section("student")

        if can_delegate:
            if not self.delegate_btn.winfo_manager():
                self.delegate_btn.pack(side="right", padx=(0, 6), after=self.edit_btn)
        else:
            self.delegate_btn.pack_forget()

        self._rebuild_action_menu()
        self._update_scope_badge()

    def _update_scope_badge(self) -> None:
        perms = self._my_permissions
        if perms.get("is_super_admin"):
            text = "Quản trị tối cao (tất cả chuyên mục)"
        elif perms.get("allowed_categories"):
            cats = ", ".join(label_from_code(CAMPUS_CATEGORY_LABELS, c) for c in perms["allowed_categories"])
            text = f"Quản trị chuyên mục: {cats}"
        else:
            text = ""
        self.scope_badge.config(text=text)

    def show_section(self, section: str) -> None:
        can_manage = bool(self._my_permissions.get("can_manage_any")) or self._is_embedded_in_admin()
        target = "admin" if (section == "admin" and can_manage) else "student"
        self._active_section = target

        self.student_page.pack_forget()
        self.admin_page.pack_forget()
        if target == "admin":
            self.admin_page.pack(fill="both", expand=True)
            self.nav_student_btn.config(text="Tin Campus")
            self.nav_admin_btn.config(text="● Quản trị chuyên mục")
            if self._token() and self._my_permissions.get("can_manage_any"):
                self.load_admin_news()
        else:
            self.student_page.pack(fill="both", expand=True)
            self.nav_student_btn.config(text="● Tin Campus")
            self.nav_admin_btn.config(text="Quản trị chuyên mục")
        self._update_scope_badge()

    def _build_student_page(self) -> None:
        flt = ttk.LabelFrame(self.student_page, text="Tìm kiếm & Lọc tin", padding=8)
        flt.pack(fill="x", pady=(0, 8))

        self.s_cat_var = tk.StringVar(value="Tất cả")
        self.s_comm_var = tk.StringVar(value="Tất cả")
        self.s_search_var = tk.StringVar()

        ttk.Label(flt, text="Chuyên mục:").pack(side="left")
        ttk.Combobox(
            flt,
            textvariable=self.s_cat_var,
            values=["Tất cả", *_CATEGORY_LABELS],
            state="readonly",
            width=14,
        ).pack(side="left", padx=(4, 10))

        ttk.Label(flt, text="Phạm vi:").pack(side="left")
        self.s_comm_cb = ttk.Combobox(flt, textvariable=self.s_comm_var, state="readonly", width=26)
        self.s_comm_cb.pack(side="left", padx=(4, 10))

        ttk.Label(flt, text="Từ khóa:").pack(side="left")
        search_entry = ttk.Entry(flt, textvariable=self.s_search_var, width=24)
        search_entry.pack(side="left", padx=(4, 8))
        search_entry.bind("<Return>", lambda _e: self.load_student_news(reset_page=True))
        ttk.Button(flt, text="Lọc tin", command=lambda: self.load_student_news(reset_page=True)).pack(side="left")

        tree_wrap = ttk.LabelFrame(self.student_page, text="Danh sách tin Campus", padding=6)
        tree_wrap.pack(fill="both", expand=True)

        cols = ("DanhMuc", "TieuDe", "TenCongDong", "NgayDang", "NgayHetHan")
        self.student_tree = ttk.Treeview(tree_wrap, columns=cols, show="headings", height=9)
        for col, title, w, stretch in (
            ("DanhMuc", "Chuyên mục", 115, False),
            ("TieuDe", "Tiêu đề", 330, True),
            ("TenCongDong", "Phạm vi", 190, True),
            ("NgayDang", "Ngày đăng", 125, False),
            ("NgayHetHan", "Hết hạn", 125, False),
        ):
            self.student_tree.heading(col, text=title)
            self.student_tree.column(col, width=w, minwidth=85, stretch=stretch, anchor="w")

        vsb = ttk.Scrollbar(tree_wrap, orient="vertical", command=self.student_tree.yview)
        self.student_tree.configure(yscrollcommand=vsb.set)
        self.student_tree.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")
        self.student_tree.bind("<<TreeviewSelect>>", self._on_select_student_news)

        pager = ttk.Frame(self.student_page)
        pager.pack(fill="x", pady=6)
        self.prev_page_btn = ttk.Button(pager, text="← Trang trước", command=self._prev_page, state="disabled")
        self.prev_page_btn.pack(side="left")
        self.page_lbl = ttk.Label(pager, text="Trang 1 (0 tin)", foreground="#334155")
        self.page_lbl.pack(side="left", padx=12)
        self.next_page_btn = ttk.Button(pager, text="Trang sau →", command=self._next_page, state="disabled")
        self.next_page_btn.pack(side="left")
        self.report_news_btn = ttk.Button(
            pager, text="Báo cáo tin", command=self.report_selected_news, state="disabled"
        )
        self.report_news_btn.pack(side="right")

        detail_box = ttk.LabelFrame(self.student_page, text="Nội dung chi tiết", padding=6)
        detail_box.pack(fill="x")
        det_wrap = ttk.Frame(detail_box)
        det_wrap.pack(fill="both", expand=True)
        self.student_detail_text = tk.Text(
            det_wrap,
            height=9,
            wrap="word",
            bg="#F8FAFC",
            fg="#0F172A",
            relief="flat",
            highlightthickness=1,
            highlightbackground="#E2E8F0",
            padx=10,
            pady=8,
            state="disabled",
        )
        s_det_sb = ttk.Scrollbar(det_wrap, orient="vertical", command=self.student_detail_text.yview)
        self.student_detail_text.configure(yscrollcommand=s_det_sb.set)
        self.student_detail_text.pack(side="left", fill="both", expand=True)
        s_det_sb.pack(side="right", fill="y")

    def _build_admin_page(self) -> None:
        flt = ttk.LabelFrame(self.admin_page, text="Bộ lọc & Thao tác", padding=8)
        flt.pack(fill="x", pady=(0, 8))

        self.a_filter_status = tk.StringVar(value="Tất cả")
        self.a_filter_cat = tk.StringVar(value="Tất cả")

        ttk.Label(flt, text="Trạng thái:").pack(side="left")
        ttk.Combobox(
            flt,
            textvariable=self.a_filter_status,
            values=["Tất cả", *_STATUS_LABELS],
            state="readonly",
            width=12,
        ).pack(side="left", padx=(4, 10))
        ttk.Label(flt, text="Chuyên mục:").pack(side="left")
        self.a_filter_cat_cb = ttk.Combobox(
            flt,
            textvariable=self.a_filter_cat,
            values=["Tất cả", *_CATEGORY_LABELS],
            state="readonly",
            width=14,
        )
        self.a_filter_cat_cb.pack(side="left", padx=(4, 10))
        ttk.Button(flt, text="Tải danh sách", command=self.load_admin_news).pack(side="left")

        self.hide_btn = ttk.Button(flt, text="Ẩn tin", command=self.delete_campus_news)
        self.hide_btn.pack(side="right")
        self.edit_btn = ttk.Button(flt, text="Sửa tin...", command=self.open_edit_news_dialog)
        self.edit_btn.pack(side="right", padx=(0, 6))
        self.delegate_btn = ttk.Button(flt, text="Ủy quyền mục...", command=self.open_delegation_dialog)

        tree_wrap = ttk.LabelFrame(self.admin_page, text="Danh sách tin quản lý", padding=6)
        tree_wrap.pack(fill="both", expand=True, pady=(0, 8))

        cols = ("DanhMuc", "TieuDe", "TenCongDong", "TrangThai", "NgayHetHan", "TenQuanTriVien")
        self.admin_tree = ttk.Treeview(tree_wrap, columns=cols, show="headings", height=12)
        for col, title, w, stretch in (
            ("DanhMuc", "Chuyên mục", 110, False),
            ("TieuDe", "Tiêu đề", 260, True),
            ("TenCongDong", "Phạm vi", 170, True),
            ("TrangThai", "Trạng thái", 95, False),
            ("NgayHetHan", "Hạn tin", 120, False),
            ("TenQuanTriVien", "Người đăng", 130, False),
        ):
            self.admin_tree.heading(col, text=title)
            self.admin_tree.column(col, width=w, minwidth=85, stretch=stretch, anchor="w")

        vsb = ttk.Scrollbar(tree_wrap, orient="vertical", command=self.admin_tree.yview)
        self.admin_tree.configure(yscrollcommand=vsb.set)
        self.admin_tree.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")

        self.admin_context_menu = tk.Menu(self, tearoff=0)
        self.admin_context_menu.add_command(label="Sửa tin này...", command=self.open_edit_news_dialog)
        self.admin_context_menu.add_command(label="Ẩn tin", command=self.delete_campus_news)
        self.admin_tree.bind("<<TreeviewSelect>>", self._on_select_admin_news)
        self.admin_tree.bind("<Double-1>", lambda _e: self.open_edit_news_dialog())
        self.admin_tree.bind("<Button-3>", self._on_right_click_admin)
        self.admin_tree.bind("<Button-2>", self._on_right_click_admin)

        preview_box = ttk.LabelFrame(self.admin_page, text="Nội dung chi tiết", padding=6)
        preview_box.pack(fill="x")
        ap_wrap = ttk.Frame(preview_box)
        ap_wrap.pack(fill="both", expand=True)
        self.admin_preview_text = tk.Text(
            ap_wrap,
            height=7,
            wrap="word",
            bg="#F8FAFC",
            fg="#0F172A",
            relief="flat",
            highlightthickness=1,
            highlightbackground="#E2E8F0",
            padx=10,
            pady=8,
            state="disabled",
        )
        ap_sb = ttk.Scrollbar(ap_wrap, orient="vertical", command=self.admin_preview_text.yview)
        self.admin_preview_text.configure(yscrollcommand=ap_sb.set)
        self.admin_preview_text.pack(side="left", fill="both", expand=True)
        ap_sb.pack(side="right", fill="y")

    def _on_right_click_admin(self, event) -> None:
        iid = self.admin_tree.identify_row(event.y)
        if not iid:
            return
        self.admin_tree.selection_set(iid)
        self._on_select_admin_news()
        try:
            self.admin_context_menu.tk_popup(event.x_root, event.y_root)
        finally:
            self.admin_context_menu.grab_release()

    def _allowed_category_labels_for_actor(self) -> list[str]:
        if self._my_permissions.get("is_super_admin"):
            return list(_CATEGORY_LABELS)
        allowed_codes = list(self._my_permissions.get("allowed_categories") or [])
        return [label_from_code(CAMPUS_CATEGORY_LABELS, c) for c in allowed_codes] if allowed_codes else list(_CATEGORY_LABELS)

    def _sync_category_widgets_to_permissions(self) -> None:
        allowed_codes = self._my_permissions.get("allowed_categories") or []
        allowed_vi = [label_from_code(CAMPUS_CATEGORY_LABELS, c) for c in allowed_codes]
        filter_opts = ["Tất cả", *allowed_vi] if allowed_vi else ["Tất cả", *_CATEGORY_LABELS]
        self.a_filter_cat_cb["values"] = filter_opts
        if self.a_filter_cat.get() not in filter_opts:
            self.a_filter_cat.set("Tất cả")

        if self.dlg_cat_cb is not None and self.dlg_cat_cb.winfo_exists():
            dialog_opts = self._allowed_category_labels_for_actor()
            self.dlg_cat_cb["values"] = dialog_opts
            if self.dlg_cat_var.get() not in dialog_opts and dialog_opts:
                self.dlg_cat_var.set(dialog_opts[0])

    def _populate_community_combos(self) -> None:
        labels = [format_community_label(c) for c in self._communities]
        self.s_comm_cb["values"] = ["Tất cả", *labels]

        if self.dlg_comm_cb is not None and self.dlg_comm_cb.winfo_exists():
            self.dlg_comm_cb["values"] = labels
            if self._editing_news_id and self._editing_news_id in self._admin_news:
                target_cid = int(self._admin_news[self._editing_news_id]["MaCongDong"])
                for idx, c in enumerate(self._communities):
                    if int(c["MaCongDong"]) == target_cid:
                        self.dlg_comm_cb.current(idx)
                        break
            elif labels and self.dlg_comm_cb.current() < 0:
                self.dlg_comm_cb.current(0)

    def load_my_permissions(self) -> None:
        tok = self._token()
        if not tok:
            self._my_permissions = {
                "is_super_admin": False,
                "allowed_categories": [],
                "can_manage_any": False,
                "can_delegate": False,
            }
            self._admin_news.clear()
            self._selected_admin_id = None
            for iid in self.admin_tree.get_children():
                self.admin_tree.delete(iid)
            self._apply_permission_visibility()
            return

        base = self._server_url()

        def on_done(res):
            status, data = res
            if status == 200 and isinstance(data, dict):
                self._my_permissions = data
                self._sync_category_widgets_to_permissions()
                self._apply_permission_visibility()
                if data.get("can_manage_any") and (self._active_section == "admin" or self._is_embedded_in_admin()):
                    self.load_admin_news()
            else:
                self._my_permissions = {
                    "is_super_admin": False,
                    "allowed_categories": [],
                    "can_manage_any": False,
                    "can_delegate": False,
                }
                self._apply_permission_visibility()
                if self._active_section == "admin":
                    self._set_status(format_tcp_error(status, data, base, "Không kiểm tra được quyền M7"), True)

        run_async_tk(self, lambda: tcp_command(base, "M07", "MY_PERMISSIONS", token=tok, retries=2), on_done)

    def open_create_news_dialog(self) -> tk.Toplevel:
        return self.open_news_dialog(None)

    def open_edit_news_dialog(self) -> tk.Toplevel | None:
        if not self._selected_admin_id or self._selected_admin_id not in self._admin_news:
            self._set_status("Chọn một bản tin trong bảng trước khi sửa.", True)
            return None
        return self.open_news_dialog(self._admin_news[self._selected_admin_id])

    def open_news_dialog(self, edit_row: dict | None = None) -> tk.Toplevel:
        if self._create_dialog is not None and self._create_dialog.winfo_exists():
            self._close_create_dialog()

        is_edit = edit_row is not None
        self._editing_news_id = int(edit_row["MaTinTruong"]) if is_edit else None

        dlg = tk.Toplevel(self)
        self._create_dialog = dlg
        dlg.title("Chỉnh sửa tin Campus" if is_edit else "Đăng tin Campus mới")
        dlg.resizable(False, False)
        try:
            dlg.transient(self.winfo_toplevel())
        except tk.TclError:
            pass

        frame = ttk.Frame(dlg, padding=14)
        frame.pack(fill="both", expand=True)

        header_text = "Chỉnh sửa bản tin Campus" if is_edit else "Đăng tin Campus mới"
        ttk.Label(frame, text=header_text, font=("Segoe UI", 10, "bold")).grid(
            row=0, column=0, columnspan=4, sticky="w", pady=(0, 10)
        )

        ttk.Label(frame, text="Tiêu đề (*):").grid(row=1, column=0, sticky="w", pady=4)
        title_entry = ttk.Entry(frame, textvariable=self.dlg_title_var, width=46)
        title_entry.grid(row=1, column=1, columnspan=3, sticky="ew", padx=(6, 0), pady=4)

        cat_options = self._allowed_category_labels_for_actor()
        ttk.Label(frame, text="Chuyên mục:").grid(row=2, column=0, sticky="w", pady=4)
        self.dlg_cat_cb = ttk.Combobox(
            frame,
            textvariable=self.dlg_cat_var,
            values=cat_options,
            state="readonly",
            width=16,
        )
        self.dlg_cat_cb.grid(row=2, column=1, sticky="w", padx=(6, 12), pady=4)

        ttk.Label(frame, text="Phạm vi (*):").grid(row=2, column=2, sticky="w", pady=4)
        self.dlg_comm_cb = ttk.Combobox(frame, textvariable=self.dlg_comm_var, state="readonly", width=28)
        self.dlg_comm_cb.grid(row=2, column=3, sticky="ew", padx=(6, 0), pady=4)

        ttk.Label(frame, text="Trạng thái:").grid(row=3, column=0, sticky="w", pady=4)
        ttk.Combobox(frame, textvariable=self.dlg_status_var, values=_STATUS_LABELS, state="readonly", width=16).grid(
            row=3, column=1, sticky="w", padx=(6, 12), pady=4
        )

        ttk.Label(frame, text="Ngày hết hạn:").grid(row=3, column=2, sticky="w", pady=4)
        ttk.Entry(frame, textvariable=self.dlg_exp_var, width=18).grid(row=3, column=3, sticky="w", padx=(6, 0), pady=4)

        ttk.Label(frame, text="Nội dung (*):").grid(row=4, column=0, sticky="nw", pady=4)
        self.dlg_body_text = tk.Text(
            frame,
            height=6,
            wrap="word",
            width=52,
            bg="#FFFFFF",
            fg="#0F172A",
            insertbackground="#0F172A",
            relief="flat",
            highlightthickness=1,
            highlightbackground="#CBD5E1",
            padx=8,
            pady=6,
        )
        self.dlg_body_text.grid(row=4, column=1, columnspan=3, sticky="ew", padx=(6, 0), pady=4)

        if is_edit and edit_row is not None:
            self.dlg_title_var.set(edit_row.get("TieuDe") or "")
            self.dlg_cat_var.set(label_from_code(CAMPUS_CATEGORY_LABELS, edit_row.get("DanhMuc"), cat_options[0]))
            self.dlg_status_var.set(label_from_code(CAMPUS_STATUS_LABELS, edit_row.get("TrangThai"), "Công bố"))
            exp = str(edit_row.get("NgayHetHan") or "")[:10]
            self.dlg_exp_var.set(exp if exp else "")
            self.dlg_body_text.insert("1.0", edit_row.get("NoiDung") or "")
        else:
            self.dlg_title_var.set("")
            self.dlg_cat_var.set(cat_options[0] if cat_options else CAMPUS_CATEGORY_LABELS["SuKien"])
            self.dlg_status_var.set(CAMPUS_STATUS_LABELS["CongBo"])
            self.dlg_exp_var.set((datetime.now() + timedelta(days=30)).strftime("%Y-%m-%d"))

        btn_bar = ttk.Frame(frame)
        btn_bar.grid(row=5, column=0, columnspan=4, sticky="e", pady=(12, 0))
        ttk.Button(btn_bar, text="Hủy", command=self._close_create_dialog).pack(side="left", padx=(0, 8))
        ttk.Button(
            btn_bar,
            text="Lưu cập nhật" if is_edit else "Đăng tin",
            command=self._submit_news_dialog,
        ).pack(side="left")

        frame.columnconfigure(3, weight=1)
        self._populate_community_combos()
        if not self._communities:
            self.load_meta()

        dlg.protocol("WM_DELETE_WINDOW", self._close_create_dialog)
        dlg.bind("<Escape>", lambda _e: self._close_create_dialog())
        title_entry.focus_set()
        return dlg

    def _close_create_dialog(self) -> None:
        if self._create_dialog is not None and self._create_dialog.winfo_exists():
            self._create_dialog.destroy()
        self._create_dialog = None
        self._editing_news_id = None
        self.dlg_cat_cb = None
        self.dlg_comm_cb = None
        self.dlg_body_text = None

    def _submit_news_dialog(self) -> None:
        tok = self._token()
        if not tok:
            self._set_status("Cần đăng nhập trước khi đăng/sửa tin Campus.", True)
            messagebox.showwarning("Chưa đăng nhập", "Vui lòng đăng nhập tài khoản trước khi thực hiện.")
            return
        if self.dlg_comm_cb is None or self.dlg_body_text is None:
            return
        title = self.dlg_title_var.get().strip()
        body = self.dlg_body_text.get("1.0", "end").strip()
        comm_id = self._selected_comm_id(self.dlg_comm_cb, has_all=False)
        if not title or not body or comm_id is None:
            messagebox.showwarning("Thiếu thông tin", "Vui lòng nhập đầy đủ Tiêu đề, Nội dung và Phạm vi cộng đồng.")
            return

        ngay_het_han = self._parse_expiry_iso(self.dlg_exp_var.get().strip())
        if ngay_het_han is False:
            messagebox.showwarning("Sai định dạng", "Ngày hết hạn phải theo định dạng YYYY-MM-DD (VD: 2026-12-30).")
            return

        cat_code = code_from_label(CAMPUS_CATEGORY_LABELS, self.dlg_cat_var.get()) or "SuKien"
        status_code = code_from_label(CAMPUS_STATUS_LABELS, self.dlg_status_var.get()) or "CongBo"
        payload = {
            "ma_cong_dong": comm_id,
            "danh_muc": cat_code,
            "tieu_de": title,
            "noi_dung": body,
            "ngay_het_han": ngay_het_han,
            "trang_thai": status_code,
        }
        base = self._server_url()
        is_edit = self._editing_news_id is not None
        action = "ADMIN_CAMPUS_UPDATE" if is_edit else "ADMIN_CAMPUS_CREATE"
        if is_edit:
            payload["news_id"] = int(self._editing_news_id)

        def on_done(res):
            status, data = res
            if status in (200, 201):
                notified = int(data.get("notified_count") or 0)
                msg = data.get("message", "Đã cập nhật bản tin." if is_edit else "Đã đăng tin Campus.")
                if not is_edit and notified:
                    msg = f"{msg} (Đã phát {notified} thông báo tới sinh viên.)"
                self._set_status(msg, False)
                self._close_create_dialog()
                self.load_student_news(reset_page=not is_edit)
                self.load_admin_news()
            else:
                msg = format_tcp_error(status, data, base, "Thao tác tin Campus thất bại")
                self._set_status(msg, True)
                messagebox.showerror("Không thể thực hiện", msg)

        run_async_tk(self, lambda: tcp_command(base, "M07", action, payload, token=tok), on_done)

    def open_delegation_dialog(self) -> tk.Toplevel:
        if self._perm_dialog is not None and self._perm_dialog.winfo_exists():
            self._perm_dialog.lift()
            self._perm_dialog.focus_force()
            return self._perm_dialog

        dlg = tk.Toplevel(self)
        self._perm_dialog = dlg
        dlg.title("Ủy quyền chuyên mục Campus")
        dlg.geometry("760x440")
        try:
            dlg.transient(self.winfo_toplevel())
        except tk.TclError:
            pass

        wrap = ttk.Frame(dlg, padding=12)
        wrap.pack(fill="both", expand=True)

        ttk.Label(
            wrap,
            text="Chọn tài khoản bên dưới rồi đánh dấu các chuyên mục được phép quản lý (Quản trị viên mặc định có toàn quyền):",
            foreground="#334155",
            wraplength=720,
        ).pack(anchor="w", pady=(0, 8))

        tree_wrap = ttk.Frame(wrap)
        tree_wrap.pack(fill="both", expand=True, pady=(0, 8))
        cols = ("HoTen", "Email", "VaiTro", "Quyen")
        self.perm_tree = ttk.Treeview(tree_wrap, columns=cols, show="headings", height=9)
        for col, title, w in (
            ("HoTen", "Họ tên", 165),
            ("Email", "Email", 205),
            ("VaiTro", "Vai trò", 110),
            ("Quyen", "Chuyên mục quản lý", 220),
        ):
            self.perm_tree.heading(col, text=title)
            self.perm_tree.column(col, width=w, anchor="w")
        vsb = ttk.Scrollbar(tree_wrap, orient="vertical", command=self.perm_tree.yview)
        self.perm_tree.configure(yscrollcommand=vsb.set)
        self.perm_tree.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")
        self.perm_tree.bind("<<TreeviewSelect>>", self._on_select_perm_user)

        assign_box = ttk.LabelFrame(wrap, text="Cấp / Thu hồi quyền chuyên mục", padding=8)
        assign_box.pack(fill="x")

        self.perm_selected_lbl = ttk.Label(assign_box, text="Chưa chọn tài khoản nào.", foreground="#475569")
        self.perm_selected_lbl.pack(anchor="w", pady=(0, 6))

        chk_row = ttk.Frame(assign_box)
        chk_row.pack(fill="x", pady=(0, 8))
        for cat in _CATEGORIES:
            ttk.Checkbutton(
                chk_row,
                text=label_from_code(CAMPUS_CATEGORY_LABELS, cat),
                variable=self._perm_cat_vars[cat],
            ).pack(side="left", padx=(0, 14))

        btn_row = ttk.Frame(assign_box)
        btn_row.pack(fill="x")
        ttk.Button(btn_row, text="Tải lại", command=self._load_delegation_users).pack(side="left")
        ttk.Button(btn_row, text="Đóng", command=self._close_delegation_dialog).pack(side="right")
        ttk.Button(btn_row, text="Lưu phân quyền", command=self._save_selected_user_permissions).pack(
            side="right", padx=(0, 8)
        )

        dlg.protocol("WM_DELETE_WINDOW", self._close_delegation_dialog)
        if self._token():
            self._load_delegation_users()
        return dlg

    def _close_delegation_dialog(self) -> None:
        if self._perm_dialog is not None and self._perm_dialog.winfo_exists():
            self._perm_dialog.destroy()
        self._perm_dialog = None
        self.perm_tree = None
        self.perm_selected_lbl = None
        self._selected_perm_uid = None

    def _load_delegation_users(self) -> None:
        tok = self._token()
        if not tok:
            self._set_status("Cần đăng nhập tài khoản Quản trị viên để phân quyền.", True)
            return
        base = self._server_url()

        def on_done(res):
            status, data = res
            if status != 200:
                msg = format_tcp_error(status, data, base, "Không tải được danh sách phân quyền")
                self._set_status(msg, True)
                if self.perm_selected_lbl is not None and self.perm_selected_lbl.winfo_exists():
                    self.perm_selected_lbl.config(text=msg, foreground="#dc2626")
                return
            if self.perm_tree is None or not self.perm_tree.winfo_exists():
                return
            for iid in self.perm_tree.get_children():
                self.perm_tree.delete(iid)
            self._perm_users.clear()
            for u in data.get("users", []):
                uid = int(u["MaNguoiDung"])
                self._perm_users[uid] = u
                eff_list = [label_from_code(CAMPUS_CATEGORY_LABELS, c) for c in (u.get("effective_categories") or [])]
                eff = ", ".join(eff_list) or "Không có"
                self.perm_tree.insert(
                    "",
                    "end",
                    iid=str(uid),
                    values=(
                        u.get("HoTen") or "",
                        u.get("Email") or "",
                        label_from_code(ROLE_LABELS, u.get("VaiTro")),
                        eff,
                    ),
                )

        run_async_tk(self, lambda: tcp_command(base, "M07", "ADMIN_PERMISSIONS_LIST", token=tok, retries=2), on_done)

    def _on_select_perm_user(self, _event=None) -> None:
        if self.perm_tree is None:
            return
        sel = self.perm_tree.selection()
        if not sel:
            return
        uid = int(sel[0])
        u = self._perm_users.get(uid)
        if not u:
            return
        self._selected_perm_uid = uid
        assigned = set(u.get("assigned_categories") or [])
        for cat, var in self._perm_cat_vars.items():
            var.set(cat in assigned)
        if self.perm_selected_lbl is not None:
            role_vi = label_from_code(ROLE_LABELS, u.get("VaiTro"))
            note = (
                f"Đang chọn: {u['HoTen']} ({role_vi}) — mặc định có toàn quyền cả 5 chuyên mục."
                if u.get("VaiTro") == "QuanTriVien"
                else f"Đang chọn: {u['HoTen']} ({u['Email']}) — chọn các chuyên mục muốn ủy quyền."
            )
            self.perm_selected_lbl.config(text=note, foreground="#0f172a")

    def _save_selected_user_permissions(self) -> None:
        if not self._selected_perm_uid:
            messagebox.showwarning("Chưa chọn tài khoản", "Vui lòng chọn một tài khoản trong bảng trước.")
            return
        tok = self._token()
        if not tok:
            return
        uid = self._selected_perm_uid
        selected_cats = [cat for cat in _CATEGORIES if self._perm_cat_vars[cat].get()]
        base = self._server_url()

        def on_done(res):
            status, data = res
            if status == 200:
                self._set_status(data.get("message", "Đã lưu phân quyền."), False)
                self._load_delegation_users()
                self.load_my_permissions()
            else:
                msg = format_tcp_error(status, data, base, "Không lưu được phân quyền")
                self._set_status(msg, True)
                messagebox.showerror("Không thể lưu phân quyền", msg)

        run_async_tk(
            self,
            lambda: tcp_command(
                base,
                "M07",
                "ADMIN_PERMISSIONS_ASSIGN",
                {"user_id": uid, "categories": selected_cats},
                token=tok,
            ),
            on_done,
        )

    def load_meta(self) -> None:
        base = self._server_url()

        def on_done(res):
            status, data = res
            if status != 200:
                self._set_status(format_tcp_error(status, data, base, "Không tải được danh mục Campus"), True)
                return
            self._communities = data.get("communities", [])
            self._populate_community_combos()

        run_async_tk(self, lambda: tcp_command(base, "M07", "META", retries=2), on_done)

    def _selected_comm_id(self, combo: ttk.Combobox, has_all: bool) -> int | None:
        idx = combo.current()
        if has_all:
            idx -= 1
        if 0 <= idx < len(self._communities):
            return int(self._communities[idx]["MaCongDong"])
        return None

    def load_student_news(self, reset_page: bool = False) -> None:
        if reset_page:
            self._page_offset = 0
        params: dict[str, object] = {"limit": self._page_limit, "offset": self._page_offset}
        cat_code = code_from_label(CAMPUS_CATEGORY_LABELS, self.s_cat_var.get())
        if cat_code:
            params["danh_muc"] = cat_code
        comm_id = self._selected_comm_id(self.s_comm_cb, has_all=True)
        if comm_id is not None:
            params["ma_cong_dong"] = comm_id
        if self.s_search_var.get().strip():
            params["search"] = self.s_search_var.get().strip()

        base = self._server_url()

        def on_done(res):
            status, data = res
            if status != 200:
                self._set_status(format_tcp_error(status, data, base, "Không tải được tin Campus"), True)
                return
            for iid in self.student_tree.get_children():
                self.student_tree.delete(iid)
            self._student_news.clear()
            for row in data.get("items", []):
                nid = int(row["MaTinTruong"])
                self._student_news[nid] = row
                self.student_tree.insert(
                    "",
                    "end",
                    iid=str(nid),
                    values=(
                        label_from_code(CAMPUS_CATEGORY_LABELS, row.get("DanhMuc")),
                        row.get("TieuDe") or "",
                        row.get("TenCongDong") or "",
                        format_short_dt(row.get("NgayDang")),
                        format_short_dt(row.get("NgayHetHan")),
                    ),
                )
            self._total_student_news = int(data.get("total", 0))
            page_no = (self._page_offset // self._page_limit) + 1
            total_pages = max(1, (self._total_student_news + self._page_limit - 1) // self._page_limit)
            self.page_lbl.config(text=f"Trang {page_no}/{total_pages} (Tổng {self._total_student_news} tin)")
            self.prev_page_btn.configure(state="normal" if self._page_offset >= self._page_limit else "disabled")
            self.next_page_btn.configure(
                state="normal" if (self._page_offset + self._page_limit < self._total_student_news) else "disabled"
            )
            self._set_readonly_text(self.student_detail_text, "Chọn một bản tin phía trên để đọc đầy đủ nội dung.")
            self.report_news_btn.configure(state="disabled")
            self._set_status(f"Đã tải {len(data.get('items', []))} tin Campus.", False)

        run_async_tk(self, lambda: tcp_command(base, "M07", "CAMPUS_LIST", params, retries=2), on_done)

    def report_selected_news(self) -> None:
        sel = self.student_tree.selection()
        if not sel:
            self._set_status("Vui lòng chọn một bản tin trước khi báo cáo.", True)
            return
        nid = int(sel[0])
        row = self._student_news.get(nid) or {}
        ReportViolationDialog(
            self,
            get_server_url=self._server_url,
            get_token=self._token,
            loai_noi_dung="TinTruong",
            id_noi_dung=nid,
            target_label=f"Tin Campus #{nid}: {row.get('TieuDe', '')}",
            on_submitted=lambda msg: self._set_status(msg, False),
        )

    def _prev_page(self) -> None:
        if self._page_offset >= self._page_limit:
            self._page_offset -= self._page_limit
            self.load_student_news(reset_page=False)

    def _next_page(self) -> None:
        if self._page_offset + self._page_limit < self._total_student_news:
            self._page_offset += self._page_limit
            self.load_student_news(reset_page=False)

    def _format_news_preview(self, row: dict) -> str:
        cat_vi = label_from_code(CAMPUS_CATEGORY_LABELS, row.get("DanhMuc"))
        status_vi = label_from_code(CAMPUS_STATUS_LABELS, row.get("TrangThai"), "Công bố")
        return (
            f"[{cat_vi}] {row.get('TieuDe')}\n"
            f"Phạm vi: {row.get('TenCongDong')} | Đăng bởi: {row.get('TenQuanTriVien')} | "
            f"Trạng thái: {status_vi} | Hạn: {format_short_dt(row.get('NgayHetHan'))}\n"
            f"{'-' * 60}\n"
            f"{row.get('NoiDung', '')}"
        )

    def _set_readonly_text(self, widget: tk.Text, content: str) -> None:
        widget.config(state="normal")
        widget.delete("1.0", "end")
        widget.insert("1.0", content)
        widget.config(state="disabled")

    def _on_select_student_news(self, _event=None) -> None:
        sel = self.student_tree.selection()
        if not sel:
            self.report_news_btn.configure(state="disabled")
            return
        row = self._student_news.get(int(sel[0]))
        if row:
            self._set_readonly_text(self.student_detail_text, self._format_news_preview(row))
            self.report_news_btn.configure(state="normal")
        else:
            self.report_news_btn.configure(state="disabled")

    def load_admin_news(self) -> None:
        tok = self._token()
        if not tok:
            self._set_status("Cần đăng nhập (Quản trị viên hoặc tài khoản được ủy quyền).", True)
            return

        params: dict[str, object] = {"limit": 50, "offset": 0}
        status_code = code_from_label(CAMPUS_STATUS_LABELS, self.a_filter_status.get())
        if status_code:
            params["trang_thai"] = status_code
        cat_code = code_from_label(CAMPUS_CATEGORY_LABELS, self.a_filter_cat.get())
        if cat_code:
            params["danh_muc"] = cat_code
        base = self._server_url()

        def on_done(res):
            status, data = res
            if status != 200:
                msg = format_tcp_error(status, data, base, "Không tải được danh sách quản trị Campus")
                if status == 403:
                    for iid in self.admin_tree.get_children():
                        self.admin_tree.delete(iid)
                    self._admin_news.clear()
                self._set_status(msg, True)
                return
            for iid in self.admin_tree.get_children():
                self.admin_tree.delete(iid)
            self._admin_news.clear()
            for row in data.get("items", []):
                nid = int(row["MaTinTruong"])
                self._admin_news[nid] = row
                self.admin_tree.insert(
                    "",
                    "end",
                    iid=str(nid),
                    values=(
                        label_from_code(CAMPUS_CATEGORY_LABELS, row.get("DanhMuc")),
                        row.get("TieuDe") or "",
                        row.get("TenCongDong") or "",
                        label_from_code(CAMPUS_STATUS_LABELS, row.get("TrangThai")),
                        format_short_dt(row.get("NgayHetHan")),
                        row.get("TenQuanTriVien") or "",
                    ),
                )
            self._set_status(f"Đã tải {len(data.get('items', []))} tin trong mục Quản trị chuyên mục.", False)

        run_async_tk(self, lambda: tcp_command(base, "M07", "ADMIN_CAMPUS_LIST", params, token=tok, retries=2), on_done)

    def _on_select_admin_news(self, _event=None) -> None:
        sel = self.admin_tree.selection()
        if not sel:
            return
        nid = int(sel[0])
        row = self._admin_news.get(nid)
        if not row:
            return
        self._selected_admin_id = nid
        self._set_readonly_text(self.admin_preview_text, self._format_news_preview(row))

    def _parse_expiry_iso(self, exp_raw: str) -> str | None | bool:
        if not exp_raw:
            return None
        try:
            parsed = datetime.strptime(exp_raw, "%Y-%m-%d")
            return parsed.strftime("%Y-%m-%dT23:59:59+07:00")
        except ValueError:
            return False

    def delete_campus_news(self) -> None:
        if not self._selected_admin_id:
            self._set_status("Chọn một bản tin trong bảng để ẩn.", True)
            return
        tok = self._token()
        if not tok:
            self._set_status("Cần đăng nhập trước khi ẩn tin.", True)
            return
        nid = self._selected_admin_id
        if not messagebox.askyesno("Xác nhận ẩn tin", "Ẩn bản tin Campus này khỏi bảng tin sinh viên?"):
            return
        base = self._server_url()

        def on_done(res):
            status, data = res
            if status == 200:
                self._set_status(data.get("message", "Đã ẩn bản tin."), False)
                self._selected_admin_id = None
                self._set_readonly_text(self.admin_preview_text, "")
                self.load_admin_news()
                self.load_student_news(reset_page=False)
            else:
                msg = format_tcp_error(status, data, base, "Ẩn tin thất bại")
                self._set_status(msg, True)
                messagebox.showerror("Không thể ẩn tin", msg)

        run_async_tk(self, lambda: tcp_command(base, "M07", "ADMIN_CAMPUS_DELETE", {"news_id": nid}, token=tok), on_done)


if __name__ == "__main__":
    run_standalone_view(Module07View, "Bảng tin Campus", "1080x690")
