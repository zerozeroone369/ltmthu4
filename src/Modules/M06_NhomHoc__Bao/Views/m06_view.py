"""Tkinter Desktop View cho M6: Nhóm học tập (Bảo)."""
from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk

from client_ui import ReportViolationDialog
from src.Shared.tcp_view_client import tcp_command
from .view_helpers import (
    GROUP_STATUS_LABELS,
    MEMBERSHIP_LABELS,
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

_GROUP_STATUSES = ["Tất cả", *GROUP_STATUS_LABELS.values()]


class Module06View(ttk.Frame):
    """Màn hình Desktop Tkinter cho Nhóm học tập — Danh sách gọn, Menu ⋮ tạo nhóm và thanh Quản lý riêng."""

    def __init__(
        self,
        parent,
        server_url: str = "127.0.0.1:9000",
        auth_token: str = "",
        get_token=None,
        get_server_url=None,
        embedded_shell: bool = False,
        on_open_chat=None,
    ):
        super().__init__(parent, padding=10)
        self.server_url = server_url or "127.0.0.1:9000"
        self.auth_token = auth_token
        self._get_token_cb = get_token
        self._get_server_url_cb = get_server_url
        self._embedded_shell = embedded_shell
        self._on_open_chat = on_open_chat

        self._subjects: list[dict] = []
        self._communities: list[dict] = []
        self._groups_by_id: dict[int, dict] = {}
        self._ordered_group_ids: list[int] = []
        self._leader_groups_by_id: dict[int, dict] = {}
        self._leader_group_ids: list[int] = []
        self._selected_group_id: int | None = None
        self._selected_leader_group_id: int | None = None
        self._selected_detail: dict | None = None
        self._successor_items: list[dict] = []
        self._quick_auth: QuickAuthBar | None = None
        self._active_section: str = "list"

        self._create_dialog: tk.Toplevel | None = None
        self.create_subject_cb: ttk.Combobox | None = None
        self.create_comm_cb: ttk.Combobox | None = None
        self.new_name_var = tk.StringVar()
        self.new_subject_var = tk.StringVar()
        self.new_comm_var = tk.StringVar()
        self.new_max_var = tk.IntVar(value=10)
        self.new_goal_var = tk.StringVar()

        self._build_header()
        if not self._has_external_token_provider():
            self._quick_auth = QuickAuthBar(self, self._server_url, on_login=self._on_quick_login)
            self._quick_auth.pack(fill="x", pady=(0, 8))
        self._build_pages()
        self.show_section("list")
        if not self._embedded_shell:
            self.after(200, self.load_initial_data)

    def on_session_changed(self) -> None:
        """Reload study groups on login and wipe stale user/leader data cleanly on logout."""
        if not self._token():
            self._groups_by_id.clear()
            self._ordered_group_ids.clear()
            self._leader_groups_by_id.clear()
            self._leader_group_ids.clear()
            self._selected_group_id = None
            self._selected_leader_group_id = None
            self._selected_detail = None
            for iid in self.groups_tree.get_children():
                self.groups_tree.delete(iid)
            for iid in self.members_tree.get_children():
                self.members_tree.delete(iid)
            self.detail_lbl.config(text="Chọn một nhóm bên trái để xem chi tiết.")
            self.join_msg_var.set("")
            self.join_btn.configure(state="disabled")
            self.leave_btn.configure(state="disabled")
            if getattr(self, "chat_group_btn", None) is not None:
                self.chat_group_btn.configure(state="disabled")
            self._clear_leader_panel()
            self.show_section("list")
            self._set_status("Đã đăng xuất.", False)
            return
        self.load_initial_data()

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
        self._leader_groups_by_id.clear()
        self._leader_group_ids.clear()
        self._selected_leader_group_id = None
        self._clear_leader_panel()
        self.search_groups()
        self.load_leader_groups()
        if self._selected_group_id:
            self.load_group_detail(self._selected_group_id)

    def _set_status(self, message: str, is_error: bool = False) -> None:
        self.status_lbl.config(text=message, foreground="#dc2626" if is_error else "#15803d")

    def load_initial_data(self) -> None:
        self.load_meta()
        self.search_groups()
        self.load_leader_groups()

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
        self.action_menu.add_command(
            label="Danh sách nhóm",
            command=lambda: self.show_section("list"),
        )
        self.action_menu.add_command(
            label="Tạo nhóm mới...",
            command=self.open_create_group_dialog,
        )
        self.action_menu.add_command(
            label="Quản lý nhóm (Trưởng nhóm)",
            command=lambda: self.show_section("leader"),
        )
        self.action_menu.add_separator()
        self.action_menu.add_command(
            label="Làm mới",
            command=self.load_initial_data,
        )

        if not self._embedded_shell:
            ttk.Label(
                hdr,
                text="Nhóm học tập",
                font=("Segoe UI", 12, "bold"),
            ).pack(side="left")
        ttk.Button(hdr, text="+ Tạo nhóm mới", command=self.open_create_group_dialog).pack(side="left", padx=(4, 6))
        ttk.Button(hdr, text="Quản lý nhóm", command=lambda: self.show_section("leader")).pack(side="left", padx=(0, 6))
        ttk.Button(hdr, text="Danh sách nhóm", command=lambda: self.show_section("list")).pack(side="left")
        ttk.Button(hdr, text="Làm mới", command=self.load_initial_data).pack(side="right")

        self.status_lbl = ttk.Label(
            self,
            text="Chọn nhóm để xem chi tiết hoặc bấm ⋮ để tạo nhóm / quản lý nhóm.",
            foreground="#475569",
            wraplength=820,
        )
        self.status_lbl.pack(fill="x", pady=(0, 6))

    def _show_action_menu(self) -> None:
        x = self.menu_btn.winfo_rootx()
        y = self.menu_btn.winfo_rooty() + self.menu_btn.winfo_height()
        try:
            self.action_menu.tk_popup(x, y)
        finally:
            self.action_menu.grab_release()

    def _build_pages(self) -> None:
        self.page_container = ttk.Frame(self)
        self.page_container.pack(fill="both", expand=True)

        self.list_page = ttk.Frame(self.page_container)
        self.leader_page = ttk.Frame(self.page_container)

        self._build_filters(self.list_page)
        self._build_list_and_detail(self.list_page)
        self._build_leader_management_page(self.leader_page)

    def show_section(self, section: str) -> None:
        target = "leader" if section == "leader" else "list"
        self._active_section = target

        self.list_page.pack_forget()
        self.leader_page.pack_forget()
        if target == "leader":
            self.leader_page.pack(fill="both", expand=True)
            if self._token():
                self.load_leader_groups()
            else:
                self._clear_leader_panel()
        else:
            self.list_page.pack(fill="both", expand=True)

    def _build_filters(self, parent: ttk.Frame) -> None:
        flt = ttk.LabelFrame(parent, text="Tìm kiếm & Lọc nhóm", padding=8)
        flt.pack(fill="x", pady=(0, 8))

        self.q_var = tk.StringVar()
        self.filter_subject_var = tk.StringVar(value="Tất cả")
        self.filter_comm_var = tk.StringVar(value="Tất cả")
        self.filter_status_var = tk.StringVar(value="Tất cả")
        self.only_mine_var = tk.BooleanVar(value=False)

        ttk.Label(flt, text="Từ khóa:").grid(row=0, column=0, sticky="w", padx=(0, 4))
        q_entry = ttk.Entry(flt, textvariable=self.q_var, width=24)
        q_entry.grid(row=0, column=1, sticky="ew", padx=(0, 10))
        q_entry.bind("<Return>", lambda _e: self.search_groups())

        ttk.Label(flt, text="Môn học:").grid(row=0, column=2, sticky="w", padx=(0, 4))
        self.filter_subject_cb = ttk.Combobox(flt, textvariable=self.filter_subject_var, state="readonly", width=22)
        self.filter_subject_cb.grid(row=0, column=3, sticky="w", padx=(0, 10))

        ttk.Label(flt, text="Cộng đồng:").grid(row=0, column=4, sticky="w", padx=(0, 4))
        self.filter_comm_cb = ttk.Combobox(flt, textvariable=self.filter_comm_var, state="readonly", width=24)
        self.filter_comm_cb.grid(row=0, column=5, sticky="w", padx=(0, 10))

        ttk.Label(flt, text="Trạng thái:").grid(row=1, column=0, sticky="w", pady=(6, 0))
        ttk.Combobox(
            flt,
            textvariable=self.filter_status_var,
            values=_GROUP_STATUSES,
            state="readonly",
            width=14,
        ).grid(row=1, column=1, sticky="w", pady=(6, 0))

        ttk.Checkbutton(flt, text="Chỉ nhóm của tôi", variable=self.only_mine_var).grid(
            row=1, column=2, columnspan=2, sticky="w", pady=(6, 0)
        )
        ttk.Button(flt, text="Tìm kiếm", command=self.search_groups).grid(
            row=1, column=5, sticky="e", pady=(6, 0)
        )
        flt.columnconfigure(1, weight=1)

    def _build_list_and_detail(self, parent: ttk.Frame) -> None:
        paned = ttk.PanedWindow(parent, orient="horizontal")
        paned.pack(fill="both", expand=True)

        left = ttk.Frame(paned, padding=(0, 0, 6, 0))
        right = ttk.Frame(paned, padding=(6, 0, 0, 0))
        paned.add(left, weight=3)
        paned.add(right, weight=2)

        list_box = ttk.LabelFrame(left, text="Danh sách nhóm học", padding=6)
        list_box.pack(fill="both", expand=True)

        cols = ("TenNhom", "TenMonHoc", "TenCongDong", "SiSo", "TrangThai", "TenTruongNhom")
        self.groups_tree = ttk.Treeview(list_box, columns=cols, show="headings", height=16)
        col_specs = (
            ("TenNhom", "Tên nhóm", 130, 95, True, "w"),
            ("TenMonHoc", "Môn học", 135, 95, True, "w"),
            ("TenCongDong", "Cộng đồng", 135, 95, True, "w"),
            ("SiSo", "Sĩ số", 55, 50, False, "center"),
            ("TrangThai", "Trạng thái", 90, 82, False, "center"),
            ("TenTruongNhom", "Trưởng nhóm", 115, 95, True, "w"),
        )
        for col, label, width, minw, stretch, anchor in col_specs:
            self.groups_tree.heading(col, text=label)
            self.groups_tree.column(col, width=width, minwidth=minw, stretch=stretch, anchor=anchor)

        vsb = ttk.Scrollbar(list_box, orient="vertical", command=self.groups_tree.yview)
        hsb = ttk.Scrollbar(list_box, orient="horizontal", command=self.groups_tree.xview)
        self.groups_tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        self.groups_tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        hsb.grid(row=1, column=0, sticky="ew")
        list_box.rowconfigure(0, weight=1)
        list_box.columnconfigure(0, weight=1)
        self.groups_tree.bind("<<TreeviewSelect>>", self._on_select_group)

        self.detail_box = ttk.LabelFrame(right, text="Chi tiết nhóm", padding=8)
        self.detail_box.pack(fill="both", expand=True)

        self.detail_lbl = ttk.Label(
            self.detail_box,
            text="Chọn một nhóm bên trái để xem chi tiết.",
            wraplength=370,
            justify="left",
        )
        self.detail_lbl.pack(fill="x", pady=(0, 8))

        join_box = ttk.LabelFrame(self.detail_box, text="Tham gia / Rời nhóm", padding=8)
        join_box.pack(fill="x", pady=(0, 8))
        ttk.Label(join_box, text="Lời nhắn:").grid(row=0, column=0, sticky="w")
        self.join_msg_var = tk.StringVar()
        ttk.Entry(join_box, textvariable=self.join_msg_var).grid(row=0, column=1, sticky="ew", padx=(6, 0))
        join_box.columnconfigure(1, weight=1)

        btn_row = ttk.Frame(join_box)
        btn_row.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(6, 0))
        self.join_btn = ttk.Button(btn_row, text="Xin tham gia", command=self.join_selected_group, state="disabled")
        self.join_btn.pack(side="left")
        self.leave_btn = ttk.Button(btn_row, text="Rời nhóm", command=self.leave_group_as_member, state="disabled")
        self.leave_btn.pack(side="left", padx=6)
        if callable(self._on_open_chat):
            self.chat_group_btn = ttk.Button(
                btn_row, text="Chat nhóm", command=self._open_selected_group_chat, state="disabled"
            )
            self.chat_group_btn.pack(side="left", padx=(0, 6))
        ttk.Button(btn_row, text="Báo cáo", command=self._report_selected_group).pack(side="right")

        mem_box = ttk.LabelFrame(self.detail_box, text="Thành viên nhóm", padding=6)
        mem_box.pack(fill="both", expand=True)
        mcols = ("HoTen", "VaiTro", "NgayThamGia")
        self.members_tree = ttk.Treeview(mem_box, columns=mcols, show="headings", height=10)
        for col, title, w, stretch in (
            ("HoTen", "Họ tên", 145, True),
            ("VaiTro", "Vai trò", 100, False),
            ("NgayThamGia", "Ngày tham gia", 115, False),
        ):
            self.members_tree.heading(col, text=title)
            self.members_tree.column(col, width=w, minwidth=80, stretch=stretch, anchor="w")
        mvsb = ttk.Scrollbar(mem_box, orient="vertical", command=self.members_tree.yview)
        self.members_tree.configure(yscrollcommand=mvsb.set)
        self.members_tree.pack(side="left", fill="both", expand=True)
        mvsb.pack(side="right", fill="y")

    def _build_leader_management_page(self, parent: ttk.Frame) -> None:
        top_bar = ttk.LabelFrame(parent, text="Nhóm đang quản lý", padding=8)
        top_bar.pack(fill="x", pady=(0, 8))

        ttk.Button(
            top_bar,
            text="← Danh sách nhóm",
            command=lambda: self.show_section("list"),
        ).grid(row=0, column=0, sticky="w", padx=(0, 12))

        ttk.Label(top_bar, text="Chọn nhóm:").grid(row=0, column=1, sticky="w")
        self.leader_group_var = tk.StringVar()
        self.leader_group_cb = ttk.Combobox(
            top_bar,
            textvariable=self.leader_group_var,
            state="readonly",
            width=40,
        )
        self.leader_group_cb.grid(row=0, column=2, sticky="ew", padx=8)
        self.leader_group_cb.bind("<<ComboboxSelected>>", self._on_pick_leader_group)

        ttk.Button(top_bar, text="Tải lại", command=self._reload_current_leader_group).grid(
            row=0, column=3, sticky="e"
        )

        self.leader_group_lbl = ttk.Label(
            top_bar,
            text="Chọn một nhóm học bạn làm Trưởng nhóm để duyệt đơn và quản lý thành viên.",
            foreground="#334155",
            wraplength=880,
            justify="left",
        )
        self.leader_group_lbl.grid(row=1, column=0, columnspan=4, sticky="w", pady=(8, 0))
        top_bar.columnconfigure(2, weight=1)

        body = ttk.PanedWindow(parent, orient="horizontal")
        body.pack(fill="both", expand=True)

        req_pane = ttk.Frame(body, padding=(0, 0, 6, 0))
        ctrl_pane = ttk.Frame(body, padding=(6, 0, 0, 0))
        body.add(req_pane, weight=3)
        body.add(ctrl_pane, weight=2)

        req_box = ttk.LabelFrame(req_pane, text="Đơn xin gia nhập chờ duyệt", padding=8)
        req_box.pack(fill="both", expand=True)

        req_btns = ttk.Frame(req_box)
        req_btns.pack(fill="x", pady=(0, 8))
        self.approve_btn = ttk.Button(
            req_btns,
            text="Chấp nhận gia nhập",
            command=lambda: self.review_selected_request("DaThamGia"),
        )
        self.approve_btn.pack(side="left")
        self.reject_btn = ttk.Button(
            req_btns,
            text="Từ chối",
            command=lambda: self.review_selected_request("TuChoi"),
        )
        self.reject_btn.pack(side="left", padx=(8, 0))

        req_wrap = ttk.Frame(req_box)
        req_wrap.pack(fill="both", expand=True)
        rcols = ("HoTen", "TenLop", "LoiNhan")
        self.requests_tree = ttk.Treeview(req_wrap, columns=rcols, show="headings", height=12)
        for col, title, w in (
            ("HoTen", "Ứng viên", 160),
            ("TenLop", "Lớp", 130),
            ("LoiNhan", "Lời nhắn", 230),
        ):
            self.requests_tree.heading(col, text=title)
            self.requests_tree.column(col, width=w, minwidth=90, anchor="w")

        rvsb = ttk.Scrollbar(req_wrap, orient="vertical", command=self.requests_tree.yview)
        self.requests_tree.configure(yscrollcommand=rvsb.set)
        self.requests_tree.pack(side="left", fill="both", expand=True)
        rvsb.pack(side="right", fill="y")

        self.req_context_menu = tk.Menu(self, tearoff=0)
        self.req_context_menu.add_command(
            label="Chấp nhận gia nhập",
            command=lambda: self.review_selected_request("DaThamGia"),
        )
        self.req_context_menu.add_command(
            label="Từ chối đơn",
            command=lambda: self.review_selected_request("TuChoi"),
        )
        self.requests_tree.bind("<Button-3>", self._on_right_click_request)
        self.requests_tree.bind("<Button-2>", self._on_right_click_request)
        self.requests_tree.bind("<Double-1>", self._on_double_click_request)

        cap_box = ttk.LabelFrame(ctrl_pane, text="Giới hạn sĩ số", padding=10)
        cap_box.pack(fill="x", pady=(0, 10))
        self.edit_cap_var = tk.IntVar(value=10)
        ttk.Label(cap_box, text="Sĩ số tối đa:").pack(side="left")
        ttk.Spinbox(cap_box, from_=2, to=200, textvariable=self.edit_cap_var, width=8).pack(side="left", padx=8)
        ttk.Button(cap_box, text="Cập nhật", command=self.update_capacity).pack(side="left")

        tr_box = ttk.LabelFrame(ctrl_pane, text="Quản lý thành viên, Bàn giao & Giải tán nhóm", padding=10)
        tr_box.pack(fill="x")
        ttk.Label(tr_box, text="Thành viên khác:").grid(row=0, column=0, sticky="w")
        self.successor_var = tk.StringVar()
        self.successor_cb = ttk.Combobox(tr_box, textvariable=self.successor_var, state="readonly", width=26)
        self.successor_cb.grid(row=0, column=1, sticky="ew", padx=(8, 0))
        tr_btns = ttk.Frame(tr_box)
        tr_btns.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(10, 0))
        ttk.Button(tr_btns, text="Bàn giao & Rời nhóm", command=self.transfer_and_leave).pack(side="left")
        ttk.Button(tr_btns, text="Xóa thành viên", command=self.remove_selected_member).pack(side="left", padx=(8, 0))
        ttk.Button(tr_box, text="Giải tán / Đóng nhóm", command=self.disband_current_group).grid(
            row=2, column=0, columnspan=2, sticky="w", pady=(8, 0)
        )
        tr_box.columnconfigure(1, weight=1)

    def _populate_create_combos(self) -> None:
        subj_labels = [f"{s['TenMonHoc']} ({s['KyHieuMonHoc']})" for s in self._subjects]
        comm_labels = [format_community_label(c) for c in self._communities]

        if self.create_subject_cb is not None and self.create_subject_cb.winfo_exists():
            self.create_subject_cb["values"] = subj_labels
            if subj_labels and self.create_subject_cb.current() < 0:
                self.create_subject_cb.current(0)

        if self.create_comm_cb is not None and self.create_comm_cb.winfo_exists():
            self.create_comm_cb["values"] = comm_labels
            if comm_labels and self.create_comm_cb.current() < 0:
                self.create_comm_cb.current(0)

    def open_create_group_dialog(self) -> tk.Toplevel:
        if self._create_dialog is not None and self._create_dialog.winfo_exists():
            self._create_dialog.lift()
            self._create_dialog.focus_force()
            return self._create_dialog

        dlg = tk.Toplevel(self)
        self._create_dialog = dlg
        dlg.title("Tạo nhóm học mới")
        dlg.resizable(False, False)
        try:
            dlg.transient(self.winfo_toplevel())
        except tk.TclError:
            pass

        frame = ttk.Frame(dlg, padding=14)
        frame.pack(fill="both", expand=True)

        ttk.Label(
            frame,
            text="Tạo nhóm học mới (bạn sẽ làm Trưởng nhóm)",
            font=("Segoe UI", 10, "bold"),
        ).grid(row=0, column=0, columnspan=4, sticky="w", pady=(0, 10))

        ttk.Label(frame, text="Tên nhóm (*):").grid(row=1, column=0, sticky="w", pady=4)
        name_entry = ttk.Entry(frame, textvariable=self.new_name_var, width=30)
        name_entry.grid(row=1, column=1, sticky="ew", padx=(6, 12), pady=4)

        ttk.Label(frame, text="Sĩ số tối đa:").grid(row=1, column=2, sticky="w", pady=4)
        ttk.Spinbox(frame, from_=2, to=200, textvariable=self.new_max_var, width=8).grid(row=1, column=3, sticky="w", pady=4)

        ttk.Label(frame, text="Môn học (*):").grid(row=2, column=0, sticky="w", pady=4)
        self.create_subject_cb = ttk.Combobox(frame, textvariable=self.new_subject_var, state="readonly", width=28)
        self.create_subject_cb.grid(row=2, column=1, sticky="ew", padx=(6, 12), pady=4)

        ttk.Label(frame, text="Cộng đồng (*):").grid(row=2, column=2, sticky="w", pady=4)
        self.create_comm_cb = ttk.Combobox(frame, textvariable=self.new_comm_var, state="readonly", width=26)
        self.create_comm_cb.grid(row=2, column=3, sticky="ew", pady=4)

        ttk.Label(frame, text="Mục tiêu học:").grid(row=3, column=0, sticky="w", pady=4)
        ttk.Entry(frame, textvariable=self.new_goal_var).grid(
            row=3, column=1, columnspan=3, sticky="ew", padx=(6, 0), pady=4
        )

        btn_bar = ttk.Frame(frame)
        btn_bar.grid(row=4, column=0, columnspan=4, sticky="e", pady=(12, 0))
        ttk.Button(btn_bar, text="Hủy", command=self._close_create_dialog).pack(side="left", padx=(0, 8))
        ttk.Button(btn_bar, text="Tạo nhóm", command=self.create_group).pack(side="left")

        frame.columnconfigure(1, weight=1)
        frame.columnconfigure(3, weight=1)

        self._populate_create_combos()
        if not self._subjects or not self._communities:
            self.load_meta()

        dlg.protocol("WM_DELETE_WINDOW", self._close_create_dialog)
        dlg.bind("<Escape>", lambda _e: self._close_create_dialog())
        name_entry.focus_set()
        return dlg

    def _close_create_dialog(self) -> None:
        if self._create_dialog is not None and self._create_dialog.winfo_exists():
            self._create_dialog.destroy()
        self._create_dialog = None
        self.create_subject_cb = None
        self.create_comm_cb = None

    def load_meta(self) -> None:
        base = self._server_url()

        def on_done(res):
            status, data = res
            if status != 200:
                self._set_status(format_tcp_error(status, data, base, "Không tải được danh mục nhóm học"), True)
                return
            self._subjects = data.get("subjects", [])
            self._communities = data.get("communities", [])

            subj_labels = [f"{s['TenMonHoc']} ({s['KyHieuMonHoc']})" for s in self._subjects]
            comm_labels = [format_community_label(c) for c in self._communities]

            self.filter_subject_cb["values"] = ["Tất cả", *subj_labels]
            self.filter_comm_cb["values"] = ["Tất cả", *comm_labels]
            self._populate_create_combos()

        run_async_tk(self, lambda: tcp_command(base, "M06", "META", retries=2), on_done)

    def _selected_id_from_combo(self, combo: ttk.Combobox, items: list[dict], key: str, has_all: bool = False) -> int | None:
        idx = combo.current()
        if has_all:
            idx -= 1
        if 0 <= idx < len(items):
            return int(items[idx][key])
        return None

    def _resolve_id_from_label(self, label: str, items: list[dict], key: str, formatter) -> int | None:
        for item in items:
            if formatter(item) == label:
                return int(item[key])
        return None

    @staticmethod
    def _is_led_group(row: dict) -> bool:
        return (
            row.get("VaiTroCuaToi") == "TruongNhom"
            and row.get("TrangThaiCuaToi") == "DaThamGia"
            and row.get("TrangThai") != "DaDong"
        )

    def _clear_leader_panel(self, message: str | None = None) -> None:
        if message is None:
            message = (
                "Tài khoản hiện tại chưa làm Trưởng nhóm của nhóm học nào."
                if self._token()
                else "Vui lòng đăng nhập để xem và quản lý các nhóm bạn làm Trưởng nhóm."
            )
        self.leader_group_cb["values"] = []
        self.leader_group_var.set("")
        self.leader_group_lbl.config(text=message)
        self.edit_cap_var.set(10)
        self._successor_items = []
        self.successor_cb["values"] = []
        self.successor_var.set("")
        for iid in self.requests_tree.get_children():
            self.requests_tree.delete(iid)

    def _sync_leader_group_selector(self) -> None:
        labels = [
            (
                f"{self._leader_groups_by_id[gid].get('TenNhom', '')} — "
                f"{self._leader_groups_by_id[gid].get('TenMonHoc', '')} "
                f"({self._leader_groups_by_id[gid].get('SoThanhVienHienTai', 0)}/"
                f"{self._leader_groups_by_id[gid].get('SoThanhVienToiDa', 0)})"
            )
            for gid in self._leader_group_ids
            if gid in self._leader_groups_by_id
        ]
        self.leader_group_cb["values"] = labels
        if self._selected_leader_group_id in self._leader_group_ids:
            idx = self._leader_group_ids.index(self._selected_leader_group_id)
            self.leader_group_cb.current(idx)
        elif self._leader_group_ids:
            self._selected_leader_group_id = self._leader_group_ids[0]
            self.leader_group_cb.current(0)
        else:
            self._selected_leader_group_id = None
            self.leader_group_var.set("")

    def _apply_leader_groups_list(self, items: list[dict]) -> bool:
        self._leader_groups_by_id.clear()
        self._leader_group_ids.clear()
        for row in items:
            if self._is_led_group(row):
                gid = int(row["MaNhomHoc"])
                self._leader_groups_by_id[gid] = row
                self._leader_group_ids.append(gid)

        if not self._leader_group_ids:
            self._selected_leader_group_id = None
            self._clear_leader_panel("Tài khoản hiện tại chưa làm Trưởng nhóm của nhóm học nào.")
            return False

        if self._selected_group_id in self._leader_group_ids and self._selected_leader_group_id is None:
            self._selected_leader_group_id = self._selected_group_id
        elif self._selected_leader_group_id not in self._leader_group_ids:
            self._selected_leader_group_id = self._leader_group_ids[0]

        self._sync_leader_group_selector()
        return True

    def load_leader_groups(self) -> None:
        tok = self._token()
        if not tok:
            self._leader_groups_by_id.clear()
            self._leader_group_ids.clear()
            self._selected_leader_group_id = None
            self._clear_leader_panel("Vui lòng đăng nhập để xem và quản lý các nhóm bạn làm Trưởng nhóm.")
            return

        base = self._server_url()

        def on_done(res):
            status, data = res
            if status != 200:
                if status == 401:
                    self._leader_groups_by_id.clear()
                    self._leader_group_ids.clear()
                    self._selected_leader_group_id = None
                    self._clear_leader_panel("Vui lòng đăng nhập để xem và quản lý các nhóm bạn làm Trưởng nhóm.")
                return

            if self._apply_leader_groups_list(data.get("items", [])) and self._selected_leader_group_id is not None:
                self._load_leader_group_detail(self._selected_leader_group_id)

        run_async_tk(
            self,
            lambda: tcp_command(
                base,
                "M06",
                "GROUP_SEARCH",
                {"only_mine": True, "limit": 100, "offset": 0},
                token=tok,
                retries=2,
            ),
            on_done,
        )

    def _on_pick_leader_group(self, _event=None) -> None:
        idx = self.leader_group_cb.current()
        if 0 <= idx < len(self._leader_group_ids):
            gid = self._leader_group_ids[idx]
            self._selected_leader_group_id = gid
            self._load_leader_group_detail(gid)

    def _reload_current_leader_group(self) -> None:
        if not self._token():
            self._set_status("Vui lòng đăng nhập để tải danh sách nhóm bạn làm Trưởng nhóm.", True)
            self._clear_leader_panel()
            return
        self.load_leader_groups()

    def search_groups(self) -> None:
        params: dict[str, object] = {"limit": 50, "offset": 0}
        if self.q_var.get().strip():
            params["q"] = self.q_var.get().strip()
        subj_id = self._selected_id_from_combo(self.filter_subject_cb, self._subjects, "MaMonHoc", has_all=True)
        if subj_id is not None:
            params["ma_mon_hoc"] = subj_id
        comm_id = self._selected_id_from_combo(self.filter_comm_cb, self._communities, "MaCongDong", has_all=True)
        if comm_id is not None:
            params["ma_cong_dong"] = comm_id
        status_code = code_from_label(GROUP_STATUS_LABELS, self.filter_status_var.get())
        if status_code:
            params["trang_thai"] = status_code
        if self.only_mine_var.get():
            params["only_mine"] = True

        tok = self._token()
        if self.only_mine_var.get() and not tok:
            self._set_status("Vui lòng đăng nhập để lọc 'Chỉ nhóm của tôi'.", True)
            return

        base = self._server_url()

        def on_done(res):
            status, data = res
            if status != 200:
                self._set_status(format_tcp_error(status, data, base, "Lỗi tìm nhóm"), True)
                return
            for iid in self.groups_tree.get_children():
                self.groups_tree.delete(iid)
            self._groups_by_id.clear()
            self._ordered_group_ids.clear()
            for row in data.get("items", []):
                gid = int(row["MaNhomHoc"])
                self._groups_by_id[gid] = row
                self._ordered_group_ids.append(gid)
                self.groups_tree.insert(
                    "",
                    "end",
                    iid=str(gid),
                    values=(
                        row.get("TenNhom") or "",
                        row.get("TenMonHoc") or "",
                        row.get("TenCongDong") or "",
                        f"{row.get('SoThanhVienHienTai', 0)}/{row.get('SoThanhVienToiDa', 0)}",
                        label_from_code(GROUP_STATUS_LABELS, row.get("TrangThai")),
                        row.get("TenTruongNhom") or "",
                    ),
                )
            self._sync_leader_group_selector()
            self._set_status(f"Đã tải {len(data.get('items', []))} / {data.get('total', 0)} nhóm học.", False)

        run_async_tk(self, lambda: tcp_command(base, "M06", "GROUP_SEARCH", params, token=tok, retries=2), on_done)

    def _on_select_group(self, _event=None) -> None:
        sel = self.groups_tree.selection()
        if not sel:
            return
        self.load_group_detail(int(sel[0]))

    def _populate_leader_panel(self, data: dict) -> None:
        g = data["group"]
        self.edit_cap_var.set(int(g.get("SoThanhVienToiDa", 10)))
        my_role = label_from_code(ROLE_LABELS, g.get("VaiTroCuaToi"), "-")
        self.leader_group_lbl.config(
            text=(
                f"Nhóm: {g['TenNhom']} | Trưởng nhóm: {g['TenTruongNhom']} | "
                f"Sĩ số: {g['SoThanhVienHienTai']}/{g['SoThanhVienToiDa']} | "
                f"Đơn chờ: {g.get('SoDonChoDuyet', 0)} | Vai trò của bạn: {my_role}"
            )
        )

        self._successor_items = [
            m for m in data.get("members", []) if int(m["MaNguoiDung"]) != int(g["MaTruongNhom"])
        ]
        succ_labels = [m["HoTen"] for m in self._successor_items]
        self.successor_cb["values"] = succ_labels
        if succ_labels:
            self.successor_cb.current(0)
        else:
            self.successor_var.set("")

        for iid in self.requests_tree.get_children():
            self.requests_tree.delete(iid)
        for req in data.get("pending_requests", []):
            uid = int(req["MaNguoiDung"])
            self.requests_tree.insert(
                "",
                "end",
                iid=str(uid),
                values=(req.get("HoTen") or "", req.get("TenLop") or "-", req.get("LoiNhan") or ""),
            )

    def _load_leader_group_detail(self, group_id: int) -> None:
        tok = self._token()
        addr = self._server_url()

        def on_done(res):
            status, data = res
            if status != 200:
                self._set_status(data.get("detail", "Không tải được chi tiết nhóm quản lý."), True)
                return
            g = data["group"]
            if self._is_led_group(g):
                self._leader_groups_by_id[group_id] = g
                self._populate_leader_panel(data)

        run_async_tk(
            self,
            lambda: tcp_command(addr, "M06", "GROUP_DETAIL", {"group_id": group_id}, token=tok, retries=2),
            on_done,
        )

    def load_group_detail(self, group_id: int) -> None:
        self._selected_group_id = group_id
        tok = self._token()
        addr = self._server_url()

        def on_done(res):
            if self._selected_group_id != group_id:
                return
            status, data = res
            if status != 200:
                self._set_status(data.get("detail", "Không tải được chi tiết nhóm."), True)
                return
            self._selected_detail = data
            g = data["group"]

            group_status_vi = label_from_code(GROUP_STATUS_LABELS, g.get("TrangThai"))
            raw_state = g.get("TrangThaiCuaToi")
            my_state = label_from_code(MEMBERSHIP_LABELS, raw_state, "Chưa tham gia")
            my_role = label_from_code(ROLE_LABELS, g.get("VaiTroCuaToi"), "-")
            summary = (
                f"Nhóm #{g['MaNhomHoc']}: {g['TenNhom']} ({group_status_vi})\n"
                f"Môn: {g['TenMonHoc']} | Cộng đồng: {g['TenCongDong']}\n"
                f"Trưởng nhóm: {g['TenTruongNhom']} | Sĩ số: {g['SoThanhVienHienTai']}/{g['SoThanhVienToiDa']} | "
                f"Đơn chờ: {g.get('SoDonChoDuyet', 0)}\n"
                f"Mục tiêu: {g.get('MucTieu') or 'Chưa cập nhật'}\n"
                f"Trạng thái của bạn: {my_state} (Vai trò: {my_role})"
            )
            self._selected_group_detail = g
            self.detail_lbl.config(text=summary)
            can_join = raw_state not in {"DaThamGia", "ChoDuyet"} and g.get("TrangThai") == "DangTuyen"
            can_leave = raw_state == "DaThamGia"
            self.join_btn.configure(state="normal" if can_join else "disabled")
            self.leave_btn.configure(state="normal" if can_leave else "disabled")
            if hasattr(self, "chat_group_btn"):
                self.chat_group_btn.configure(state="normal" if (can_leave and g.get("TrangThai") != "DaDong") else "disabled")

            for iid in self.members_tree.get_children():
                self.members_tree.delete(iid)
            for m in data.get("members", []):
                uid = int(m["MaNguoiDung"])
                self.members_tree.insert(
                    "",
                    "end",
                    iid=str(uid),
                    values=(
                        m.get("HoTen") or "",
                        label_from_code(ROLE_LABELS, m.get("VaiTro")),
                        format_short_dt(m.get("NgayThamGia")),
                    ),
                )

            if self._is_led_group(g):
                self._leader_groups_by_id[group_id] = g
                if group_id not in self._leader_group_ids:
                    self._leader_group_ids.insert(0, group_id)
                self._selected_leader_group_id = group_id
                self._sync_leader_group_selector()
                self._populate_leader_panel(data)

        run_async_tk(
            self,
            lambda: tcp_command(addr, "M06", "GROUP_DETAIL", {"group_id": group_id}, token=tok, retries=2),
            on_done,
        )

    def _open_selected_group_chat(self) -> None:
        if not self._selected_group_id:
            self._set_status("Chọn một nhóm học đã tham gia để mở chat.", True)
            return
        g = (self._selected_detail or {}).get("group") or self._groups_by_id.get(self._selected_group_id) or {}
        if callable(self._on_open_chat):
            self._on_open_chat("group", int(self._selected_group_id), g.get("TenNhom") or f"Nhóm #{self._selected_group_id}")

    def _report_selected_group(self) -> None:
        if not self._selected_group_id:
            self._set_status("Chọn một nhóm học trước khi báo cáo vi phạm.", True)
            return
        g = (self._selected_detail or {}).get("group") or self._groups_by_id.get(self._selected_group_id) or {}
        ReportViolationDialog(
            self,
            get_server_url=self._server_url,
            get_token=self._token,
            loai_noi_dung="NhomHoc",
            id_noi_dung=int(self._selected_group_id),
            target_label=f"Nhóm học #{self._selected_group_id}: {g.get('TenNhom', '')}",
            on_submitted=lambda msg: self._set_status(msg, False),
        )

    def _on_right_click_request(self, event) -> None:
        iid = self.requests_tree.identify_row(event.y)
        if not iid:
            return
        self.requests_tree.selection_set(iid)
        try:
            self.req_context_menu.tk_popup(event.x_root, event.y_root)
        finally:
            self.req_context_menu.grab_release()

    def _on_double_click_request(self, event) -> None:
        iid = self.requests_tree.identify_row(event.y)
        if not iid:
            return
        self.requests_tree.selection_set(iid)
        vals = self.requests_tree.item(iid, "values")
        applicant_name = vals[0] if vals else "ứng viên này"
        if messagebox.askyesno("Chấp nhận gia nhập", f"Chấp nhận cho '{applicant_name}' vào nhóm học này?"):
            self.review_selected_request("DaThamGia")

    def _parse_spinbox_int(self, var: tk.Variable, field_label: str) -> int | None:
        try:
            value = int(var.get())
        except (tk.TclError, ValueError):
            msg = f"{field_label} phải là số nguyên từ 2 đến 200."
            self._set_status(msg, True)
            messagebox.showwarning("Giá trị không hợp lệ", msg)
            return None
        if value < 2 or value > 200:
            msg = f"{field_label} phải từ 2 đến 200 thành viên."
            self._set_status(msg, True)
            messagebox.showwarning("Giá trị không hợp lệ", msg)
            return None
        return value

    def create_group(self) -> None:
        tok = self._token()
        if not tok:
            self._set_status("Bạn cần đăng nhập để tạo nhóm học.", True)
            messagebox.showwarning("Chưa đăng nhập", "Vui lòng đăng nhập trước khi tạo nhóm học.")
            return
        ten_nhom = self.new_name_var.get().strip()
        if not ten_nhom:
            self._set_status("Vui lòng nhập tên nhóm học.", True)
            messagebox.showwarning("Thiếu thông tin", "Vui lòng nhập Tên nhóm học.")
            return

        if self.create_subject_cb is not None and self.create_subject_cb.winfo_exists():
            subj_id = self._selected_id_from_combo(self.create_subject_cb, self._subjects, "MaMonHoc", has_all=False)
        else:
            subj_id = self._resolve_id_from_label(
                self.new_subject_var.get(),
                self._subjects,
                "MaMonHoc",
                lambda s: f"{s['TenMonHoc']} ({s['KyHieuMonHoc']})",
            )

        if self.create_comm_cb is not None and self.create_comm_cb.winfo_exists():
            comm_id = self._selected_id_from_combo(self.create_comm_cb, self._communities, "MaCongDong", has_all=False)
        else:
            comm_id = self._resolve_id_from_label(
                self.new_comm_var.get(),
                self._communities,
                "MaCongDong",
                format_community_label,
            )

        if subj_id is None or comm_id is None:
            self._set_status("Vui lòng chọn Môn học và Cộng đồng.", True)
            messagebox.showwarning("Thiếu thông tin", "Vui lòng chọn Môn học và Cộng đồng.")
            return

        max_members = self._parse_spinbox_int(self.new_max_var, "Sĩ số tối đa")
        if max_members is None:
            return

        payload = {
            "ma_mon_hoc": subj_id,
            "ma_cong_dong": comm_id,
            "ten_nhom": ten_nhom,
            "muc_tieu": self.new_goal_var.get().strip(),
            "so_thanh_vien_toi_da": max_members,
        }
        addr = self._server_url()

        def on_done(res):
            status, data = res
            if status in (200, 201):
                self._set_status(data.get("message", "Tạo nhóm thành công."), False)
                self.new_name_var.set("")
                self.new_goal_var.set("")
                self._close_create_dialog()
                self.show_section("list")
                self.search_groups()
                self.load_leader_groups()
                if data.get("group"):
                    self.load_group_detail(int(data["group"]["MaNhomHoc"]))
            else:
                msg = data.get("detail", f"Tạo nhóm thất bại (mã {status}).")
                self._set_status(msg, True)
                messagebox.showerror("Không thể tạo nhóm", msg)

        run_async_tk(self, lambda: tcp_command(addr, "M06", "GROUP_CREATE", payload, token=tok), on_done)

    def join_selected_group(self) -> None:
        if not self._selected_group_id:
            self._set_status("Chọn một nhóm học trước khi gửi đơn.", True)
            return
        tok = self._token()
        if not tok:
            self._set_status("Bạn cần đăng nhập để xin tham gia nhóm.", True)
            return
        gid = self._selected_group_id
        addr = self._server_url()
        payload = {"group_id": gid, "loi_nhan": self.join_msg_var.get().strip() or None}

        def on_done(res):
            status, data = res
            if status in (200, 201):
                self._set_status(data.get("message", "Đã gửi yêu cầu tham gia."), False)
                self.join_msg_var.set("")
                self.load_group_detail(gid)
                self.search_groups()
            else:
                msg = data.get("detail", f"Gửi đơn thất bại (mã {status}).")
                self._set_status(msg, True)
                messagebox.showwarning("Thông báo", msg)

        run_async_tk(self, lambda: tcp_command(addr, "M06", "GROUP_JOIN", payload, token=tok), on_done)

    def review_selected_request(self, decision: str) -> None:
        gid = self._selected_leader_group_id
        if not gid:
            self._set_status("Bạn chưa có nhóm nào đang làm Trưởng nhóm.", True)
            return
        sel = self.requests_tree.selection()
        if not sel:
            self._set_status("Chọn một đơn xin gia nhập trong danh sách chờ duyệt.", True)
            return
        tok = self._token()
        if not tok:
            self._set_status("Bạn cần đăng nhập bằng tài khoản Trưởng nhóm.", True)
            return
        uid = int(sel[0])
        addr = self._server_url()

        def on_done(res):
            status, data = res
            if status == 200:
                self._set_status(data.get("message", "Đã xử lý đơn."), False)
                self.load_leader_groups()
                self.search_groups()
                if self._selected_group_id == gid:
                    self.load_group_detail(gid)
            else:
                msg = data.get("detail", f"Không thể duyệt đơn (mã {status}).")
                self._set_status(msg, True)
                messagebox.showerror("Từ chối thao tác", msg)

        run_async_tk(
            self,
            lambda: tcp_command(
                addr,
                "M06",
                "GROUP_REVIEW_REQUEST",
                {"group_id": gid, "uid": uid, "trang_thai": decision},
                token=tok,
            ),
            on_done,
        )

    def update_capacity(self) -> None:
        gid = self._selected_leader_group_id
        if not gid:
            self._set_status("Bạn chưa có nhóm nào đang làm Trưởng nhóm.", True)
            return
        tok = self._token()
        if not tok:
            self._set_status("Bạn cần đăng nhập bằng tài khoản Trưởng nhóm.", True)
            return
        new_cap = self._parse_spinbox_int(self.edit_cap_var, "Sức chứa tối đa")
        if new_cap is None:
            return
        addr = self._server_url()
        payload = {"group_id": gid, "so_thanh_vien_toi_da": new_cap}

        def on_done(res):
            status, data = res
            if status == 200:
                self._set_status(data.get("message", "Đã cập nhật sức chứa."), False)
                self.load_leader_groups()
                self.search_groups()
                if self._selected_group_id == gid:
                    self.load_group_detail(gid)
            else:
                msg = data.get("detail", f"Cập nhật thất bại (mã {status}).")
                self._set_status(msg, True)
                messagebox.showerror("Không thể cập nhật", msg)

        run_async_tk(self, lambda: tcp_command(addr, "M06", "GROUP_UPDATE_CAPACITY", payload, token=tok), on_done)

    def leave_group_as_member(self) -> None:
        if not self._selected_group_id:
            self._set_status("Chọn một nhóm học trước.", True)
            return
        tok = self._token()
        if not tok:
            self._set_status("Bạn cần đăng nhập để rời nhóm.", True)
            return
        gid = self._selected_group_id
        detail = getattr(self, "_selected_group_detail", None) or {}
        is_leader = detail.get("VaiTroCuaToi") == "TruongNhom"
        cur_count = int(detail.get("SoThanhVienHienTai") or 1)
        if is_leader and cur_count > 1:
            if messagebox.askyesno(
                "Cần bàn giao Trưởng nhóm",
                "Bạn đang là Trưởng nhóm và nhóm còn thành viên khác.\n"
                "Bạn có muốn chuyển sang mục 'Quản lý nhóm' để chọn người kế nhiệm hoặc giải tán nhóm không?",
            ):
                self.show_section("leader")
            return
        confirm_msg = (
            "Bạn là thành viên duy nhất còn lại. Rời nhóm sẽ ĐÓNG NHÓM VĨNH VIỄN và từ chối mọi đơn chờ. Tiếp tục?"
            if is_leader and cur_count <= 1
            else "Bạn có chắc muốn rời khỏi nhóm học này?"
        )
        if not messagebox.askyesno("Xác nhận rời nhóm", confirm_msg):
            return
        addr = self._server_url()

        def on_done(res):
            status, data = res
            if status == 200:
                self._set_status(data.get("message", "Đã rời nhóm."), False)
                self.load_group_detail(gid)
                self.load_leader_groups()
                self.search_groups()
            else:
                msg = data.get("detail", f"Không thể rời nhóm (mã {status}).")
                self._set_status(msg, True)
                messagebox.showwarning("Lưu ý", msg)

        run_async_tk(self, lambda: tcp_command(addr, "M06", "GROUP_TRANSFER_LEAVE", {"group_id": gid}, token=tok), on_done)

    def remove_selected_member(self) -> None:
        gid = self._selected_leader_group_id
        tok = self._token()
        if not gid or not tok:
            self._set_status("Chọn nhóm bạn làm Trưởng nhóm trước.", True)
            return
        idx = self.successor_cb.current()
        if not (0 <= idx < len(self._successor_items)):
            self._set_status("Chọn một thành viên trong danh sách để mời ra khỏi nhóm.", True)
            return
        target = self._successor_items[idx]
        uid = int(target["MaNguoiDung"])
        if not messagebox.askyesno(
            "Xác nhận xóa thành viên",
            f"Bạn có chắc muốn mời '{target.get('HoTen', uid)}' ra khỏi nhóm học này?",
        ):
            return
        addr = self._server_url()

        def on_done(res):
            status, data = res
            if status == 200:
                self._set_status(data.get("message", "Đã xóa thành viên khỏi nhóm."), False)
                self._reload_current_leader_group()
                self.search_groups()
                if self._selected_group_id == gid:
                    self.load_group_detail(gid)
            else:
                msg = data.get("detail", f"Không thể xóa thành viên (mã {status}).")
                self._set_status(msg, True)
                messagebox.showerror("Không thể thực hiện", msg)

        run_async_tk(
            self,
            lambda: tcp_command(addr, "M06", "GROUP_REMOVE_MEMBER", {"group_id": gid, "member_id": uid}, token=tok),
            on_done,
        )

    def disband_current_group(self) -> None:
        gid = self._selected_leader_group_id
        tok = self._token()
        if not gid or not tok:
            self._set_status("Bạn chưa có nhóm nào đang làm Trưởng nhóm.", True)
            return
        if not messagebox.askyesno(
            "Xác nhận giải tán nhóm",
            f"Bạn có chắc muốn GIẢI TÁN và ĐÓNG VĨNH VIỄN nhóm học #{gid}?\nTất cả thành viên sẽ được thông báo và nhóm không thể mở lại.",
        ):
            return
        addr = self._server_url()

        def on_done(res):
            status, data = res
            if status == 200:
                self._set_status(data.get("message", "Đã giải tán nhóm học."), False)
                self._leader_groups_by_id.pop(gid, None)
                if gid in self._leader_group_ids:
                    self._leader_group_ids.remove(gid)
                if self._selected_leader_group_id == gid:
                    self._selected_leader_group_id = None
                self.load_leader_groups()
                self.search_groups()
                if self._selected_group_id == gid:
                    self.load_group_detail(gid)
            else:
                msg = data.get("detail", f"Không thể giải tán nhóm (mã {status}).")
                self._set_status(msg, True)
                messagebox.showerror("Không thể thực hiện", msg)

        run_async_tk(self, lambda: tcp_command(addr, "M06", "GROUP_DISBAND", {"group_id": gid}, token=tok), on_done)

    def transfer_and_leave(self) -> None:
        gid = self._selected_leader_group_id
        if not gid:
            self._set_status("Bạn chưa có nhóm nào đang làm Trưởng nhóm.", True)
            return
        tok = self._token()
        if not tok:
            self._set_status("Bạn cần đăng nhập.", True)
            return
        idx = self.successor_cb.current()
        new_leader_id = int(self._successor_items[idx]["MaNguoiDung"]) if 0 <= idx < len(self._successor_items) else None
        confirm_msg = (
            f"Bàn giao quyền Trưởng nhóm cho '{self._successor_items[idx]['HoTen']}' và rời nhóm?"
            if new_leader_id is not None
            else "Nhóm chỉ còn 1 mình bạn. Rời nhóm sẽ đóng nhóm lại. Tiếp tục?"
        )
        if not messagebox.askyesno("Xác nhận bàn giao & rời nhóm", confirm_msg):
            return

        addr = self._server_url()
        payload: dict[str, object] = {"group_id": gid}
        if new_leader_id is not None:
            payload["new_leader_id"] = new_leader_id

        def on_done(res):
            status, data = res
            if status == 200:
                self._set_status(data.get("message", "Đã bàn giao và rời nhóm."), False)
                self._leader_groups_by_id.pop(gid, None)
                if gid in self._leader_group_ids:
                    self._leader_group_ids.remove(gid)
                if self._selected_leader_group_id == gid:
                    self._selected_leader_group_id = None
                self.load_leader_groups()
                self.search_groups()
                if self._selected_group_id == gid:
                    self.load_group_detail(gid)
            else:
                msg = data.get("detail", f"Thao tác thất bại (mã {status}).")
                self._set_status(msg, True)
                messagebox.showerror("Không thể thực hiện", msg)

        run_async_tk(self, lambda: tcp_command(addr, "M06", "GROUP_TRANSFER_LEAVE", payload, token=tok), on_done)


if __name__ == "__main__":
    run_standalone_view(Module06View, "Nhóm học tập", "1120x690")
