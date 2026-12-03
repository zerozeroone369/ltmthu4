"""Tkinter + CustomTkinter Desktop View cho M2: Cây Cộng đồng 5 Cấp trực quan (Trường → Lớp) (Duy)."""
from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk

import customtkinter as ctk

from client_ui import PALETTE, UI_FONT, release_tk_variables, ui_font
from src.Shared.tcp_view_client import tcp_command

from .view_helpers import SessionAwareViewMixin

_LEVELS = [
    ("Truong", "Trường"),
    ("Khoa", "Khoa"),
    ("Nganh", "Ngành"),
    ("KhoaHoc", "Khóa học"),
    ("Lop", "Lớp"),
]
_EXPECTED_PARENT: dict[str, str | None] = {
    "Truong": None,
    "Khoa": "Truong",
    "Nganh": "Khoa",
    "KhoaHoc": "Nganh",
    "Lop": "KhoaHoc",
}
_NEXT_CHILD_LEVEL: dict[str, str | None] = {
    "Truong": "Khoa",
    "Khoa": "Nganh",
    "Nganh": "KhoaHoc",
    "KhoaHoc": "Lop",
    "Lop": None,
}
_LEVEL_LABEL = dict(_LEVELS)
_LABEL_TO_LEVEL = {lbl: code for code, lbl in _LEVELS}
_STATUS_LABELS = {
    "DangHoatDong": "Đang hoạt động",
    "NgungHoatDong": "Tạm ngưng",
}
_LABEL_TO_STATUS = {lbl: code for code, lbl in _STATUS_LABELS.items()}


class _NotebookProxy:
    """Compatibility wrapper exposing ttk.Notebook-like tabs()/select()/tab() for shell & tests."""

    def __init__(self, view: "Module02View"):
        self._view = view

    def tabs(self) -> tuple[str, ...]:
        return (str(self._view.browse_tab), str(self._view.admin_tab))

    def select(self, tab_id=None):
        if tab_id is None:
            return self._view._active_tab
        if tab_id in (self._view.admin_tab, str(self._view.admin_tab), "admin"):
            self._view._switch_tab("admin")
        elif tab_id in (self._view.browse_tab, str(self._view.browse_tab), "browse"):
            self._view._switch_tab("browse")
        return self._view._active_tab

    def tab(self, tab_id, **kwargs):
        if tab_id in (self._view.admin_tab, str(self._view.admin_tab)) and "state" in kwargs:
            self._view._set_admin_tab_visible(kwargs["state"] != "hidden")


