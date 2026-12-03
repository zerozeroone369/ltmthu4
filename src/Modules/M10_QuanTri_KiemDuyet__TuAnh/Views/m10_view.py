"""Tkinter + CustomTkinter Desktop View cho M10: Trung tâm Quản trị & Kiểm duyệt (Admin Console) (Nguyễn Ngô Tú Anh)."""
from __future__ import annotations

import csv
import os
import tkinter as tk
from datetime import datetime
from tkinter import filedialog, messagebox, ttk

import customtkinter as ctk

from client_ui import PALETTE, UI_FONT, release_tk_variables, ui_font
from src.Modules.M02_CongDong_5Cap__Duy.Views.m02_view import Module02View
from src.Modules.M07_Campus__Bao.Views.m07_view import Module07View
from src.Shared.tcp_view_client import run_async_tk, tcp_command


_ROLE_VI = {"SinhVien": "Sinh viên", "QuanTriVien": "Quản trị viên"}
_USER_STATUS_VI = {"HoatDong": "Hoạt động", "BiKhoa": "Bị khóa"}
_REPORT_STATUS_VI = {"ChoDuyet": "Chờ duyệt", "DaXuLy": "Đã xử lý", "TuChoi": "Từ chối"}
_DECISION_VI = {
    "BacBo": "Bác bỏ",
    "AnNoiDung": "Ẩn nội dung",
    "XoaMem": "Xóa mềm",
    "KhoaTaiKhoan": "Khóa tài khoản",
}

_TAB_ORDER = (
    ("reports", "Kiểm duyệt Vi phạm"),
    ("users", "Quản lý Tài khoản"),
    ("m02", "Cây Cộng đồng"),
    ("m07", "Tin Campus"),
)
_LABEL_TO_TAB = {label: key for key, label in _TAB_ORDER}
_TAB_TO_LABEL = {key: label for key, label in _TAB_ORDER}