class Module02View(SessionAwareViewMixin, ttk.Frame):
    """Màn hình Desktop cho M2 — Cây Cộng đồng 5 cấp trực quan & Quản trị Thêm/Sửa/Tạm ngưng/Xóa."""

    def __init__(
        self,
        parent,
        server_url: str = "127.0.0.1:9000",
        auth_token: str = "",
        get_token=None,
        get_server_url=None,
        embedded_shell: bool = False,
        get_current_user=None,
    ):
        super().__init__(parent)
        self._embedded_shell = embedded_shell
        self._get_current_user = get_current_user
        self._init_session_binding(
            server_url=server_url,
            auth_token=auth_token,
            get_token=get_token,
            get_server_url=get_server_url,
        )

        self._level_items: list[list[dict]] = [[] for _ in _LEVELS]
        self._browse_by_id: dict[int, dict] = {}
        self._all_items_by_id: dict[int, dict] = {}
        self._admin_all_cache: list[dict] = []
        self._parent_choices: list[dict] = []
        self._selected_admin_id: int | None = None
        self._form_mode: str = "create"  # "create" | "edit"
        self._editing_parent_id: int | None = None
        self._active_tab: str = "browse"
        self._admin_tab_visible: bool = True

        self._build_layout()
        if not self._embedded_shell:
            self.after(200, self.refresh_browser)

    def destroy(self) -> None:
        release_tk_variables(self)
        super().destroy()

    def _set_status(self, message: str, is_error: bool = False) -> None:
        try:
            if not self.winfo_exists():
                return
            self.status_lbl.configure(
                text=message,
                text_color=PALETTE["danger"] if is_error else PALETTE["success"],
            )
        except tk.TclError:
            pass

    def _set_admin_tab_visible(self, visible: bool) -> None:
        self._admin_tab_visible = bool(visible)
        try:
            if not self.winfo_exists():
                return
            if visible:
                self.tab_segment.configure(values=["Tra cứu Cây 5 Cấp", "Quản trị Đơn vị (Admin)"])
                self.tab_segment.set("Quản trị Đơn vị (Admin)" if self._active_tab == "admin" else "Tra cứu Cây 5 Cấp")
            else:
                self.tab_segment.configure(values=["Tra cứu Cây 5 Cấp"])
                self._switch_tab("browse")
        except tk.TclError:
            pass

    def _on_segment_change(self, label: str) -> None:
        if label == "Quản trị Đơn vị (Admin)" and self._admin_tab_visible:
            self._switch_tab("admin")
            if self._token() and not self._admin_all_cache:
                self.load_admin_list()
        else:
            self._switch_tab("browse")

    def _switch_tab(self, tab_key: str) -> None:
        if tab_key == "admin" and not self._admin_tab_visible:
            tab_key = "browse"
        self._active_tab = tab_key
        if tab_key == "admin":
            self.browse_tab.pack_forget()
            self.admin_tab.pack(fill="both", expand=True)
            try:
                self.tab_segment.set("Quản trị Đơn vị (Admin)")
            except Exception:
                pass
        else:
            self.admin_tab.pack_forget()
            self.browse_tab.pack(fill="both", expand=True)
            try:
                self.tab_segment.set("Tra cứu Cây 5 Cấp")
            except Exception:
                pass

    def on_session_changed(self) -> None:
        """Sync admin tab visibility and refresh/clear data cleanly on login/logout."""
        tok = self._token()
        user = self._get_current_user() if callable(self._get_current_user) else None
        is_admin = isinstance(user, dict) and user.get("VaiTro") == "QuanTriVien"
        if self._embedded_shell:
            self._set_admin_tab_visible(bool(tok and is_admin))
        if not tok:
            for iid in self.admin_tree.get_children():
                self.admin_tree.delete(iid)
            self._all_items_by_id.clear()
            self._admin_all_cache.clear()
            self._start_create_mode("Truong", None)
            self._set_status("Đã đăng xuất.", False)
            return
        self.refresh_browser()
        if is_admin:
            self.load_admin_list()

    def _build_layout(self) -> None:
        root_bg = ctk.CTkFrame(self, fg_color=PALETTE["bg_canvas"], corner_radius=0)
        root_bg.pack(fill="both", expand=True)

        # Sub-navigation Header Bar
        bar = ctk.CTkFrame(root_bg, fg_color="#FFFFFF", corner_radius=0)
        bar.pack(fill="x")
        bar_in = ctk.CTkFrame(bar, fg_color="transparent")
        bar_in.pack(fill="x", padx=20, pady=10)

        self.tab_segment = ctk.CTkSegmentedButton(
            bar_in,
            values=["Tra cứu Cây 5 Cấp", "Quản trị Đơn vị (Admin)"],
            command=self._on_segment_change,
            fg_color=PALETTE["bg_subtle"],
            selected_color="#FFFFFF",
            selected_hover_color="#FFFFFF",
            unselected_color=PALETTE["bg_subtle"],
            unselected_hover_color=PALETTE["bg_hover"],
            text_color=PALETTE["text_main"],
            corner_radius=9,
            height=34,
            font=ui_font(12, "bold"),
        )
        self.tab_segment.set("Tra cứu Cây 5 Cấp")
        self.tab_segment.pack(side="left")

        ctk.CTkButton(
            bar_in,
            text="Làm mới",
            command=self._refresh_current_tab,
            fg_color=PALETTE["bg_subtle"],
            hover_color=PALETTE["bg_hover"],
            text_color=PALETTE["text_main"],
            border_width=1,
            border_color=PALETTE["border"],
            font=ui_font(12, "bold"),
            corner_radius=8,
            height=32,
            width=84,
        ).pack(side="right")

        self.status_lbl = ctk.CTkLabel(
            bar_in,
            text="Cây phân cấp Trường → Khoa → Ngành → Khóa học → Lớp",
            font=ui_font(11),
            text_color=PALETTE["text_muted"],
            anchor="e",
        )
        self.status_lbl.pack(side="right", padx=(12, 12))
        ctk.CTkFrame(bar, fg_color=PALETTE["border"], height=1, corner_radius=0).pack(fill="x")

        # Main Stage
        self.stage = ctk.CTkFrame(root_bg, fg_color=PALETTE["bg_canvas"], corner_radius=0)
        self.stage.pack(fill="both", expand=True)

        self.browse_tab = ctk.CTkFrame(self.stage, fg_color=PALETTE["bg_canvas"], corner_radius=0)
        self.admin_tab = ctk.CTkFrame(self.stage, fg_color=PALETTE["bg_canvas"], corner_radius=0)
        self.notebook = _NotebookProxy(self)

        self._build_browse_tab()
        self._build_admin_tab()
        self._switch_tab("browse")

    def _refresh_current_tab(self) -> None:
        self.refresh_browser()
        if self._active_tab == "admin" and self._token():
            self.load_admin_list()

    # =========================================================================
    # TAB 1: TRA CỨU CÂY 5 CẤP (SINH VIÊN & ADMIN)
    # =========================================================================
    def _build_browse_tab(self) -> None:
        wrap = ctk.CTkFrame(self.browse_tab, fg_color="transparent")
        wrap.pack(fill="both", expand=True, padx=20, pady=14)

        # Breadcrumb Strip
        crumb_card = ctk.CTkFrame(
            wrap,
            fg_color="#FFFFFF",
            corner_radius=12,
            border_width=1,
            border_color=PALETTE["border"],
        )
        crumb_card.pack(fill="x", pady=(0, 12))
        cb_in = ctk.CTkFrame(crumb_card, fg_color="transparent")
        cb_in.pack(fill="x", padx=16, pady=10)
        ctk.CTkLabel(
            cb_in,
            text="ĐƯỜNG DẪN 5 CẤP",
            font=ui_font(10, "bold"),
            text_color=PALETTE["student_accent"],
        ).pack(side="left", padx=(0, 12))
        self.chain_lbl = ctk.CTkLabel(
            cb_in,
            text="Chọn một đơn vị trên cây bên dưới để xem lộ trình Trường › Khoa › Ngành › Khóa › Lớp.",
            font=ui_font(12, "bold"),
            text_color=PALETTE["text_main"],
            anchor="w",
        )
        self.chain_lbl.pack(side="left", fill="x", expand=True)

        # 2-Column Split: Interactive Tree (Left) + Quick 5-Level Cascade (Right)
        split = ctk.CTkFrame(wrap, fg_color="transparent")
        split.pack(fill="both", expand=True)

        left_card = ctk.CTkFrame(
            split,
            fg_color="#FFFFFF",
            corner_radius=12,
            border_width=1,
            border_color=PALETTE["border"],
        )
        left_card.pack(side="left", fill="both", expand=True, padx=(0, 12))

        l_hdr = ctk.CTkFrame(left_card, fg_color="transparent")
        l_hdr.pack(fill="x", padx=14, pady=(12, 8))
        ctk.CTkLabel(
            l_hdr,
            text="Cây cơ cấu đào tạo",
            font=ui_font(13, "bold"),
            text_color=PALETTE["text_main"],
        ).pack(side="left")

        ctk.CTkButton(
            l_hdr,
            text="Thu gọn",
            command=lambda: self._set_tree_expanded(self.tree_view, False),
            fg_color=PALETTE["bg_subtle"],
            hover_color=PALETTE["bg_hover"],
            text_color=PALETTE["text_muted"],
            font=ui_font(11),
            corner_radius=7,
            height=26,
            width=66,
        ).pack(side="right")
        ctk.CTkButton(
            l_hdr,
            text="Mở tất cả",
            command=lambda: self._set_tree_expanded(self.tree_view, True),
            fg_color=PALETTE["bg_subtle"],
            hover_color=PALETTE["bg_hover"],
            text_color=PALETTE["text_muted"],
            font=ui_font(11),
            corner_radius=7,
            height=26,
            width=74,
        ).pack(side="right", padx=(0, 6))

        tree_holder = ttk.Frame(left_card, padding=(10, 0, 10, 10))
        tree_holder.pack(fill="both", expand=True)
        self.tree_view = ttk.Treeview(tree_holder, columns=("CapDo", "KyHieu", "NamBatDau"), show="tree headings", height=14)
        self.tree_view.heading("#0", text="Tên đơn vị (nhấn ▸ để mở rộng)")
        self.tree_view.heading("CapDo", text="Cấp độ")
        self.tree_view.heading("KyHieu", text="Ký hiệu")
        self.tree_view.heading("NamBatDau", text="Năm")
        self.tree_view.column("#0", width=310, anchor="w")
        self.tree_view.column("CapDo", width=95, anchor="w")
        self.tree_view.column("KyHieu", width=105, anchor="w")
        self.tree_view.column("NamBatDau", width=65, anchor="center")

        vsb = ttk.Scrollbar(tree_holder, orient="vertical", command=self.tree_view.yview)
        self.tree_view.configure(yscrollcommand=vsb.set)
        self.tree_view.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")
        self.tree_view.bind("<<TreeviewSelect>>", self._on_browse_tree_select)

        # Right Column: 5-Level Cascading Selector Card
        right_card = ctk.CTkFrame(
            split,
            fg_color="#FFFFFF",
            corner_radius=12,
            border_width=1,
            border_color=PALETTE["border"],
            width=330,
        )
        right_card.pack(side="right", fill="y")
        right_card.pack_propagate(False)

        r_in = ctk.CTkFrame(right_card, fg_color="transparent")
        r_in.pack(fill="both", expand=True, padx=16, pady=14)
        ctk.CTkLabel(
            r_in,
            text="Chọn nhanh theo 5 cấp",
            font=ui_font(13, "bold"),
            text_color=PALETTE["text_main"],
        ).pack(anchor="w", pady=(0, 4))
        ctk.CTkLabel(
            r_in,
            text="Chọn lần lượt từ Trường xuống Lớp để tra cứu nhanh lộ trình.",
            font=ui_font(11),
            text_color=PALETTE["text_light"],
            wraplength=290,
            justify="left",
        ).pack(anchor="w", pady=(0, 12))

        self.cascade_vars: list[tk.StringVar] = []
        self.cascade_combos: list[ttk.Combobox] = []
        for idx, (_code, label) in enumerate(_LEVELS):
            ctk.CTkLabel(r_in, text=f"{idx + 1}. {label}", font=ui_font(11, "bold"), text_color=PALETTE["text_muted"]).pack(
                anchor="w", pady=(4, 2)
            )
            var = tk.StringVar()
            cb = ttk.Combobox(r_in, textvariable=var, state="readonly")
            cb.pack(fill="x", pady=(0, 6))
            cb.bind("<<ComboboxSelected>>", lambda _e, level_idx=idx: self._on_cascade_select(level_idx))
            self.cascade_vars.append(var)
            self.cascade_combos.append(cb)

        self.browse_detail_lbl = ctk.CTkLabel(
            r_in,
            text="",
            font=ui_font(11),
            text_color=PALETTE["text_muted"],
            fg_color=PALETTE["bg_subtle"],
            corner_radius=9,
            wraplength=274,
            justify="left",
            padx=12,
            pady=10,
        )
        self.browse_detail_lbl.pack(fill="x", pady=(12, 0))

    # =========================================================================
    # TAB 2: QUẢN TRỊ ĐƠN VỊ (ADMIN) — CÂY PHÂN CẤP + INSPECTOR + XÓA VĨNH VIỄN
    # =========================================================================
    def _build_admin_tab(self) -> None:
        wrap = ctk.CTkFrame(self.admin_tab, fg_color="transparent")
        wrap.pack(fill="both", expand=True, padx=20, pady=14)

        # Top Toolbar Card: Search/Filter + 1-click "+ Thêm Trường" & "+ Thêm cấp con"
        tb_card = ctk.CTkFrame(
            wrap,
            fg_color="#FFFFFF",
            corner_radius=12,
            border_width=1,
            border_color=PALETTE["border"],
        )
        tb_card.pack(fill="x", pady=(0, 12))
        tb = ctk.CTkFrame(tb_card, fg_color="transparent")
        tb.pack(fill="x", padx=14, pady=10)

        self.f_search = tk.StringVar()
        self.f_cap = tk.StringVar(value="Tất cả")
        self.f_status = tk.StringVar(value="Tất cả")

        ent = ctk.CTkEntry(
            tb,
            textvariable=self.f_search,
            placeholder_text="Tìm tên hoặc ký hiệu...",
            width=195,
            height=32,
            corner_radius=8,
            fg_color=PALETTE["bg_subtle"],
            border_color=PALETTE["border"],
            text_color=PALETTE["text_main"],
            font=ui_font(12),
        )
        ent.pack(side="left", padx=(0, 8))
        ent.bind("<Return>", lambda _e: self._apply_admin_filter_render())

        cb_cap = ttk.Combobox(
            tb,
            textvariable=self.f_cap,
            values=["Tất cả", "Trường", "Khoa", "Ngành", "Khóa học", "Lớp"],
            state="readonly",
            width=11,
        )
        cb_cap.pack(side="left", padx=(0, 8))
        cb_cap.bind("<<ComboboxSelected>>", lambda _e: self._apply_admin_filter_render())

        cb_st = ttk.Combobox(
            tb,
            textvariable=self.f_status,
            values=["Tất cả", "Đang hoạt động", "Tạm ngưng"],
            state="readonly",
            width=14,
        )
        cb_st.pack(side="left", padx=(0, 8))
        cb_st.bind("<<ComboboxSelected>>", lambda _e: self._apply_admin_filter_render())

        ctk.CTkButton(
            tb,
            text="Tải lại",
            command=self.load_admin_list,
            fg_color=PALETTE["bg_subtle"],
            hover_color=PALETTE["bg_hover"],
            text_color=PALETTE["text_main"],
            border_width=1,
            border_color=PALETTE["border"],
            font=ui_font(12),
            corner_radius=8,
            height=32,
            width=70,
        ).pack(side="left")

        # Right Primary Quick-Create Buttons
        self.btn_add_child_top = ctk.CTkButton(
            tb,
            text="+ Thêm cấp con",
            command=self._start_add_child_from_selected,
            fg_color=PALETTE["admin_accent"],
            hover_color=PALETTE["admin_accent_hover"],
            text_color="#FFFFFF",
            font=ui_font(12, "bold"),
            corner_radius=8,
            height=32,
            width=132,
            state="disabled",
        )
        self.btn_add_child_top.pack(side="right")

        ctk.CTkButton(
            tb,
            text="+ Thêm Trường mới",
            command=lambda: self._start_create_mode("Truong", None),
            fg_color=PALETTE["admin"],
            hover_color=PALETTE["admin_hover"],
            text_color="#FFFFFF",
            font=ui_font(12, "bold"),
            corner_radius=8,
            height=32,
            width=146,
        ).pack(side="right", padx=(0, 8))

        # Split Master-Detail Body
        body = ctk.CTkFrame(wrap, fg_color="transparent")
        body.pack(fill="both", expand=True)

        # LEFT (Master): Interactive 5-Level Hierarchy Tree
        left_card = ctk.CTkFrame(
            body,
            fg_color="#FFFFFF",
            corner_radius=12,
            border_width=1,
            border_color=PALETTE["border"],
        )
        left_card.pack(side="left", fill="both", expand=True, padx=(0, 12))

        lh = ctk.CTkFrame(left_card, fg_color="transparent")
        lh.pack(fill="x", padx=14, pady=(11, 8))
        self.admin_count_lbl = ctk.CTkLabel(
            lh,
            text="Cây quản trị 5 cấp (0 đơn vị)",
            font=ui_font(13, "bold"),
            text_color=PALETTE["text_main"],
        )
        self.admin_count_lbl.pack(side="left")

        ctk.CTkButton(
            lh,
            text="Thu gọn",
            command=lambda: self._set_tree_expanded(self.admin_tree, False),
            fg_color=PALETTE["bg_subtle"],
            hover_color=PALETTE["bg_hover"],
            text_color=PALETTE["text_muted"],
            font=ui_font(11),
            corner_radius=7,
            height=26,
            width=66,
        ).pack(side="right")
        ctk.CTkButton(
            lh,
            text="Mở tất cả",
            command=lambda: self._set_tree_expanded(self.admin_tree, True),
            fg_color=PALETTE["bg_subtle"],
            hover_color=PALETTE["bg_hover"],
            text_color=PALETTE["text_muted"],
            font=ui_font(11),
            corner_radius=7,
            height=26,
            width=74,
        ).pack(side="right", padx=(0, 6))

        t_wrap = ttk.Frame(left_card, padding=(10, 0, 10, 10))
        t_wrap.pack(fill="both", expand=True)

        cols = ("CapDo", "KyHieu", "TrangThai")
        self.admin_tree = ttk.Treeview(t_wrap, columns=cols, show="tree headings", height=14)
        self.admin_tree.heading("#0", text="Cây đơn vị (Trường → Khoa → Ngành → Khóa → Lớp)")
        self.admin_tree.heading("CapDo", text="Cấp độ")
        self.admin_tree.heading("KyHieu", text="Ký hiệu")
        self.admin_tree.heading("TrangThai", text="Trạng thái")
        self.admin_tree.column("#0", width=290, anchor="w")
        self.admin_tree.column("CapDo", width=85, anchor="w")
        self.admin_tree.column("KyHieu", width=95, anchor="w")
        self.admin_tree.column("TrangThai", width=105, anchor="w")
        self.admin_tree.tag_configure("inactive", foreground="#94A3B8")

        vsb = ttk.Scrollbar(t_wrap, orient="vertical", command=self.admin_tree.yview)
        self.admin_tree.configure(yscrollcommand=vsb.set)
        self.admin_tree.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")
        self.admin_tree.bind("<<TreeviewSelect>>", self._on_admin_select)

        # RIGHT (Detail): Clean Inspector / Form Card
        right_card = ctk.CTkFrame(
            body,
            fg_color="#FFFFFF",
            corner_radius=12,
            border_width=1,
            border_color=PALETTE["border"],
            width=390,
        )
        right_card.pack(side="right", fill="y")
        right_card.pack_propagate(False)

        form_scroll = ctk.CTkScrollableFrame(
            right_card,
            fg_color="transparent",
            scrollbar_button_color=PALETTE["border_strong"],
        )
        form_scroll.pack(fill="both", expand=True, padx=14, pady=12)

        # Mode Badge + Context Path
        mode_row = ctk.CTkFrame(form_scroll, fg_color="transparent")
        mode_row.pack(fill="x", pady=(0, 6))
        self.form_mode_badge = ctk.CTkLabel(
            mode_row,
            text="TẠO MỚI ĐƠN VỊ",
            font=ui_font(10, "bold"),
            fg_color=PALETTE["admin_soft"],
            text_color=PALETTE["admin_accent"],
            corner_radius=999,
            padx=10,
            pady=3,
        )
        self.form_mode_badge.pack(side="left")

        self.e_id = tk.StringVar(value="(Mới)")
        self.form_id_lbl = ctk.CTkLabel(
            mode_row,
            textvariable=self.e_id,
            font=ui_font(11, "bold"),
            text_color=PALETTE["text_light"],
        )
        self.form_id_lbl.pack(side="right")

        self.form_path_lbl = ctk.CTkLabel(
            form_scroll,
            text="Cấp gốc (Trường) — không thuộc đơn vị cha.",
            font=ui_font(11),
            text_color=PALETTE["text_muted"],
            fg_color=PALETTE["bg_subtle"],
            corner_radius=8,
            wraplength=330,
            justify="left",
            anchor="w",
            padx=10,
            pady=7,
        )
        self.form_path_lbl.pack(fill="x", pady=(0, 12))

        self.e_cap = tk.StringVar(value="Trường")
        self.e_parent = tk.StringVar(value="(Không có — cấp Trường)")
        self.e_code = tk.StringVar()
        self.e_name = tk.StringVar()
        self.e_year = tk.StringVar()
        self.e_status = tk.StringVar(value="Đang hoạt động")
        self.cascade_delete_var = tk.BooleanVar(value=True)

        # Level
        ctk.CTkLabel(form_scroll, text="Cấp độ", font=ui_font(11, "bold"), text_color=PALETTE["text_main"]).pack(
            anchor="w", pady=(0, 4)
        )
        self.e_cap_cb = ttk.Combobox(
            form_scroll,
            textvariable=self.e_cap,
            values=[lbl for _, lbl in _LEVELS],
            state="readonly",
        )
        self.e_cap_cb.pack(fill="x", pady=(0, 10))
        self.e_cap_cb.bind("<<ComboboxSelected>>", lambda _e: self._on_form_level_changed())

        # Parent
        ctk.CTkLabel(form_scroll, text="Trực thuộc đơn vị cha", font=ui_font(11, "bold"), text_color=PALETTE["text_main"]).pack(
            anchor="w", pady=(0, 4)
        )
        self.e_parent_cb = ttk.Combobox(form_scroll, textvariable=self.e_parent, state="readonly")
        self.e_parent_cb.pack(fill="x", pady=(0, 10))

        # Name
        ctk.CTkLabel(form_scroll, text="Tên đơn vị (*)", font=ui_font(11, "bold"), text_color=PALETTE["text_main"]).pack(
            anchor="w", pady=(0, 4)
        )
        self.e_name_entry = ctk.CTkEntry(
            form_scroll,
            textvariable=self.e_name,
            placeholder_text="Ví dụ: Khoa Công nghệ Thông tin",
            height=36,
            corner_radius=8,
            fg_color=PALETTE["bg_subtle"],
            border_color=PALETTE["border"],
            text_color=PALETTE["text_main"],
            font=ui_font(12),
        )
        self.e_name_entry.pack(fill="x", pady=(0, 10))

        # Code & Year side by side
        two_col = ctk.CTkFrame(form_scroll, fg_color="transparent")
        two_col.pack(fill="x", pady=(0, 10))
        two_col.grid_columnconfigure(0, weight=3)
        two_col.grid_columnconfigure(1, weight=2)

        ctk.CTkLabel(two_col, text="Ký hiệu", font=ui_font(11, "bold"), text_color=PALETTE["text_main"]).grid(
            row=0, column=0, sticky="w", pady=(0, 4)
        )
        ctk.CTkLabel(two_col, text="Năm (Khóa học)", font=ui_font(11, "bold"), text_color=PALETTE["text_main"]).grid(
            row=0, column=1, sticky="w", padx=(10, 0), pady=(0, 4)
        )
        ctk.CTkEntry(
            two_col,
            textvariable=self.e_code,
            placeholder_text="VD: CNTT",
            height=36,
            corner_radius=8,
            fg_color=PALETTE["bg_subtle"],
            border_color=PALETTE["border"],
            text_color=PALETTE["text_main"],
            font=ui_font(12),
        ).grid(row=1, column=0, sticky="ew")
        self.e_year_entry = ctk.CTkEntry(
            two_col,
            textvariable=self.e_year,
            placeholder_text="2024",
            height=36,
            corner_radius=8,
            fg_color=PALETTE["bg_subtle"],
            border_color=PALETTE["border"],
            text_color=PALETTE["text_main"],
            font=ui_font(12),
        )
        self.e_year_entry.grid(row=1, column=1, sticky="ew", padx=(10, 0))

        # Status (visible in Edit mode)
        self.status_row = ctk.CTkFrame(form_scroll, fg_color="transparent")
        ctk.CTkLabel(self.status_row, text="Trạng thái hoạt động", font=ui_font(11, "bold"), text_color=PALETTE["text_main"]).pack(
            anchor="w", pady=(0, 4)
        )
        ttk.Combobox(
            self.status_row,
            textvariable=self.e_status,
            values=["Đang hoạt động", "Tạm ngưng"],
            state="readonly",
        ).pack(fill="x", pady=(0, 10))

        # Primary Action Buttons (Save / Create)
        self.primary_actions = ctk.CTkFrame(form_scroll, fg_color="transparent")
        self.primary_actions.pack(fill="x", pady=(6, 0))

        self.btn_submit_primary = ctk.CTkButton(
            self.primary_actions,
            text="Tạo đơn vị mới",
            command=self._submit_primary_action,
            fg_color=PALETTE["admin_accent"],
            hover_color=PALETTE["admin_accent_hover"],
            text_color="#FFFFFF",
            font=ui_font(13, "bold"),
            corner_radius=9,
            height=38,
        )
        self.btn_submit_primary.pack(fill="x", pady=(0, 6))

        self.btn_secondary_action = ctk.CTkButton(
            self.primary_actions,
            text="Xóa trắng biểu mẫu",
            command=self._handle_secondary_action,
            fg_color=PALETTE["bg_subtle"],
            hover_color=PALETTE["bg_hover"],
            text_color=PALETTE["text_main"],
            border_width=1,
            border_color=PALETTE["border"],
            font=ui_font(12, "bold"),
            corner_radius=9,
            height=34,
        )
        self.btn_secondary_action.pack(fill="x")

        # Edit-Only Danger & Lifecycle Section
        self.edit_lifecycle_box = ctk.CTkFrame(form_scroll, fg_color="transparent")
        ctk.CTkFrame(self.edit_lifecycle_box, fg_color=PALETTE["border"], height=1).pack(fill="x", pady=(14, 12))
        ctk.CTkLabel(
            self.edit_lifecycle_box,
            text="TRẠNG THÁI & XÓA ĐƠN VỊ",
            font=ui_font(10, "bold"),
            text_color=PALETTE["text_light"],
        ).pack(anchor="w", pady=(0, 8))

        toggle_row = ctk.CTkFrame(self.edit_lifecycle_box, fg_color="transparent")
        toggle_row.pack(fill="x", pady=(0, 8))
        self.btn_toggle_status = ctk.CTkButton(
            toggle_row,
            text="Tạm ngưng đơn vị",
            command=self._toggle_selected_status,
            fg_color="#FEF3C7",
            hover_color="#FDE68A",
            text_color="#92400E",
            border_width=1,
            border_color="#FCD34D",
            font=ui_font(12, "bold"),
            corner_radius=8,
            height=34,
        )
        self.btn_toggle_status.pack(side="left", fill="x", expand=True)

        ctk.CTkCheckBox(
            self.edit_lifecycle_box,
            text="Áp dụng tạm ngưng cho cả cấp con bên dưới",
            variable=self.cascade_delete_var,
            font=ui_font(11),
            text_color=PALETTE["text_muted"],
            fg_color=PALETTE["admin"],
            hover_color=PALETTE["admin_hover"],
            border_color=PALETTE["border_strong"],
            checkbox_width=16,
            checkbox_height=16,
            corner_radius=4,
        ).pack(anchor="w", pady=(0, 12))

        self.btn_hard_delete = ctk.CTkButton(
            self.edit_lifecycle_box,
            text="Xóa vĩnh viễn đơn vị này",
            command=self.hard_delete_selected,
            fg_color=PALETTE["danger"],
            hover_color="#B91C1C",
            text_color="#FFFFFF",
            font=ui_font(12, "bold"),
            corner_radius=8,
            height=36,
        )
        self.btn_hard_delete.pack(fill="x")
        ctk.CTkLabel(
            self.edit_lifecycle_box,
            text="Chỉ xóa được khi đơn vị không còn cấp con và chưa gắn sinh viên/bài viết/tài liệu.",
            font=ui_font(10),
            text_color=PALETTE["text_light"],
            wraplength=330,
            justify="left",
        ).pack(anchor="w", pady=(5, 0))

        self._start_create_mode("Truong", None)

    # =========================================================================
    # TREE UTILITIES
    # =========================================================================
    def _set_tree_expanded(self, tree: ttk.Treeview, opened: bool) -> None:
        def walk(parent: str) -> None:
            for iid in tree.get_children(parent):
                tree.item(iid, open=opened)
                walk(iid)

        walk("")

    def _build_breadcrumb_from_map(self, item_id: int, by_id: dict[int, dict]) -> str:
        parts: list[str] = []
        seen: set[int] = set()
        cur = by_id.get(item_id)
        while cur is not None:
            cid = int(cur["MaCongDong"])
            if cid in seen:
                break
            seen.add(cid)
            parts.append(cur.get("TenCongDong") or f"#{cid}")
            pid = cur.get("MaCongDongCha")
            cur = by_id.get(int(pid)) if pid is not None else None
        return "  ›  ".join(reversed(parts))

    # =========================================================================
    # TAB 1 LOGIC (BROWSE)
    # =========================================================================
    def refresh_browser(self) -> None:
        if not self._browse_by_id:
            for lvl in range(len(_LEVELS)):
                self._level_items[lvl] = []
                self.cascade_vars[lvl].set("")
                self.cascade_combos[lvl]["values"] = []
            self.chain_lbl.configure(text="Đang tải cây cộng đồng 5 cấp...")
            self.browse_detail_lbl.configure(text="")
        self._load_full_tree()

    def _populate_cascade_from_cache(self, level_idx: int, parent_id: int | None) -> None:
        """Điền nhanh 5 cấp chọn lọc trực tiếp từ cây cộng đồng đã tải về (0 ms, không gọi lại mạng)."""
        for downstream in range(level_idx, len(_LEVELS)):
            self._level_items[downstream] = []
            self.cascade_vars[downstream].set("")
            self.cascade_combos[downstream]["values"] = []

        items = [
            it
            for it in self._browse_by_id.values()
            if (it.get("MaCongDongCha") is None if parent_id is None else it.get("MaCongDongCha") == parent_id)
        ]
        items.sort(key=lambda r: (r.get("TenCongDong") or "").lower())
        self._level_items[level_idx] = items
        labels = [
            f"{it['TenCongDong']} ({it['KyHieu']})" if it.get("KyHieu") else it["TenCongDong"]
            for it in items
        ]
        self.cascade_combos[level_idx]["values"] = labels
        if items:
            self.cascade_combos[level_idx].current(0)
            cid = int(items[0]["MaCongDong"])
            path = self._build_breadcrumb_from_map(cid, self._browse_by_id)
            if path:
                self.chain_lbl.configure(text=path)
            if level_idx + 1 < len(_LEVELS):
                self._populate_cascade_from_cache(level_idx + 1, cid)
        else:
            self.cascade_vars[level_idx].set("")

    def _load_full_tree(self) -> None:
        addr = self._server_url()

        def on_done(res):
            status, data = res
            if status != 200:
                self._set_status(data.get("detail", f"Không tải được cây cộng đồng (mã {status})."), True)
                return
            for iid in self.tree_view.get_children():
                self.tree_view.delete(iid)
            self._browse_by_id.clear()
            for item in data.get("items", []):
                self._browse_by_id[int(item["MaCongDong"])] = item

            def insert_nodes(parent_iid: str, nodes: list[dict]) -> None:
                for node in nodes:
                    cid = str(node["MaCongDong"])
                    self.browse_by_id_safe(node)
                    self.tree_view.insert(
                        parent_iid,
                        "end",
                        iid=cid,
                        text=f" {node.get('TenCongDong') or ''}",
                        values=(
                            _LEVEL_LABEL.get(node.get("CapDo", ""), node.get("CapDo", "")),
                            node.get("KyHieu") or "-",
                            node.get("NamBatDau") or "-",
                        ),
                        open=True,
                    )
                    insert_nodes(cid, node.get("children", []))

            insert_nodes("", data.get("tree", []))
            if self._browse_by_id:
                self._populate_cascade_from_cache(0, None)
            else:
                self.chain_lbl.configure(text="Chọn một đơn vị trên cây hoặc bộ lọc 5 cấp để xem đường dẫn đầy đủ.")
            self._set_status(f"Đã đồng bộ {len(data.get('items', []))} đơn vị cộng đồng đang hoạt động.", False)

        self._run_async(lambda: tcp_command(addr, "M02", "COMMUNITIES_TREE", retries=2), on_done)

    def browse_by_id_safe(self, node: dict) -> None:
        self._browse_by_id[int(node["MaCongDong"])] = node

    def _on_browse_tree_select(self, _event=None) -> None:
        sel = self.tree_view.selection()
        if not sel:
            return
        cid = int(sel[0])
        node = self._browse_by_id.get(cid)
        if node:
            path = self._build_breadcrumb_from_map(cid, self._browse_by_id)
            self.chain_lbl.configure(text=path or node.get("TenCongDong", ""))
            lvl = _LEVEL_LABEL.get(node.get("CapDo", ""), node.get("CapDo", ""))
            code = node.get("KyHieu") or "Không có"
            year_txt = f"\nNăm bắt đầu: {node.get('NamBatDau')}" if node.get("NamBatDau") else ""
            self.browse_detail_lbl.configure(
                text=f"Mã đơn vị: #{cid}\nCấp độ: {lvl}\nKý hiệu: {code}{year_txt}"
            )

    def _fetch_cascade_level(self, level_idx: int, parent_id: int | None) -> None:
        if self._browse_by_id:
            self._populate_cascade_from_cache(level_idx, parent_id)
            return
        addr = self._server_url()

        def on_done(res):
            status, data = res
            if status != 200:
                self._set_status(data.get("detail", f"Không tải được cấp {_LEVELS[level_idx][1]}."), True)
                return
            items = data.get("items", [])
            self._level_items[level_idx] = items
            labels = [
                f"{it['TenCongDong']} ({it['KyHieu']})" if it.get("KyHieu") else it["TenCongDong"]
                for it in items
            ]
            self.cascade_combos[level_idx]["values"] = labels
            if items:
                self.cascade_combos[level_idx].current(0)
                self._on_cascade_select(level_idx)
            else:
                self.cascade_vars[level_idx].set("")

        if parent_id is None:
            self._run_async(lambda: tcp_command(addr, "M02", "COMMUNITIES_ROOTS", retries=2), on_done)
        else:
            self._run_async(
                lambda: tcp_command(addr, "M02", "COMMUNITIES_CHILDREN", {"parent_id": parent_id}, retries=2),
                on_done,
            )

    def _on_cascade_select(self, level_idx: int) -> None:
        for downstream in range(level_idx + 1, len(_LEVELS)):
            self._level_items[downstream] = []
            self.cascade_vars[downstream].set("")
            self.cascade_combos[downstream]["values"] = []

        idx = self.cascade_combos[level_idx].current()
        if idx < 0 or idx >= len(self._level_items[level_idx]):
            return
        selected = self._level_items[level_idx][idx]
        cid = int(selected["MaCongDong"])
        if self._browse_by_id:
            path = self._build_breadcrumb_from_map(cid, self._browse_by_id)
            if path:
                self.chain_lbl.configure(text=path)
            if level_idx + 1 < len(_LEVELS):
                self._populate_cascade_from_cache(level_idx + 1, cid)
            return
        self._load_chain_preview(cid)
        if level_idx + 1 < len(_LEVELS):
            self._fetch_cascade_level(level_idx + 1, cid)

    def _load_chain_preview(self, community_id: int) -> None:
        addr = self._server_url()

        def on_done(res):
            status, data = res
            if status != 200:
                return
            chain = data.get("chain", [])
            if chain:
                pretty = "  ›  ".join(it.get("TenCongDong", "") for it in chain)
                self.chain_lbl.configure(text=pretty)

        self._run_async(
            lambda: tcp_command(addr, "M02", "COMMUNITIES_CHAIN", {"lop_id": community_id}, retries=2),
            on_done,
        )

    # =========================================================================
    # TAB 2 LOGIC (ADMIN TREE + INSPECTOR + CRUD + HARD DELETE)
    # =========================================================================
    def load_admin_list(self) -> None:
        tok = self._token()
        if not tok:
            self._set_status("Cần đăng nhập tài khoản Quản trị viên để quản lý đơn vị.", True)
            return
        addr = self._server_url()

        def on_done(res):
            status, data = res
            if status != 200:
                self._set_status(data.get("detail", f"Không tải được danh sách Admin (mã {status})."), True)
                return
            items = data.get("items", [])
            self._admin_all_cache = list(items)
            self._all_items_by_id = {int(row["MaCongDong"]): row for row in items}
            self._apply_admin_filter_render()
            self._refresh_parent_choices(preserve_parent_id=self._editing_parent_id)
            self._set_status(f"Đã tải {len(items)} đơn vị cộng đồng.", False)

        self._run_async(lambda: tcp_command(addr, "M02", "ADMIN_LIST", token=tok, retries=2), on_done)

    def _apply_admin_filter_render(self) -> None:
        for iid in self.admin_tree.get_children():
            self.admin_tree.delete(iid)

        kw = self.f_search.get().strip().lower()
        cap_filter = _LABEL_TO_LEVEL.get(self.f_cap.get(), "")
        st_filter = _LABEL_TO_STATUS.get(self.f_status.get(), "")

        all_items = self._admin_all_cache
        filtering = bool(kw or cap_filter or st_filter)

        if not filtering:
            # Render real 5-level expandable parent->child hierarchy!
            by_parent: dict[int | None, list[dict]] = {}
            for row in all_items:
                pid = row.get("MaCongDongCha")
                key = int(pid) if pid is not None and int(pid) in self._all_items_by_id else None
                by_parent.setdefault(key, []).append(row)

            def insert_branch(parent_iid: str, parent_key: int | None) -> None:
                children = sorted(
                    by_parent.get(parent_key, []),
                    key=lambda r: (r.get("TrangThai") != "DangHoatDong", (r.get("TenCongDong") or "").lower(), int(r["MaCongDong"])),
                )
                for row in children:
                    cid = int(row["MaCongDong"])
                    tags = ("inactive",) if row.get("TrangThai") != "DangHoatDong" else ()
                    self.admin_tree.insert(
                        parent_iid,
                        "end",
                        iid=str(cid),
                        text=f" {row.get('TenCongDong') or ''}  (#{cid})",
                        values=(
                            _LEVEL_LABEL.get(row.get("CapDo", ""), row.get("CapDo", "")),
                            row.get("KyHieu") or "-",
                            _STATUS_LABELS.get(row.get("TrangThai", ""), row.get("TrangThai", "")),
                        ),
                        tags=tags,
                        open=True,
                    )
                    insert_branch(str(cid), cid)

            insert_branch("", None)
            self.admin_count_lbl.configure(text=f"Cây quản trị 5 cấp ({len(all_items)} đơn vị)")
        else:
            # Flat filtered results showing matching units cleanly
            matched: list[dict] = []
            for row in all_items:
                if cap_filter and row.get("CapDo") != cap_filter:
                    continue
                if st_filter and row.get("TrangThai") != st_filter:
                    continue
                if kw:
                    hay = f"{row.get('TenCongDong') or ''} {row.get('KyHieu') or ''} #{row.get('MaCongDong')}".lower()
                    if kw not in hay:
                        continue
                matched.append(row)

            for row in matched:
                cid = int(row["MaCongDong"])
                tags = ("inactive",) if row.get("TrangThai") != "DangHoatDong" else ()
                parent_hint = ""
                if row.get("MaCongDongCha") and int(row["MaCongDongCha"]) in self._all_items_by_id:
                    pname = self._all_items_by_id[int(row["MaCongDongCha"])].get("TenCongDong") or ""
                    parent_hint = f"  [{pname}]"
                self.admin_tree.insert(
                    "",
                    "end",
                    iid=str(cid),
                    text=f" {row.get('TenCongDong') or ''} (#{cid}){parent_hint}",
                    values=(
                        _LEVEL_LABEL.get(row.get("CapDo", ""), row.get("CapDo", "")),
                        row.get("KyHieu") or "-",
                        _STATUS_LABELS.get(row.get("TrangThai", ""), row.get("TrangThai", "")),
                    ),
                    tags=tags,
                )
            self.admin_count_lbl.configure(text=f"Kết quả lọc ({len(matched)} / {len(all_items)} đơn vị)")

        # Re-select item if still present
        if self._selected_admin_id is not None and self.admin_tree.exists(str(self._selected_admin_id)):
            self.admin_tree.selection_set(str(self._selected_admin_id))
            self.admin_tree.see(str(self._selected_admin_id))

    def _current_form_level_code(self) -> str:
        return _LABEL_TO_LEVEL.get(self.e_cap.get(), "Truong")

    def _sync_year_entry_state(self) -> None:
        is_khoahoc = self._current_form_level_code() == "KhoaHoc"
        self.e_year_entry.configure(
            state="normal" if is_khoahoc else "disabled",
            fg_color=PALETTE["bg_subtle"] if is_khoahoc else "#ECEEF2",
        )
        if not is_khoahoc:
            self.e_year.set("")

    def _on_form_level_changed(self) -> None:
        self._editing_parent_id = None
        self._refresh_parent_choices(preserve_parent_id=None)
        self._sync_year_entry_state()
        if self._form_mode == "create":
            lvl_code = self._current_form_level_code()
            lvl_lbl = _LEVEL_LABEL.get(lvl_code, lvl_code)
            self.form_mode_badge.configure(text=f"TẠO MỚI · {lvl_lbl.upper()}")
            if lvl_code == "Truong":
                self.form_path_lbl.configure(text="Cấp gốc (Trường) — không cần chọn đơn vị cha.")
            else:
                exp = _LEVEL_LABEL.get(_EXPECTED_PARENT[lvl_code] or "", "")
                self.form_path_lbl.configure(text=f"Chọn {exp} làm đơn vị cha rồi nhập tên {lvl_lbl} mới.")

    def _refresh_parent_choices(self, preserve_parent_id: int | None = None) -> None:
        cap = self._current_form_level_code()
        expected_parent_cap = _EXPECTED_PARENT.get(cap)
        if not expected_parent_cap:
            self._parent_choices = []
            self.e_parent_cb["values"] = ["(Không có — cấp Trường)"]
            self.e_parent.set("(Không có — cấp Trường)")
            self.e_parent_cb.configure(state="disabled")
            return

        self.e_parent_cb.configure(state="readonly")
        source_rows = self._admin_all_cache or list(self._all_items_by_id.values())
        candidates = [
            row
            for row in source_rows
            if row.get("CapDo") == expected_parent_cap
            and (
                row.get("TrangThai") == "DangHoatDong"
                or (preserve_parent_id is not None and int(row["MaCongDong"]) == int(preserve_parent_id))
            )
        ]
        if preserve_parent_id is not None and all(int(r["MaCongDong"]) != int(preserve_parent_id) for r in candidates):
            candidates.append(
                {
                    "MaCongDong": int(preserve_parent_id),
                    "CapDo": expected_parent_cap,
                    "TenCongDong": f"Đơn vị #{preserve_parent_id}",
                    "TrangThai": "NgungHoatDong",
                }
            )
        candidates.sort(key=lambda r: (r.get("TenCongDong") or "").lower())
        self._parent_choices = candidates

        if not candidates:
            exp_lbl = _LEVEL_LABEL.get(expected_parent_cap, expected_parent_cap)
            self.e_parent_cb["values"] = [f"(Chưa có {exp_lbl} đang hoạt động)"]
            self.e_parent.set(f"(Chưa có {exp_lbl} đang hoạt động)")
            return

        labels = [
            f"{it['TenCongDong']} (#{it['MaCongDong']})"
            + (" · Tạm ngưng" if it.get("TrangThai") != "DangHoatDong" else "")
            for it in candidates
        ]
        self.e_parent_cb["values"] = labels
        target_idx = 0
        if preserve_parent_id is not None:
            for i, it in enumerate(candidates):
                if int(it["MaCongDong"]) == int(preserve_parent_id):
                    target_idx = i
                    break
        self.e_parent_cb.current(target_idx)

    def _selected_parent_id(self) -> int | None:
        if not self._parent_choices:
            return None
        idx = self.e_parent_cb.current()
        if 0 <= idx < len(self._parent_choices):
            return int(self._parent_choices[idx]["MaCongDong"])
        return None

    def _start_create_mode(self, level_code: str, parent_id: int | None) -> None:
        self._form_mode = "create"
        self._selected_admin_id = None
        self._editing_parent_id = parent_id
        if self.admin_tree.selection():
            self.admin_tree.selection_remove(*self.admin_tree.selection())

        lvl_lbl = _LEVEL_LABEL.get(level_code, "Trường")
        self.e_id.set("(Đơn vị mới)")
        self.e_cap.set(lvl_lbl)
        self.e_cap_cb.configure(state="readonly")
        self.e_code.set("")
        self.e_name.set("")
        self.e_year.set("")
        self.e_status.set("Đang hoạt động")

        self.form_mode_badge.configure(
            text=f"TẠO MỚI · {lvl_lbl.upper()}",
            fg_color=PALETTE["admin_soft"],
            text_color=PALETTE["admin_accent"],
        )
        if parent_id is not None and parent_id in self._all_items_by_id:
            path = self._build_breadcrumb_from_map(parent_id, self._all_items_by_id)
            self.form_path_lbl.configure(text=f"Trực thuộc: {path}")
        elif level_code == "Truong":
            self.form_path_lbl.configure(text="Cấp gốc (Trường) — không thuộc đơn vị cha.")
        else:
            exp = _LEVEL_LABEL.get(_EXPECTED_PARENT.get(level_code) or "", "")
            self.form_path_lbl.configure(text=f"Chọn {exp} làm đơn vị cha rồi nhập thông tin.")

        self._refresh_parent_choices(preserve_parent_id=parent_id)
        self._sync_year_entry_state()

        self.status_row.pack_forget()
        self.edit_lifecycle_box.pack_forget()
        self.btn_submit_primary.configure(
            text=f"Tạo {lvl_lbl} mới",
            fg_color=PALETTE["admin_accent"],
            hover_color=PALETTE["admin_accent_hover"],
        )
        self.btn_secondary_action.configure(text="Xóa trắng biểu mẫu")
        self.btn_add_child_top.configure(text="+ Thêm cấp con", state="disabled")
        try:
            self.e_name_entry.focus_set()
        except Exception:
            pass

    def _start_add_child_from_selected(self) -> None:
        if self._selected_admin_id is None:
            return
        row = self._all_items_by_id.get(self._selected_admin_id)
        if not row:
            return
        if row.get("TrangThai") != "DangHoatDong":
            messagebox.showwarning(
                "Đơn vị đang tạm ngưng",
                "Không thể thêm cấp con vào đơn vị đang tạm ngưng. Hãy kích hoạt lại đơn vị này trước.",
            )
            return
        next_lvl = _NEXT_CHILD_LEVEL.get(row.get("CapDo", ""))
        if not next_lvl:
            return
        self._start_create_mode(next_lvl, int(row["MaCongDong"]))

    def _on_admin_select(self, _event=None) -> None:
        sel = self.admin_tree.selection()
        if not sel:
            return
        cid = int(sel[0])
        row = self._all_items_by_id.get(cid)
        if not row:
            return

        self._form_mode = "edit"
        self._selected_admin_id = cid
        cap_code = row.get("CapDo") or "Truong"
        cap_lbl = _LEVEL_LABEL.get(cap_code, cap_code)
        self._editing_parent_id = int(row["MaCongDongCha"]) if row.get("MaCongDongCha") is not None else None

        self.e_id.set(f"ID #{cid}")
        self.e_cap.set(cap_lbl)
        self.e_cap_cb.configure(state="disabled")
        self.e_code.set(row.get("KyHieu") or "")
        self.e_name.set(row.get("TenCongDong") or "")
        self.e_year.set("" if row.get("NamBatDau") is None else str(row.get("NamBatDau")))
        st_code = row.get("TrangThai") or "DangHoatDong"
        self.e_status.set(_STATUS_LABELS.get(st_code, "Đang hoạt động"))

        self._refresh_parent_choices(preserve_parent_id=self._editing_parent_id)
        self._sync_year_entry_state()

        path = self._build_breadcrumb_from_map(cid, self._all_items_by_id)
        self.form_path_lbl.configure(text=path or row.get("TenCongDong", ""))

        is_active = st_code == "DangHoatDong"
        self.form_mode_badge.configure(
            text=f"CHỈNH SỬA · {cap_lbl.upper()}",
            fg_color=PALETTE["admin"] if is_active else "#FEF3C7",
            text_color="#F8FAFC" if is_active else "#92400E",
        )

        self.status_row.pack(fill="x", before=self.primary_actions)
        self.btn_submit_primary.configure(
            text="Lưu cập nhật",
            fg_color=PALETTE["admin"],
            hover_color=PALETTE["admin_hover"],
        )

        next_lvl = _NEXT_CHILD_LEVEL.get(cap_code)
        if next_lvl and is_active:
            next_lbl = _LEVEL_LABEL[next_lvl]
            self.btn_secondary_action.configure(text=f"+ Thêm {next_lbl} vào đây")
            self.btn_add_child_top.configure(text=f"+ Thêm {next_lbl}", state="normal")
        else:
            self.btn_secondary_action.configure(text="+ Chuyển sang Tạo Trường mới")
            self.btn_add_child_top.configure(text="+ Thêm cấp con", state="disabled")

        if is_active:
            self.btn_toggle_status.configure(
                text="Tạm ngưng đơn vị",
                fg_color="#FEF3C7",
                hover_color="#FDE68A",
                text_color="#92400E",
                border_color="#FCD34D",
            )
        else:
            self.btn_toggle_status.configure(
                text="Kích hoạt lại đơn vị",
                fg_color=PALETTE["success_bg"],
                hover_color="#DCFCE7",
                text_color=PALETTE["success"],
                border_color="#86EFAC",
            )

        self.edit_lifecycle_box.pack(fill="x")

    _on_admin_row_select = _on_admin_select

    def _clear_form(self) -> None:
        self._start_create_mode("Truong", None)

    def _submit_primary_action(self) -> None:
        if self._form_mode == "edit" and self._selected_admin_id is not None:
            self.update_community()
        else:
            self.create_community()

    def _handle_secondary_action(self) -> None:
        if self._form_mode == "edit" and self._selected_admin_id is not None:
            row = self._all_items_by_id.get(self._selected_admin_id)
            if row and _NEXT_CHILD_LEVEL.get(row.get("CapDo", "")) and row.get("TrangThai") == "DangHoatDong":
                self._start_add_child_from_selected()
                return
        self._start_create_mode("Truong", None)

    def _parse_optional_year(self) -> int | None:
        raw = self.e_year.get().strip()
        if not raw:
            return None
        if not raw.isdigit():
            raise ValueError("Năm bắt đầu phải là số nguyên (ví dụ 2024).")
        return int(raw)

    def create_community(self) -> None:
        tok = self._token()
        if not tok:
            self._set_status("Cần đăng nhập Quản trị viên để tạo đơn vị mới.", True)
            return
        name = self.e_name.get().strip()
        if not name:
            self._set_status("Vui lòng nhập Tên đơn vị.", True)
            return
        try:
            year_val = self._parse_optional_year()
        except ValueError as exc:
            self._set_status(str(exc), True)
            return

        cap_code = self._current_form_level_code()
        parent_id = None if cap_code == "Truong" else self._selected_parent_id()
        if cap_code != "Truong" and parent_id is None:
            exp_lbl = _LEVEL_LABEL.get(_EXPECTED_PARENT.get(cap_code) or "", "cha")
            self._set_status(f"Chưa có đơn vị {exp_lbl} hợp lệ để gắn vào.", True)
            return

        payload = {
            "cap_do": cap_code,
            "ten_cong_dong": name,
            "ma_cong_dong_cha": parent_id,
            "ky_hieu": self.e_code.get().strip() or None,
            "nam_bat_dau": year_val,
        }
        addr = self._server_url()

        def on_done(res):
            status, data = res
            if status in (200, 201):
                created = data.get("community") or {}
                self._selected_admin_id = int(created["MaCongDong"]) if created.get("MaCongDong") else None
                self._set_status(data.get("message", "Đã tạo đơn vị mới."), False)
                self.e_name.set("")
                self.e_code.set("")
                self.load_admin_list()
                self.refresh_browser()
            else:
                msg = data.get("detail", f"Tạo đơn vị thất bại (mã {status}).")
                self._set_status(msg, True)
                messagebox.showerror("Không thể tạo đơn vị", msg)

        self._run_async(lambda: tcp_command(addr, "M02", "ADMIN_CREATE", payload, token=tok), on_done)

    def update_community(self) -> None:
        tok = self._token()
        if not tok:
            self._set_status("Cần đăng nhập Quản trị viên để cập nhật đơn vị.", True)
            return
        if self._selected_admin_id is None:
            self._set_status("Vui lòng chọn một đơn vị trong cây để cập nhật.", True)
            return
        cid = self._selected_admin_id
        try:
            year_val = self._parse_optional_year()
        except ValueError as exc:
            self._set_status(str(exc), True)
            return

        cap_code = self._current_form_level_code()
        payload: dict[str, object] = {
            "community_id": cid,
            "ten_cong_dong": self.e_name.get().strip(),
            "ky_hieu": self.e_code.get().strip(),
            "nam_bat_dau": year_val,
            "trang_thai": _LABEL_TO_STATUS.get(self.e_status.get(), "DangHoatDong"),
        }
        if cap_code != "Truong":
            payload["ma_cong_dong_cha"] = self._selected_parent_id()

        addr = self._server_url()

        def on_done(res):
            status, data = res
            if status == 200:
                self._set_status(data.get("message", "Đã lưu thay đổi đơn vị."), False)
                self.load_admin_list()
                self.refresh_browser()
            else:
                msg = data.get("detail", f"Cập nhật thất bại (mã {status}).")
                self._set_status(msg, True)
                messagebox.showerror("Không thể cập nhật", msg)

        self._run_async(lambda: tcp_command(addr, "M02", "ADMIN_UPDATE", payload, token=tok), on_done)

    def _toggle_selected_status(self) -> None:
        if self._selected_admin_id is None:
            return
        row = self._all_items_by_id.get(self._selected_admin_id)
        if not row:
            return
        if row.get("TrangThai") == "DangHoatDong":
            self.deactivate_community()
        else:
            self.e_status.set("Đang hoạt động")
            self.update_community()

    def deactivate_community(self) -> None:
        tok = self._token()
        if not tok or self._selected_admin_id is None:
            self._set_status("Chọn một đơn vị trong cây trước khi tạm ngưng.", True)
            return
        cid = self._selected_admin_id
        row = self._all_items_by_id.get(cid, {})
        cascade = bool(self.cascade_delete_var.get())
        note = " cùng toàn bộ cấp con bên dưới" if cascade else ""
        if not messagebox.askyesno(
            "Xác nhận tạm ngưng",
            f"Tạm ngưng đơn vị '{row.get('TenCongDong', cid)}' (#{cid}){note}?",
        ):
            return

        addr = self._server_url()
        payload: dict[str, object] = {"community_id": cid}
        if cascade:
            payload["cascade"] = True

        def on_done(res):
            status, data = res
            if status == 200:
                self._set_status(data.get("message", "Đã tạm ngưng đơn vị."), False)
                self.load_admin_list()
                self.refresh_browser()
            else:
                msg = data.get("detail", f"Tạm ngưng thất bại (mã {status}).")
                self._set_status(msg, True)
                messagebox.showerror("Không thể tạm ngưng", msg)

        self._run_async(lambda: tcp_command(addr, "M02", "ADMIN_DELETE", payload, token=tok), on_done)

    def hard_delete_selected(self) -> None:
        """Xóa vĩnh viễn một đơn vị cộng đồng qua lệnh TCP M02.ADMIN_DELETE (hard=True)."""
        tok = self._token()
        if not tok or self._selected_admin_id is None:
            self._set_status("Chọn một đơn vị trong cây trước khi xóa.", True)
            return
        cid = self._selected_admin_id
        row = self._all_items_by_id.get(cid, {})
        name = row.get("TenCongDong") or f"#{cid}"
        lvl_lbl = _LEVEL_LABEL.get(row.get("CapDo", ""), "đơn vị")
        if not messagebox.askyesno(
            "Xác nhận xóa vĩnh viễn",
            f"Bạn có chắc chắn muốn XÓA VĨNH VIỄN {lvl_lbl} '{name}' (#{cid}) khỏi hệ thống?\n\n"
            "Thao tác này không thể hoàn tác.",
            icon="warning",
        ):
            return

        addr = self._server_url()

        def on_done(res):
            status, data = res
            if status == 200:
                if not data.get("deleted"):
                    msg = (
                        "Máy chủ TCP hiện chưa hỗ trợ xóa vĩnh viễn (hard=True), "
                        "đơn vị mới chỉ được tạm ngưng."
                    )
                    self._set_status(msg, True)
                    messagebox.showinfo("Thông báo máy chủ", msg)
                else:
                    self._set_status(data.get("message", f"Đã xóa vĩnh viễn '{name}'."), False)
                    self._start_create_mode("Truong", None)
                self.load_admin_list()
                self.refresh_browser()
            else:
                msg = data.get("detail", f"Xóa đơn vị thất bại (mã {status}).")
                self._set_status(msg, True)
                messagebox.showerror("Không thể xóa đơn vị", msg)

        self._run_async(
            lambda: tcp_command(addr, "M02", "ADMIN_DELETE", {"community_id": cid, "hard": True}, token=tok),
            on_done,
        )