def export_users_to_csv(rows: list[dict], filepath: str) -> int:
    """Export M10 users table rows to UTF-8 BOM CSV (Excel-friendly Vietnamese)."""
    headers = ["ID", "Họ tên", "Email", "MSSV", "Lớp", "Vai trò", "Trạng thái"]
    with open(filepath, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(headers)
        for row in rows:
            writer.writerow(
                [
                    row.get("MaNguoiDung", ""),
                    row.get("HoTen") or "",
                    row.get("Email") or "",
                    row.get("MaSinhVien") or "",
                    row.get("TenLop") or "-",
                    _ROLE_VI.get(row.get("VaiTro") or "", row.get("VaiTro") or ""),
                    _USER_STATUS_VI.get(row.get("TrangThai") or "", row.get("TrangThai") or ""),
                ]
            )
    return len(rows)


def export_reports_to_csv(rows: list[dict], filepath: str) -> int:
    """Export M10 moderation reports to UTF-8 BOM CSV (Excel-friendly Vietnamese)."""
    headers = [
        "Mã báo cáo",
        "Loại nội dung",
        "ID nội dung",
        "Người báo cáo",
        "Chủ nội dung",
        "Lý do",
        "Chi tiết",
        "Trạng thái",
        "Quyết định",
        "Ghi chú xử lý",
        "Admin xử lý",
    ]
    with open(filepath, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(headers)
        for row in rows:
            writer.writerow(
                [
                    row.get("MaBaoCao", ""),
                    row.get("LoaiNoiDung") or "",
                    row.get("IdNoiDung") or "",
                    row.get("TenNguoiBaoCao") or "",
                    row.get("TenChuNoiDung") or "",
                    row.get("LyDo") or "",
                    row.get("ChiTiet") or "",
                    _REPORT_STATUS_VI.get(row.get("TrangThai") or "", row.get("TrangThai") or ""),
                    _DECISION_VI.get(row.get("QuyetDinh") or "", row.get("QuyetDinh") or "-"),
                    row.get("GhiChuXuLy") or "",
                    row.get("TenAdminXuLy") or "",
                ]
            )
    return len(rows)


class _NotebookProxy:
    """Compatibility wrapper mimicking ttk.Notebook.tabs()/select() for automated tests."""

    def __init__(self, view: "Module10View"):
        self._view = view

    def tabs(self) -> tuple[str, ...]:
        return (
            str(self._view.users_tab),
            str(self._view.reports_tab),
            str(self._view.m02_tab),
            str(self._view.m07_tab),
        )

    def select(self, tab_id=None):
        if tab_id is None:
            return self._view._active_tab
        mapping = {
            self._view.users_tab: "users",
            str(self._view.users_tab): "users",
            self._view.reports_tab: "reports",
            str(self._view.reports_tab): "reports",
            self._view.m02_tab: "m02",
            str(self._view.m02_tab): "m02",
            self._view.m07_tab: "m07",
            str(self._view.m07_tab): "m07",
        }
        key = mapping.get(tab_id, tab_id)
        if key in _TAB_TO_LABEL:
            self._view.select_tab(key)
        return self._view._active_tab


class Module10View(ttk.Frame):
    """Màn hình Desktop cho M10: Admin Operations Console với KPI Cards, Kiểm duyệt & Quản trị Tài khoản."""

    def __init__(
        self,
        parent,
        server_url: str = "127.0.0.1:9000",
        auth_token: str = "",
        get_token=None,
        get_server_url=None,
        embedded_shell: bool = False,
    ):
        super().__init__(parent)
        self.server_url = server_url or "127.0.0.1:9000"
        self.auth_token = auth_token
        self._get_token_cb = get_token
        self._get_server_url_cb = get_server_url
        self._embedded_shell = embedded_shell
        self._users_by_id: dict[int, dict] = {}
        self._reports_by_id: dict[int, dict] = {}
        self._m02_view: Module02View | None = None
        self._m07_view: Module07View | None = None
        self._mod_btns: dict[str, ctk.CTkButton] = {}
        self._active_tab: str = "reports"

        self._build_layout()

    def destroy(self) -> None:
        release_tk_variables(self)
        super().destroy()

    def _server_url(self) -> str:
        if self._get_server_url_cb:
            return self._get_server_url_cb().rstrip("/")
        return self.server_url.strip().rstrip("/")

    def _token(self) -> str:
        if self._get_token_cb:
            return self._get_token_cb()
        return self.auth_token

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

    def _run_async(self, fn, on_done) -> None:
        run_async_tk(self, fn, on_done)

    def refresh_all(self) -> None:
        if self._token():
            self.load_users()
            self.load_reports()
            for embedded in (self._m02_view, self._m07_view):
                if embedded is not None and hasattr(embedded, "on_session_changed"):
                    embedded.on_session_changed()

    def _set_report_detail_text(self, text: str) -> None:
        if hasattr(self, "report_detail_txt"):
            self.report_detail_txt.config(state="normal")
            self.report_detail_txt.delete("1.0", tk.END)
            self.report_detail_txt.insert("1.0", text)
            self.report_detail_txt.config(state="disabled")
        if hasattr(self, "report_detail_lbl"):
            self.report_detail_lbl.config(text=text)

    def _set_mod_buttons_state(self, *, enabled: bool, allow_content_action: bool = True) -> None:
        for key, btn in self._mod_btns.items():
            if not enabled:
                btn.configure(state="disabled")
            elif key in {"AnNoiDung", "XoaMem"} and not allow_content_action:
                btn.configure(state="disabled")
            else:
                btn.configure(state="normal")

    def _update_kpi_cards(
        self,
        *,
        total_users: int | str | None = None,
        active_admins: int | str | None = None,
        locked_users: int | str | None = None,
        pending_reports: int | str | None = None,
    ) -> None:
        try:
            if not self.winfo_exists():
                return
            if total_users is not None:
                self.kpi_total_val.configure(text=str(total_users))
            if active_admins is not None:
                self.kpi_admin_val.configure(text=str(active_admins))
            if locked_users is not None:
                n_locked = int(locked_users) if str(locked_users).isdigit() else 0
                self.kpi_locked_val.configure(
                    text=str(locked_users),
                    text_color=PALETTE["warning"] if n_locked > 0 else PALETTE["text_main"],
                )
            if pending_reports is not None:
                n_pend = int(pending_reports) if str(pending_reports).isdigit() else 0
                self.kpi_pending_val.configure(
                    text=str(pending_reports),
                    text_color=PALETTE["rose"] if n_pend > 0 else PALETTE["success"],
                )
        except tk.TclError:
            pass

    def on_session_changed(self) -> None:
        """Refresh admin dashboard and embedded M02/M07 views when auth session changes."""
        if self._token():
            self.load_users()
            self.load_reports()
        else:
            for iid in self.users_tree.get_children():
                self.users_tree.delete(iid)
            self._users_by_id.clear()
            for iid in self.reports_tree.get_children():
                self.reports_tree.delete(iid)
            self._reports_by_id.clear()
            self._update_kpi_cards(total_users="--", active_admins="--", locked_users="--", pending_reports="--")
            self.user_stats_lbl.configure(text="Thống kê: --")
            self.report_stats_lbl.configure(text="Thống kê đơn báo cáo: --")
            self._set_report_detail_text("Chọn một đơn báo cáo phía trên để xem chi tiết và nội dung gốc bị báo cáo.")
            self._set_mod_buttons_state(enabled=False)
            self.r_note.set("")
            self._set_status("Sẵn sàng quản trị khi đăng nhập bằng tài khoản QuanTriVien.", False)

        for embedded in (self._m02_view, self._m07_view):
            if embedded is not None and hasattr(embedded, "on_session_changed"):
                embedded.on_session_changed()

    def _build_layout(self) -> None:
        root_bg = ctk.CTkFrame(self, fg_color=PALETTE["bg_canvas"], corner_radius=0)
        root_bg.pack(fill="both", expand=True)

        # Top KPI Metrics Strip
        kpi_wrap = ctk.CTkFrame(root_bg, fg_color="transparent")
        kpi_wrap.pack(fill="x", padx=20, pady=(14, 10))
        for col in range(4):
            kpi_wrap.grid_columnconfigure(col, weight=1, uniform="m10_kpi")

        self.kpi_total_val = self._create_kpi_card(kpi_wrap, 0, "TỔNG TÀI KHOẢN", "--", "Sinh viên & Quản trị viên", PALETTE["text_main"])
        self.kpi_admin_val = self._create_kpi_card(kpi_wrap, 1, "QUẢN TRỊ VIÊN", "--", "Đang hoạt động", PALETTE["admin_accent"])
        self.kpi_locked_val = self._create_kpi_card(kpi_wrap, 2, "TÀI KHOẢN BỊ KHÓA", "--", "Đang tạm đình chỉ", PALETTE["warning"])
        self.kpi_pending_val = self._create_kpi_card(kpi_wrap, 3, "BÁO CÁO CHỜ DUYỆT", "--", "Cần Admin xem xét", PALETTE["rose"])

        # Sub-navigation bar: CTkSegmentedButton + Status + Refresh
        bar = ctk.CTkFrame(root_bg, fg_color="#FFFFFF", corner_radius=0)
        bar.pack(fill="x")
        ctk.CTkFrame(bar, fg_color=PALETTE["border"], height=1, corner_radius=0).pack(fill="x")
        bar_in = ctk.CTkFrame(bar, fg_color="transparent")
        bar_in.pack(fill="x", padx=20, pady=10)

        self.tab_segment = ctk.CTkSegmentedButton(
            bar_in,
            values=[lbl for _, lbl in _TAB_ORDER],
            command=self._on_segment_selected,
            fg_color=PALETTE["bg_subtle"],
            selected_color=PALETTE["admin"],
            selected_hover_color=PALETTE["admin_hover"],
            unselected_color=PALETTE["bg_subtle"],
            unselected_hover_color=PALETTE["bg_hover"],
            text_color=PALETTE["text_main"],
            corner_radius=9,
            height=34,
            font=ui_font(12, "bold"),
        )
        self.tab_segment.pack(side="left")
        self._style_segment_contrast()

        ctk.CTkButton(
            bar_in,
            text="Làm mới",
            command=self.refresh_all,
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
            text="Sẵn sàng quản trị khi đăng nhập bằng tài khoản QuanTriVien.",
            font=ui_font(11),
            text_color=PALETTE["text_muted"],
            anchor="e",
        )
        self.status_lbl.pack(side="right", padx=(12, 12))
        ctk.CTkFrame(bar, fg_color=PALETTE["border"], height=1, corner_radius=0).pack(fill="x")

        # Main Stage holding the 4 Admin panels
        self.stage = ctk.CTkFrame(root_bg, fg_color=PALETTE["bg_canvas"], corner_radius=0)
        self.stage.pack(fill="both", expand=True)

        self.users_tab = ctk.CTkFrame(self.stage, fg_color=PALETTE["bg_canvas"], corner_radius=0)
        self.reports_tab = ctk.CTkFrame(self.stage, fg_color=PALETTE["bg_canvas"], corner_radius=0)
        self.m02_tab = ttk.Frame(self.stage, padding=12)
        self.m07_tab = ttk.Frame(self.stage, padding=12)

        self._tab_widgets = {
            "users": self.users_tab,
            "reports": self.reports_tab,
            "m02": self.m02_tab,
            "m07": self.m07_tab,
        }
        self.nb = _NotebookProxy(self)

        self._build_users_tab()
        self._build_reports_tab()
        self._embed_m02_m07()
        self.select_tab("reports")

    def _style_segment_contrast(self) -> None:
        # Keep high contrast across both selected and unselected buttons in CTkSegmentedButton
        self.tab_segment.configure(
            fg_color=PALETTE["admin"],
            selected_color=PALETTE["admin_accent"],
            selected_hover_color=PALETTE["admin_accent_hover"],
            unselected_color=PALETTE["admin"],
            unselected_hover_color=PALETTE["admin_hover"],
            text_color="#F8FAFC",
        )

    def _create_kpi_card(self, parent, col: int, title: str, value: str, subtitle: str, accent: str) -> ctk.CTkLabel:
        card = ctk.CTkFrame(
            parent,
            fg_color="#FFFFFF",
            corner_radius=12,
            border_width=1,
            border_color=PALETTE["border"],
        )
        padx = (0, 6) if col == 0 else ((6, 0) if col == 3 else (6, 6))
        card.grid(row=0, column=col, sticky="ew", padx=padx)

        inner = ctk.CTkFrame(card, fg_color="transparent")
        inner.pack(fill="x", padx=14, pady=12)
        ctk.CTkLabel(
            inner,
            text=title,
            font=ui_font(10, "bold"),
            text_color=PALETTE["text_light"],
            anchor="w",
        ).pack(anchor="w")
        val_lbl = ctk.CTkLabel(
            inner,
            text=value,
            font=ui_font(22, "bold"),
            text_color=accent,
            anchor="w",
        )
        val_lbl.pack(anchor="w", pady=(3, 1))
        ctk.CTkLabel(
            inner,
            text=subtitle,
            font=ui_font(11),
            text_color=PALETTE["text_muted"],
            anchor="w",
        ).pack(anchor="w")
        return val_lbl

    def _on_segment_selected(self, label: str) -> None:
        key = _LABEL_TO_TAB.get(label, "reports")
        self.select_tab(key)

    def select_tab(self, tab_key: str) -> None:
        if tab_key not in self._tab_widgets:
            return
        self._active_tab = tab_key
        for k, widget in self._tab_widgets.items():
            if k == tab_key:
                widget.pack(fill="both", expand=True)
            else:
                widget.pack_forget()
        lbl = _TAB_TO_LABEL.get(tab_key)
        if lbl:
            try:
                self.tab_segment.set(lbl)
            except Exception:
                pass

    def _build_users_tab(self) -> None:
        wrap = ctk.CTkFrame(self.users_tab, fg_color="transparent")
        wrap.pack(fill="both", expand=True, padx=20, pady=14)

        # Filter card
        flt_card = ctk.CTkFrame(
            wrap,
            fg_color="#FFFFFF",
            corner_radius=12,
            border_width=1,
            border_color=PALETTE["border"],
        )
        flt_card.pack(fill="x", pady=(0, 10))
        flt = ctk.CTkFrame(flt_card, fg_color="transparent")
        flt.pack(fill="x", padx=14, pady=10)

        self.u_search = tk.StringVar()
        self.u_role = tk.StringVar(value="Tất cả")
        self.u_status = tk.StringVar(value="Tất cả")

        ctk.CTkLabel(flt, text="Tìm kiếm:", font=ui_font(12, "bold"), text_color=PALETTE["text_muted"]).pack(side="left")
        u_ent = ctk.CTkEntry(
            flt,
            textvariable=self.u_search,
            width=210,
            height=32,
            corner_radius=8,
            fg_color=PALETTE["bg_subtle"],
            border_color=PALETTE["border"],
            text_color=PALETTE["text_main"],
            font=ui_font(12),
        )
        u_ent.pack(side="left", padx=(6, 14))
        u_ent.bind("<Return>", lambda _e: self.load_users())

        ctk.CTkLabel(flt, text="Vai trò:", font=ui_font(12, "bold"), text_color=PALETTE["text_muted"]).pack(side="left")
        ttk.Combobox(
            flt,
            textvariable=self.u_role,
            values=["Tất cả", "SinhVien", "QuanTriVien"],
            state="readonly",
            width=12,
        ).pack(side="left", padx=(6, 14))

        ctk.CTkLabel(flt, text="Trạng thái:", font=ui_font(12, "bold"), text_color=PALETTE["text_muted"]).pack(side="left")
        ttk.Combobox(
            flt,
            textvariable=self.u_status,
            values=["Tất cả", "HoatDong", "BiKhoa"],
            state="readonly",
            width=11,
        ).pack(side="left", padx=(6, 14))

        ctk.CTkButton(
            flt,
            text="Lọc / Tải lại",
            command=self.load_users,
            fg_color=PALETTE["admin"],
            hover_color=PALETTE["admin_hover"],
            text_color="#FFFFFF",
            font=ui_font(12, "bold"),
            corner_radius=8,
            height=32,
            width=96,
        ).pack(side="left")

        self.user_stats_lbl = ctk.CTkLabel(
            flt,
            text="Thống kê: --",
            font=ui_font(11, "bold"),
            text_color=PALETTE["admin_accent"],
        )
        self.user_stats_lbl.pack(side="right")

        # Table card
        tbl_card = ctk.CTkFrame(
            wrap,
            fg_color="#FFFFFF",
            corner_radius=12,
            border_width=1,
            border_color=PALETTE["border"],
        )
        tbl_card.pack(fill="both", expand=True)

        tree_wrap = ttk.Frame(tbl_card, padding=8)
        tree_wrap.pack(fill="both", expand=True)

        cols = ("MaNguoiDung", "HoTen", "Email", "MaSinhVien", "TenLop", "VaiTro", "TrangThai")
        self.users_tree = ttk.Treeview(tree_wrap, columns=cols, show="headings", height=11)
        headers = {
            "MaNguoiDung": ("ID", 52),
            "HoTen": ("Họ tên", 170),
            "Email": ("Email", 210),
            "MaSinhVien": ("MSSV", 100),
            "TenLop": ("Lớp", 130),
            "VaiTro": ("Vai trò", 110),
            "TrangThai": ("Trạng thái", 100),
        }
        for col, (text, width) in headers.items():
            self.users_tree.heading(col, text=text)
            self.users_tree.column(col, width=width, anchor="w")

        vsb = ttk.Scrollbar(tree_wrap, orient="vertical", command=self.users_tree.yview)
        self.users_tree.configure(yscrollcommand=vsb.set)
        self.users_tree.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")

        # Semantic Actions bar
        actions = ctk.CTkFrame(wrap, fg_color="transparent")
        actions.pack(fill="x", pady=(10, 0))

        ctk.CTkButton(
            actions,
            text="Khóa tài khoản",
            command=lambda: self._update_selected_user_lock("BiKhoa"),
            fg_color=PALETTE["danger"],
            hover_color="#B91C1C",
            text_color="#FFFFFF",
            font=ui_font(12, "bold"),
            corner_radius=8,
            height=34,
            width=124,
        ).pack(side="left")
        ctk.CTkButton(
            actions,
            text="Mở khóa tài khoản",
            command=lambda: self._update_selected_user_lock("HoatDong"),
            fg_color=PALETTE["success"],
            hover_color="#166534",
            text_color="#FFFFFF",
            font=ui_font(12, "bold"),
            corner_radius=8,
            height=34,
            width=136,
        ).pack(side="left", padx=(8, 20))
        ctk.CTkButton(
            actions,
            text="Cấp quyền Admin",
            command=lambda: self._update_selected_user_role("QuanTriVien"),
            fg_color=PALETTE["admin"],
            hover_color=PALETTE["admin_hover"],
            text_color="#FFFFFF",
            font=ui_font(12, "bold"),
            corner_radius=8,
            height=34,
            width=136,
        ).pack(side="left", padx=(0, 8))
        ctk.CTkButton(
            actions,
            text="Chuyển về Sinh viên",
            command=lambda: self._update_selected_user_role("SinhVien"),
            fg_color="#FFFFFF",
            hover_color=PALETTE["bg_hover"],
            text_color=PALETTE["text_main"],
            border_width=1,
            border_color=PALETTE["border"],
            font=ui_font(12),
            corner_radius=8,
            height=34,
            width=144,
        ).pack(side="left")

        ctk.CTkButton(
            actions,
            text="Xuất CSV",
            command=self.export_users_csv,
            fg_color="#FFFFFF",
            hover_color=PALETTE["bg_hover"],
            text_color=PALETTE["admin"],
            border_width=1,
            border_color=PALETTE["border_strong"],
            font=ui_font(12, "bold"),
            corner_radius=8,
            height=34,
            width=96,
        ).pack(side="right")

    def _build_reports_tab(self) -> None:
        wrap = ctk.CTkFrame(self.reports_tab, fg_color="transparent")
        wrap.pack(fill="both", expand=True, padx=20, pady=14)

        flt_card = ctk.CTkFrame(
            wrap,
            fg_color="#FFFFFF",
            corner_radius=12,
            border_width=1,
            border_color=PALETTE["border"],
        )
        flt_card.pack(fill="x", pady=(0, 10))
        flt = ctk.CTkFrame(flt_card, fg_color="transparent")
        flt.pack(fill="x", padx=14, pady=10)

        self.r_status = tk.StringVar(value="Tất cả")
        self.r_type = tk.StringVar(value="Tất cả")

        ctk.CTkLabel(flt, text="Trạng thái:", font=ui_font(12, "bold"), text_color=PALETTE["text_muted"]).pack(side="left")
        ttk.Combobox(
            flt,
            textvariable=self.r_status,
            values=["Tất cả", "ChoDuyet", "DaXuLy", "TuChoi"],
            state="readonly",
            width=12,
        ).pack(side="left", padx=(6, 14))

        ctk.CTkLabel(flt, text="Loại nội dung:", font=ui_font(12, "bold"), text_color=PALETTE["text_muted"]).pack(side="left")
        ttk.Combobox(
            flt,
            textvariable=self.r_type,
            values=["Tất cả", "BaiViet", "BinhLuan", "TaiLieu", "CauHoi", "CauTraLoi", "TinTruong", "NhomHoc", "NguoiDung"],
            state="readonly",
            width=13,
        ).pack(side="left", padx=(6, 14))

        ctk.CTkButton(
            flt,
            text="Tải danh sách báo cáo",
            command=self.load_reports,
            fg_color=PALETTE["admin"],
            hover_color=PALETTE["admin_hover"],
            text_color="#FFFFFF",
            font=ui_font(12, "bold"),
            corner_radius=8,
            height=32,
            width=154,
        ).pack(side="left")

        self.report_stats_lbl = ctk.CTkLabel(
            flt,
            text="Thống kê đơn báo cáo: --",
            font=ui_font(11, "bold"),
            text_color=PALETTE["admin_accent"],
        )
        self.report_stats_lbl.pack(side="right")

        tbl_card = ctk.CTkFrame(
            wrap,
            fg_color="#FFFFFF",
            corner_radius=12,
            border_width=1,
            border_color=PALETTE["border"],
        )
        tbl_card.pack(fill="both", expand=True)

        tree_wrap = ttk.Frame(tbl_card, padding=8)
        tree_wrap.pack(fill="both", expand=True)

        cols = ("MaBaoCao", "LoaiNoiDung", "IdNoiDung", "TenNguoiBaoCao", "LyDo", "TrangThai", "QuyetDinh")
        self.reports_tree = ttk.Treeview(tree_wrap, columns=cols, show="headings", height=7)
        headers = {
            "MaBaoCao": ("ID", 52),
            "LoaiNoiDung": ("Loại", 95),
            "IdNoiDung": ("ID Nội dung", 88),
            "TenNguoiBaoCao": ("Người báo cáo", 150),
            "LyDo": ("Lý do", 210),
            "TrangThai": ("Trạng thái", 95),
            "QuyetDinh": ("Quyết định", 115),
        }
        for col, (text, width) in headers.items():
            self.reports_tree.heading(col, text=text)
            self.reports_tree.column(col, width=width, anchor="w")

        vsb = ttk.Scrollbar(tree_wrap, orient="vertical", command=self.reports_tree.yview)
        self.reports_tree.configure(yscrollcommand=vsb.set)
        self.reports_tree.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")
        self.reports_tree.bind("<<TreeviewSelect>>", self._on_select_report)

        # Detail & Moderation Decision Card
        detail_card = ctk.CTkFrame(
            wrap,
            fg_color="#FFFFFF",
            corner_radius=12,
            border_width=1,
            border_color=PALETTE["border"],
        )
        detail_card.pack(fill="x", pady=(10, 0))
        d_in = ctk.CTkFrame(detail_card, fg_color="transparent")
        d_in.pack(fill="x", padx=14, pady=12)

        ctk.CTkLabel(
            d_in,
            text="Chi tiết & Nội dung gốc bị báo cáo",
            font=ui_font(12, "bold"),
            text_color=PALETTE["text_main"],
        ).pack(anchor="w", pady=(0, 6))

        self.report_detail_lbl = ttk.Label(d_in, text="")  # compatibility ref
        det_wrap = ttk.Frame(d_in)
        det_wrap.pack(fill="x", pady=(0, 8))
        self.report_detail_txt = tk.Text(
            det_wrap,
            height=4,
            wrap="word",
            relief="flat",
            bg=PALETTE["bg_subtle"],
            fg=PALETTE["text_main"],
            font=(UI_FONT, 10),
            padx=10,
            pady=8,
            highlightthickness=1,
            highlightbackground=PALETTE["border"],
            state="disabled",
        )
        det_sb = ttk.Scrollbar(det_wrap, orient="vertical", command=self.report_detail_txt.yview)
        self.report_detail_txt.configure(yscrollcommand=det_sb.set)
        self.report_detail_txt.pack(side="left", fill="x", expand=True)
        det_sb.pack(side="right", fill="y")
        self._set_report_detail_text("Chọn một đơn báo cáo phía trên để xem chi tiết và nội dung gốc bị báo cáo.")

        note_row = ctk.CTkFrame(d_in, fg_color="transparent")
        note_row.pack(fill="x", pady=(0, 10))
        ctk.CTkLabel(note_row, text="Ghi chú xử lý:", font=ui_font(12, "bold"), text_color=PALETTE["text_muted"]).pack(side="left")
        self.r_note = tk.StringVar()
        ctk.CTkEntry(
            note_row,
            textvariable=self.r_note,
            height=34,
            corner_radius=8,
            fg_color=PALETTE["bg_subtle"],
            border_color=PALETTE["border"],
            text_color=PALETTE["text_main"],
            font=ui_font(12),
        ).pack(side="left", fill="x", expand=True, padx=(8, 0))

        btn_row = ctk.CTkFrame(d_in, fg_color="transparent")
        btn_row.pack(fill="x")
        specs = (
            ("BacBo", "Bác bỏ", PALETTE["bg_subtle"], PALETTE["bg_hover"], PALETTE["text_main"], PALETTE["border"]),
            ("AnNoiDung", "Ẩn nội dung", "#FEF3C7", "#FDE68A", "#92400E", "#FCD34D"),
            ("XoaMem", "Xóa mềm", "#FFEDD5", "#FED7AA", "#9A3412", "#FDBA74"),
            ("KhoaTaiKhoan", "Khóa tài khoản vi phạm", PALETTE["danger"], "#B91C1C", "#FFFFFF", None),
        )
        for idx, (code, lbl, bg, hbg, fg, bdr) in enumerate(specs):
            b = ctk.CTkButton(
                btn_row,
                text=lbl,
                command=lambda qd=code: self._moderate_selected_report(qd),
                fg_color=bg,
                hover_color=hbg,
                text_color=fg,
                border_width=1 if bdr else 0,
                border_color=bdr or bg,
                font=ui_font(12, "bold"),
                corner_radius=8,
                height=34,
            )
            b.pack(side="left", padx=(0 if idx == 0 else 8, 0))
            self._mod_btns[code] = b
        self._set_mod_buttons_state(enabled=False)

        ctk.CTkButton(
            btn_row,
            text="Xuất CSV",
            command=self.export_reports_csv,
            fg_color="#FFFFFF",
            hover_color=PALETTE["bg_hover"],
            text_color=PALETTE["admin"],
            border_width=1,
            border_color=PALETTE["border_strong"],
            font=ui_font(12, "bold"),
            corner_radius=8,
            height=34,
            width=96,
        ).pack(side="right")

    def _embed_m02_m07(self) -> None:
        try:
            self._m02_view = Module02View(
                self.m02_tab,
                server_url=self._server_url(),
                get_token=self._token,
                get_server_url=self._server_url,
                embedded_shell=True,
                get_current_user=lambda: {"VaiTro": "QuanTriVien"} if self._token() else None,
            )
            self._m02_view.pack(fill="both", expand=True)
        except (tk.TclError, RuntimeError) as exc:
            ttk.Label(self.m02_tab, text=f"Không thể nhúng Module02View: {exc}", foreground="#dc2626").pack(anchor="w")

        try:
            self._m07_view = Module07View(
                self.m07_tab,
                server_url=self._server_url(),
                get_token=self._token,
                get_server_url=self._server_url,
                embedded_shell=True,
            )
            self._m07_view.pack(fill="both", expand=True)
        except (tk.TclError, RuntimeError) as exc:
            ttk.Label(self.m07_tab, text=f"Không thể nhúng Module07View: {exc}", foreground="#dc2626").pack(anchor="w")

    def load_users(self) -> None:
        tok = self._token()
        if not tok:
            self._set_status("Cần đăng nhập tài khoản QuanTriVien để tải danh sách tài khoản.", True)
            return

        params: dict[str, str] = {}
        if self.u_search.get().strip():
            params["search"] = self.u_search.get().strip()
        if self.u_role.get() != "Tất cả":
            params["vai_tro"] = self.u_role.get()
        if self.u_status.get() != "Tất cả":
            params["trang_thai"] = self.u_status.get()
        addr = self._server_url()

        def on_done(res):
            status, data = res
            if status != 200:
                self._set_status(data.get("detail", f"Không tải được tài khoản (mã {status})."), True)
                return
            for iid in self.users_tree.get_children():
                self.users_tree.delete(iid)
            self._users_by_id.clear()
            for row in data.get("items", []):
                uid = int(row["MaNguoiDung"])
                self._users_by_id[uid] = row
                self.users_tree.insert(
                    "",
                    "end",
                    iid=str(uid),
                    values=(
                        uid,
                        row.get("HoTen") or "",
                        row.get("Email") or "",
                        row.get("MaSinhVien") or "",
                        row.get("TenLop") or "-",
                        _ROLE_VI.get(row.get("VaiTro") or "", row.get("VaiTro") or ""),
                        _USER_STATUS_VI.get(row.get("TrangThai") or "", row.get("TrangThai") or ""),
                    ),
                )
            st = data.get("stats") or {}
            self._update_kpi_cards(
                total_users=st.get("total_users", 0),
                active_admins=st.get("active_admins", 0),
                locked_users=st.get("locked_users", 0),
            )
            self.user_stats_lbl.configure(
                text=f"Tổng: {st.get('total_users', 0)} · Admin: {st.get('active_admins', 0)} · Khóa: {st.get('locked_users', 0)}"
            )
            self._set_status(f"Đã tải {len(data.get('items', []))} tài khoản.", False)

        self._run_async(lambda: tcp_command(addr, "M10", "ADMIN_USERS_LIST", params, token=tok, retries=2), on_done)

    def _update_selected_user_lock(self, trang_thai: str) -> None:
        sel = self.users_tree.selection()
        if not sel:
            self._set_status("Vui lòng chọn một tài khoản trong bảng.", True)
            return
        uid = int(sel[0])
        user = self._users_by_id.get(uid, {})
        action_txt = "khóa" if trang_thai == "BiKhoa" else "mở khóa"
        if not messagebox.askyesno("Xác nhận", f"Bạn có chắc muốn {action_txt} tài khoản '{user.get('HoTen', uid)}'?"):
            return

        tok = self._token()
        addr = self._server_url()

        def on_done(res):
            status, data = res
            if status == 200:
                self._set_status(data.get("message", "Cập nhật trạng thái thành công."), False)
                self.load_users()
            else:
                msg = data.get("detail", f"Thao tác thất bại (mã {status}).")
                messagebox.showerror("Không thể thực hiện", msg)
                self._set_status(msg, True)

        self._run_async(
            lambda: tcp_command(addr, "M10", "ADMIN_USER_LOCK", {"user_id": uid, "trang_thai": trang_thai}, token=tok),
            on_done,
        )

    def _update_selected_user_role(self, vai_tro: str) -> None:
        sel = self.users_tree.selection()
        if not sel:
            self._set_status("Vui lòng chọn một tài khoản trong bảng.", True)
            return
        uid = int(sel[0])
        user = self._users_by_id.get(uid, {})
        if not messagebox.askyesno("Xác nhận đổi vai trò", f"Đổi vai trò của '{user.get('HoTen', uid)}' thành '{vai_tro}'?"):
            return

        tok = self._token()
        addr = self._server_url()

        def on_done(res):
            status, data = res
            if status == 200:
                self._set_status(data.get("message", "Đổi vai trò thành công."), False)
                self.load_users()
            else:
                msg = data.get("detail", f"Đổi vai trò thất bại (mã {status}).")
                messagebox.showerror("Không thể thực hiện", msg)
                self._set_status(msg, True)

        self._run_async(
            lambda: tcp_command(addr, "M10", "ADMIN_USER_ROLE", {"user_id": uid, "vai_tro": vai_tro}, token=tok),
            on_done,
        )

    def load_reports(self) -> None:
        tok = self._token()
        if not tok:
            self._set_status("Cần đăng nhập tài khoản QuanTriVien để xem đơn báo cáo.", True)
            return

        params: dict[str, str] = {}
        if self.r_status.get() != "Tất cả":
            params["trang_thai"] = self.r_status.get()
        if self.r_type.get() != "Tất cả":
            params["loai_noi_dung"] = self.r_type.get()
        addr = self._server_url()

        def on_done(res):
            status, data = res
            if status != 200:
                self._set_status(data.get("detail", f"Không tải được báo cáo (mã {status})."), True)
                return
            for iid in self.reports_tree.get_children():
                self.reports_tree.delete(iid)
            self._reports_by_id.clear()
            for row in data.get("items", []):
                rid = int(row["MaBaoCao"])
                self._reports_by_id[rid] = row
                self.reports_tree.insert(
                    "",
                    "end",
                    iid=str(rid),
                    values=(
                        rid,
                        row.get("LoaiNoiDung") or "",
                        row.get("IdNoiDung") or "",
                        row.get("TenNguoiBaoCao") or "",
                        row.get("LyDo") or "",
                        _REPORT_STATUS_VI.get(row.get("TrangThai") or "", row.get("TrangThai") or ""),
                        _DECISION_VI.get(row.get("QuyetDinh") or "", row.get("QuyetDinh") or "-"),
                    ),
                )
            st = data.get("stats") or {}
            self._update_kpi_cards(pending_reports=st.get("cho_duyet", 0))
            self.report_stats_lbl.configure(
                text=f"Chờ duyệt: {st.get('cho_duyet', 0)} · Đã xử lý: {st.get('da_xu_ly', 0)} · Từ chối: {st.get('tu_choi', 0)}"
            )
            self._set_status(f"Đã tải {len(data.get('items', []))} báo cáo vi phạm.", False)

        self._run_async(lambda: tcp_command(addr, "M10", "ADMIN_REPORTS_LIST", params, token=tok, retries=2), on_done)

    def _on_select_report(self, _event=None) -> None:
        sel = self.reports_tree.selection()
        if not sel:
            return
        rep = self._reports_by_id.get(int(sel[0]))
        if not rep:
            return
        owner_info = f" | Chủ nội dung: {rep.get('TenChuNoiDung')}" if rep.get("TenChuNoiDung") else ""
        origin_preview = (rep.get("NoiDungGoc") or "").strip()
        preview_line = f"\nNội dung gốc bị báo cáo: {origin_preview}" if origin_preview else ""
        detail = (
            f"Báo cáo #{rep['MaBaoCao']} • {rep['LoaiNoiDung']} #{rep['IdNoiDung']}{owner_info} | "
            f"Người gửi: {rep.get('TenNguoiBaoCao')} | Trạng thái: {_REPORT_STATUS_VI.get(rep.get('TrangThai') or '', rep.get('TrangThai'))}\n"
            f"Lý do: {rep.get('LyDo') or ''} | Chi tiết: {rep.get('ChiTiet') or '(Không có)'} | "
            f"Admin xử lý: {rep.get('TenAdminXuLy') or '(Chưa xử lý)'}"
            f"{preview_line}"
        )
        self._set_report_detail_text(detail)
        self.r_note.set(rep.get("GhiChuXuLy") or "")
        is_pending = rep.get("TrangThai") == "ChoDuyet"
        allow_content = rep.get("LoaiNoiDung") not in {"NguoiDung", "CauTraLoi"}
        self._set_mod_buttons_state(enabled=is_pending, allow_content_action=allow_content)

    def _moderate_selected_report(self, quyet_dinh: str) -> None:
        sel = self.reports_tree.selection()
        if not sel:
            self._set_status("Vui lòng chọn một đơn báo cáo để xử lý.", True)
            return
        rid = int(sel[0])
        if not messagebox.askyesno("Xác nhận kiểm duyệt", f"Áp dụng quyết định '{quyet_dinh}' cho báo cáo #{rid}?"):
            return

        tok = self._token()
        addr = self._server_url()
        payload = {"report_id": rid, "quyet_dinh": quyet_dinh, "ghi_chu_xu_ly": self.r_note.get().strip() or None}

        def on_done(res):
            status, data = res
            if status == 200:
                self._set_status(data.get("message", "Xử lý báo cáo thành công."), False)
                self.r_note.set("")
                self.load_reports()
                self.load_users()
            else:
                msg = data.get("detail", f"Xử lý báo cáo thất bại (mã {status}).")
                messagebox.showerror("Không thể xử lý", msg)
                self._set_status(msg, True)

        self._run_async(lambda: tcp_command(addr, "M10", "ADMIN_REPORT_MODERATE", payload, token=tok), on_done)

    def export_users_csv(self) -> None:
        rows = list(self._users_by_id.values())
        if not rows:
            self._set_status("Chưa có dữ liệu tài khoản để xuất CSV.", True)
            return
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filepath = filedialog.asksaveasfilename(
            parent=self.winfo_toplevel(),
            title="Xuất danh sách tài khoản (CSV)",
            defaultextension=".csv",
            initialfile=f"studentlife_users_{stamp}.csv",
            filetypes=[("CSV UTF-8 (Excel)", "*.csv"), ("Tất cả tệp", "*.*")],
        )
        if not filepath:
            return
        try:
            count = export_users_to_csv(rows, filepath)
            self._set_status(f"Đã xuất {count} tài khoản ra {os.path.basename(filepath)}.", False)
        except OSError as exc:
            self._set_status(f"Lỗi ghi tệp CSV: {exc}", True)

    def export_reports_csv(self) -> None:
        rows = list(self._reports_by_id.values())
        if not rows:
            self._set_status("Chưa có dữ liệu báo cáo vi phạm để xuất CSV.", True)
            return
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filepath = filedialog.asksaveasfilename(
            parent=self.winfo_toplevel(),
            title="Xuất danh sách báo cáo vi phạm (CSV)",
            defaultextension=".csv",
            initialfile=f"studentlife_reports_{stamp}.csv",
            filetypes=[("CSV UTF-8 (Excel)", "*.csv"), ("Tất cả tệp", "*.*")],
        )
        if not filepath:
            return
        try:
            count = export_reports_to_csv(rows, filepath)
            self._set_status(f"Đã xuất {count} báo cáo vi phạm ra {os.path.basename(filepath)}.", False)
        except OSError as exc:
            self._set_status(f"Lỗi ghi tệp CSV: {exc}", True)
