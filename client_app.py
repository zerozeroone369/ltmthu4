"""
App Desktop Client (Python Tkinter + CustomTkinter — KHÔNG phải trang Web).
Thiết kế 2 không gian phân tách rõ rệt theo vai trò:
  - Sinh viên: Workspace sáng tối giản (Threads / Notion / Apple) tối ưu học tập & kết nối.
  - Quản trị viên: Admin Operations Console nền sidebar Midnight Slate chuyên biệt điều hành & kiểm duyệt.
"""
from __future__ import annotations

import argparse
import inspect
import os
import threading
import time
import tkinter as tk
from tkinter import messagebox, ttk

import customtkinter as ctk
from dotenv import load_dotenv

from client_ui import (
    APP_VERSION,
    PALETTE,
    UI_FONT,
    AuthGateFrame,
    FlatButton,
    ServerSettingsDialog,
    ToastBanner,
    apply_social_theme,
    clear_local_session,
    load_local_session,
    release_tk_variables,
    ui_font,
)
from src.Shared.tcp_view_client import run_async_tk, tcp_command
from src.Modules.M01_Auth_TaiKhoan__TuAnh.Views.m01_view import Module01View
from src.Modules.M02_CongDong_5Cap__Duy.Views.m02_view import Module02View
from src.Modules.M03_BaiViet_KetBan__Duy.Views.m03_view import Module03View
from src.Modules.M04_TaiLieu_TepTin__Huy.Views.m04_view import Module04View
from src.Modules.M05_HoiDap_QA__Huy.Views.m05_view import Module05View
from src.Modules.M06_NhomHoc__Bao.Views.m06_view import Module06View
from src.Modules.M07_Campus__Bao.Views.m07_view import Module07View
from src.Modules.M08_BangTin_RiengTu__Thai.Views.m08_view import Module08View
from src.Modules.M09_Chat_ThongBao_Realtime__Thai.Views.m09_view import Module09View
from src.Modules.M10_QuanTri_KiemDuyet__TuAnh.Views.m10_view import Module10View
from src.Shared.tcp_client import tcp_send_command
from src.Shared.tcp_protocol import DEFAULT_SERVER_ADDR, parse_server_addr

load_dotenv()
DEFAULT_SERVER = os.getenv("TCP_SERVER_ADDR", DEFAULT_SERVER_ADDR)

# Navigation structure for Student Workspace (Light Minimalist)
# Tuple: (nav_id, page_key, subtab, label, subtitle)
_STUDENT_NAV_GROUPS = [
    (
        "KHÔNG GIAN",
        [
            ("sv_m08", "m08", "feed", "Bảng tin", "Bảng tin học thuật và hoạt động lớp học"),
            ("sv_my_posts", "m08", "my_posts", "Bài viết của tôi", "Quản lý, chỉnh sửa, xóa bài viết của bạn và xem bình luận"),
            ("sv_m09", "m09", None, "Tin nhắn & Thông báo", "Trò chuyện trực tiếp và thông báo thời gian thực"),
            ("sv_m03", "m03", None, "Bài viết & Bạn bè", "Đăng bài, tương tác và kết nối bạn học"),
        ],
    ),
    (
        "HỌC TẬP",
        [
            ("sv_m04", "m04", None, "Kho tài liệu", "Tài liệu môn học, đề thi và đánh giá chất lượng"),
            ("sv_m05", "m05", None, "Hỏi đáp Q&A", "Thảo luận học thuật và bình chọn đáp án đúng"),
            ("sv_m06", "m06", None, "Nhóm học tập", "Tìm kiếm và sinh hoạt nhóm theo môn học"),
            ("sv_m07", "m07", None, "Tin tức Campus", "Sự kiện, học bổng, thực tập và câu lạc bộ"),
            ("sv_m02", "m02", None, "Cây cộng đồng", "Cấu trúc Trường → Khoa → Ngành → Khóa → Lớp"),
        ],
    ),
    (
        "CÁ NHÂN",
        [
            ("sv_m01", "m01", None, "Hồ sơ & Bảo mật", "Thông tin cá nhân, lớp học và đổi mật khẩu"),
        ],
    ),
]

# Navigation structure for Admin Operations Console (Dark Midnight Slate)
_ADMIN_NAV_GROUPS = [
    (
        "ĐIỀU HÀNH HỆ THỐNG",
        [
            ("adm_reports", "m10", "reports", "Kiểm duyệt Vi phạm", "Xử lý đơn báo cáo, ẩn/xóa nội dung và khóa vi phạm"),
            ("adm_users", "m10", "users", "Quản lý Tài khoản", "Quản trị danh sách sinh viên, khóa/mở và cấp quyền Admin"),
            ("adm_m02", "m02", "admin", "Cộng đồng 5 cấp", "Tạo, sửa và quản trị cây Trường → Khoa → Ngành → Lớp"),
            ("adm_m07", "m07", "admin", "Quản trị Tin Campus", "Đăng thông báo toàn trường và ủy quyền chuyên mục"),
        ],
    ),
    (
        "GIÁM SÁT NỘI DUNG",
        [
            ("adm_m08", "m08", None, "Bảng tin toàn trường", "Theo dõi dòng bài viết trên toàn bộ cộng đồng"),
            ("adm_m04", "m04", None, "Kho tài liệu", "Giám sát học liệu và môn học chia sẻ"),
            ("adm_m05", "m05", None, "Diễn đàn Hỏi đáp", "Theo dõi câu hỏi và thảo luận học thuật"),
            ("adm_m06", "m06", None, "Nhóm học tập", "Theo dõi các nhóm học tập đang hoạt động"),
            ("adm_m09", "m09", None, "Tin nhắn & Thông báo", "Thông báo hệ thống và trao đổi trực tiếp"),
            ("adm_m01", "m01", None, "Tài khoản Quản trị", "Thông tin cá nhân và bảo mật phiên Admin"),
        ],
    ),
]


class MxhDesktopClient(ctk.CTk):
    """Cửa sổ chính StudentLife Desktop Client với 2 không gian Sinh viên / Quản trị viên tách biệt."""

    def __init__(self, *, initial_server_url: str | None = None, fresh_session: bool = False):
        super().__init__()
        self.title("StudentLife — Mạng Xã Hội Sinh Viên (TCP Client)")
        self.geometry("1280x820")
        self.minsize(1000, 660)
        apply_social_theme(self)

        self._explicit_server_url = (initial_server_url or "").strip().rstrip("/")
        self._fresh_session = bool(fresh_session)
        self.url_var = tk.StringVar(value=self._explicit_server_url or DEFAULT_SERVER)
        self.status_lbl = ttk.Label(self, text="Chưa kiểm tra")  # compatibility ref
        self._active_key = "m08"
        self._active_nav_id = "sv_m08"
        self._current_role = "SinhVien"
        self._current_portal = "student"
        self._access_token = ""
        self._current_user: dict | None = None
        self._modules_mounted = False
        self._conn_state: tuple[str, bool | None] = ("Server OK", True)
        self._server_online: bool | None = None
        self._checking_server = False
        self._last_page_sync: dict[str, float] = {}
        self._heartbeat_after_id: str | None = None
        self._autosync_after_id: str | None = None

        self._pages: dict[str, tk.Widget] = {}
        self._student_nav_entries: dict[str, tuple[FlatButton, ctk.CTkFrame, str, str | None]] = {}
        self._admin_nav_entries: dict[str, tuple[FlatButton, ctk.CTkFrame, str, str | None]] = {}
        self._nav_titles: dict[str, tuple[str, str]] = {}
        self._page_default_titles: dict[str, tuple[str, str]] = {}

        self.auth_gate = AuthGateFrame(
            self,
            get_server_url=self.get_server_url,
            on_authenticated=self._handle_gate_authenticated,
            on_open_settings=self._open_server_settings,
        )
        self.workspace = ctk.CTkFrame(self, fg_color=PALETTE["bg_app"], corner_radius=0)

        self._build_workspace()
        self.toast = ToastBanner(self)

        self.auth_gate.pack(fill="both", expand=True)
        self._health_after_id = self.after(200, lambda: self.check_server(silent=False))
        self._restore_after_id = self.after(320, self._try_restore_saved_session)
        self._autosync_after_id = self.after(60_000, self._background_sync_tick)
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def destroy(self) -> None:
        for attr in (
            "_health_after_id",
            "_heartbeat_after_id",
            "_autosync_after_id",
            "_restore_after_id",
            "_update_after_id",
        ):
            aid = getattr(self, attr, None)
            if aid:
                try:
                    self.after_cancel(aid)
                except tk.TclError:
                    pass
                setattr(self, attr, None)
        for aid in getattr(self, "_stagger_after_ids", []):
            try:
                self.after_cancel(aid)
            except tk.TclError:
                pass
        self._stagger_after_ids = []
        release_tk_variables(self)
        super().destroy()

    def show_toast(
        self,
        title: str,
        message: str,
        *,
        accent: str | None = None,
        on_click=None,
    ) -> None:
        try:
            if self.winfo_exists() and hasattr(self, "toast"):
                self.toast.show_toast(title, message, accent=accent, on_click=on_click)
        except tk.TclError:
            pass

    def _try_restore_saved_session(self) -> None:
        """Restore saved Remember Me session automatically if token is still valid."""
        if self._access_token or self._fresh_session:
            return
        saved = load_local_session()
        if not saved or not saved.get("access_token"):
            return
        saved_url = (saved.get("server_url") or "").strip().rstrip("/")
        current_url = self.get_server_url()
        if saved_url:
            try:
                h, p = parse_server_addr(saved_url)
                saved_url = f"{h}:{p}"
            except ValueError:
                return
        if self._explicit_server_url:
            if saved_url and saved_url != self._explicit_server_url:
                return
        elif saved_url and saved_url != current_url:
            self.url_var.set(saved_url)
        tok = str(saved["access_token"]).strip()
        portal_mode = "admin" if saved.get("portal_mode") == "admin" else "student"
        base = self.get_server_url()

        def on_done(res):
            if not self.winfo_exists() or self._access_token:
                return
            status, data = res
            user = data.get("user") if isinstance(data, dict) else None
            if status == 200 and isinstance(user, dict):
                role = user.get("VaiTro", "SinhVien")
                if portal_mode == "admin" and role != "QuanTriVien":
                    clear_local_session()
                    return
                self._handle_gate_authenticated({"access_token": tok, "user": user}, portal_mode)
                name = user.get("HoTen") or user.get("Email") or ""
                self.show_toast(
                    "Đã khôi phục phiên đăng nhập",
                    f"Chào mừng trở lại, {name}.",
                    accent=PALETTE["admin_accent"] if role == "QuanTriVien" else PALETTE["student_accent"],
                )
            elif status in (401, 403):
                clear_local_session()

        run_async_tk(self, lambda: tcp_command(base, "M01", "USER_ME", token=tok, retries=2), on_done)

    def _build_workspace(self) -> None:
        # Full-height Role-Adaptive Sidebar (Light for Student / Dark Midnight Slate for Admin)
        self.sidebar_wrap = ctk.CTkFrame(self.workspace, fg_color=PALETTE["bg_sidebar"], width=252, corner_radius=0)
        self.sidebar_wrap.pack(side="left", fill="y")
        self.sidebar_wrap.pack_propagate(False)

        self.sidebar_divider = ctk.CTkFrame(self.sidebar_wrap, fg_color=PALETTE["border"], width=1, corner_radius=0)
        self.sidebar_divider.pack(side="right", fill="y")

        sidebar_body = ctk.CTkFrame(self.sidebar_wrap, fg_color="transparent")
        sidebar_body.pack(side="left", fill="both", expand=True, padx=12, pady=16)

        # Workspace Brand Header
        brand = ctk.CTkFrame(sidebar_body, fg_color="transparent")
        brand.pack(fill="x", padx=6, pady=(0, 14))
        self.ws_brand_mark = ctk.CTkFrame(brand, fg_color=PALETTE["primary"], corner_radius=8, width=30, height=30)
        self.ws_brand_mark.pack(side="left")
        self.ws_brand_mark.pack_propagate(False)
        ctk.CTkLabel(self.ws_brand_mark, text="SL", font=ui_font(11, "bold"), text_color="#FFFFFF").pack(expand=True)

        self.ws_brand_title = ctk.CTkLabel(
            brand,
            text="StudentLife",
            font=ui_font(15, "bold"),
            text_color=PALETTE["text_main"],
        )
        self.ws_brand_title.pack(side="left", padx=(9, 0))

        self.ws_role_pill = ctk.CTkLabel(
            brand,
            text="SINH VIÊN",
            font=ui_font(9, "bold"),
            fg_color=PALETTE["student_soft"],
            text_color=PALETTE["student_text"],
            corner_radius=999,
            padx=8,
            pady=2,
        )
        self.ws_role_pill.pack(side="right")

        # Navigation Container holding dedicated Student tree vs Admin tree
        self.sidebar = ctk.CTkFrame(sidebar_body, fg_color="transparent")
        self.sidebar.pack(fill="both", expand=True)
        self._build_sidebar_items()

        # Bottom Sidebar Footer (User Card + Server Status + Logout)
        self.footer_sep = ctk.CTkFrame(sidebar_body, fg_color=PALETTE["border"], height=1)
        self.footer_sep.pack(fill="x", pady=(8, 10))

        self.user_card = ctk.CTkFrame(
            sidebar_body,
            fg_color="#FFFFFF",
            corner_radius=10,
            border_width=1,
            border_color=PALETTE["border"],
            cursor="hand2",
        )
        self.user_card.pack(fill="x", pady=(0, 8))
        user_inner = ctk.CTkFrame(self.user_card, fg_color="transparent")
        user_inner.pack(fill="x", padx=9, pady=8)

        self.avatar_lbl = ctk.CTkLabel(
            user_inner,
            text="SV",
            fg_color=PALETTE["primary"],
            text_color="#FFFFFF",
            font=ui_font(11, "bold"),
            corner_radius=999,
            width=32,
            height=32,
        )
        self.avatar_lbl.pack(side="left", padx=(0, 9))

        user_meta = ctk.CTkFrame(user_inner, fg_color="transparent")
        user_meta.pack(side="left", fill="x", expand=True)
        self.user_lbl = ctk.CTkLabel(
            user_meta,
            text="Chưa đăng nhập",
            font=ui_font(12, "bold"),
            text_color=PALETTE["text_main"],
            anchor="w",
        )
        self.user_lbl.pack(fill="x")
        self.user_role_sub = ctk.CTkLabel(
            user_meta,
            text="Tài khoản cá nhân",
            font=ui_font(10),
            text_color=PALETTE["text_light"],
            anchor="w",
        )
        self.user_role_sub.pack(fill="x")

        for w in (self.user_card, user_inner, self.avatar_lbl, user_meta, self.user_lbl, self.user_role_sub):
            w.bind("<Button-1>", lambda _e: self._select_page("m01"))

        foot_row = ctk.CTkFrame(sidebar_body, fg_color="transparent")
        foot_row.pack(fill="x")
        self.ws_conn_badge = ctk.CTkLabel(
            foot_row,
            text="● Server OK",
            fg_color="transparent",
            text_color=PALETTE["success"],
            font=ui_font(11, "bold"),
            cursor="hand2",
            anchor="w",
        )
        self.ws_conn_badge.pack(side="left", padx=(4, 0))
        self.ws_conn_badge.bind("<Button-1>", lambda _e: self._open_server_settings())

        self.logout_btn = ctk.CTkButton(
            foot_row,
            text="Đăng xuất",
            command=self._handle_topbar_logout,
            fg_color="transparent",
            hover_color=PALETTE["danger_bg"],
            text_color=PALETTE["text_muted"],
            font=ui_font(11, "bold"),
            corner_radius=7,
            height=26,
            width=76,
        )
        self.logout_btn.pack(side="right")

        # RIGHT: Main Stage
        main_stage = ctk.CTkFrame(self.workspace, fg_color=PALETTE["bg_app"], corner_radius=0)
        main_stage.pack(side="left", fill="both", expand=True)

        # Top role accent hairline (2px — Indigo for Student, Cobalt Blue for Admin)
        self.role_accent_strip = ctk.CTkFrame(main_stage, fg_color=PALETTE["bg_app"], height=2, corner_radius=0)
        self.role_accent_strip.pack(fill="x")

        # Slim Minimal Topbar
        self.topbar = ctk.CTkFrame(main_stage, fg_color=PALETTE["bg_app"], height=58, corner_radius=0)
        self.topbar.pack(fill="x")
        self.topbar.pack_propagate(False)

        topbar_inner = ctk.CTkFrame(self.topbar, fg_color="transparent")
        topbar_inner.pack(fill="both", expand=True, padx=22)

        title_wrap = ctk.CTkFrame(topbar_inner, fg_color="transparent")
        title_wrap.pack(side="left", pady=8)
        self.page_title_lbl = ctk.CTkLabel(
            title_wrap,
            text="Bảng tin",
            font=ui_font(17, "bold"),
            text_color=PALETTE["text_main"],
        )
        self.page_title_lbl.pack(side="left")
        self.page_sub_lbl = ctk.CTkLabel(
            title_wrap,
            text="",
            font=ui_font(12),
            text_color=PALETTE["text_light"],
        )
        self.page_sub_lbl.pack(side="left", padx=(12, 0))

        right_controls = ctk.CTkFrame(topbar_inner, fg_color="transparent")
        right_controls.pack(side="right", pady=10)

        self.context_pill = ctk.CTkLabel(
            right_controls,
            text="Không gian Sinh viên",
            fg_color=PALETTE["student_soft"],
            text_color=PALETTE["student_text"],
            font=ui_font(11, "bold"),
            corner_radius=999,
            padx=12,
            pady=4,
        )
        self.context_pill.pack(side="left", padx=(0, 8))

        # Role-specific Quick Action Button (+ Đăng bài for Student / Làm mới Admin for Admin)
        self.quick_action_btn = FlatButton(
            right_controls,
            "+ Đăng bài",
            self._handle_quick_action,
            bg=PALETTE["primary"],
            hover_bg=PALETTE["primary_hover"],
            fg="#FFFFFF",
            font=ui_font(12, "bold"),
            corner_radius=999,
            height=30,
            width=96,
        )
        self.quick_action_btn.pack(side="left", padx=(0, 8))

        self.notif_btn = FlatButton(
            right_controls,
            "Thông báo",
            self._open_notifications_page,
            bg=PALETTE["bg_subtle"],
            hover_bg=PALETTE["bg_hover"],
            fg=PALETTE["text_main"],
            font=ui_font(12, "bold"),
            border_color=PALETTE["border"],
            corner_radius=999,
            height=30,
            width=96,
        )
        self.notif_btn.pack(side="left")

        ctk.CTkFrame(main_stage, fg_color=PALETTE["border"], height=1, corner_radius=0).pack(fill="x")

        self.content = ctk.CTkFrame(main_stage, fg_color=PALETTE["bg_app"], corner_radius=0)
        self.content.pack(fill="both", expand=True)

    def _build_sidebar_items(self) -> None:
        # 1. Student Navigation Tree (Light Minimalist)
        self.student_nav_frame = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        for idx, (section_title, items) in enumerate(_STUDENT_NAV_GROUPS):
            ctk.CTkLabel(
                self.student_nav_frame,
                text=section_title,
                font=ui_font(10, "bold"),
                text_color=PALETTE["text_light"],
                anchor="w",
            ).pack(anchor="w", padx=10, pady=(2 if idx == 0 else 11, 3))
            for nav_id, page_key, subtab, label, subtitle in items:
                self._add_nav_row(
                    self.student_nav_frame,
                    nav_id=nav_id,
                    page_key=page_key,
                    subtab=subtab,
                    label=label,
                    subtitle=subtitle,
                    is_admin_theme=False,
                )

        # 2. Admin Operations Navigation Tree (Dark Midnight Slate)
        self.admin_section = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        for idx, (section_title, items) in enumerate(_ADMIN_NAV_GROUPS):
            ctk.CTkLabel(
                self.admin_section,
                text=section_title,
                font=ui_font(10, "bold"),
                text_color="#60A5FA" if idx == 0 else PALETTE["admin_text_dim"],
                anchor="w",
            ).pack(anchor="w", padx=10, pady=(2 if idx == 0 else 10, 3))
            for nav_id, page_key, subtab, label, subtitle in items:
                self._add_nav_row(
                    self.admin_section,
                    nav_id=nav_id,
                    page_key=page_key,
                    subtab=subtab,
                    label=label,
                    subtitle=subtitle,
                    is_admin_theme=True,
                )

        # Default visible tree before login
        self.student_nav_frame.pack(fill="both", expand=True)

    def _add_nav_row(
        self,
        parent,
        *,
        nav_id: str,
        page_key: str,
        subtab: str | None,
        label: str,
        subtitle: str,
        is_admin_theme: bool,
    ) -> None:
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", pady=1)

        indicator = ctk.CTkFrame(row, fg_color="transparent", width=3, height=20, corner_radius=2)
        indicator.pack(side="left", padx=(2, 5), pady=5)

        btn = FlatButton(
            row,
            f" {label}",
            lambda nid=nav_id, pk=page_key, st=subtab: self._select_page(pk, nav_id=nid, subtab=st),
            bg="transparent",
            hover_bg=PALETTE["admin_sidebar_hover"] if is_admin_theme else PALETTE["bg_sidebar_hover"],
            fg=PALETTE["admin_text_muted"] if is_admin_theme else PALETTE["text_muted"],
            font=ui_font(13, "normal"),
            anchor="w",
            corner_radius=8,
            height=32,
        )
        btn.pack(side="left", fill="x", expand=True)

        registry = self._admin_nav_entries if is_admin_theme else self._student_nav_entries
        registry[nav_id] = (btn, indicator, page_key, subtab)
        self._nav_titles[nav_id] = (label, subtitle)
        if page_key not in self._page_default_titles or not is_admin_theme:
            self._page_default_titles[page_key] = (label, subtitle)

    def _is_admin_workspace(self) -> bool:
        return self._current_role == "QuanTriVien"

    def _apply_workspace_chrome(self, is_admin: bool) -> None:
        """Switch full workspace chrome cleanly between Light Student and Midnight Admin."""
        if is_admin:
            self.title("StudentLife Admin — Trung tâm Quản trị & Kiểm duyệt")
            self.sidebar_wrap.configure(fg_color=PALETTE["admin_sidebar"])
            self.sidebar_divider.configure(fg_color=PALETTE["admin_sidebar_border"])
            self.ws_brand_mark.configure(fg_color=PALETTE["admin_accent"])
            self.ws_brand_title.configure(text_color=PALETTE["admin_text"])
            self.ws_role_pill.configure(text="ADMIN", fg_color="#1E3A8A", text_color="#BFDBFE")
            self.footer_sep.configure(fg_color=PALETTE["admin_sidebar_border"])
            self.user_card.configure(
                fg_color=PALETTE["admin_sidebar_card"],
                border_color="#334155",
            )
            self.user_lbl.configure(text_color=PALETTE["admin_text"])
            self.user_role_sub.configure(text_color="#93C5FD")
            self.logout_btn.configure(
                hover_color="#450A0A",
                text_color=PALETTE["admin_text_muted"],
            )
            self.role_accent_strip.configure(fg_color=PALETTE["admin_accent"])
            self.topbar.configure(fg_color=PALETTE["admin_topbar"])
            self.quick_action_btn.set_text("Làm mới Admin")
            self.quick_action_btn.configure_style(
                bg=PALETTE["admin"],
                hover_bg=PALETTE["admin_hover"],
                fg="#FFFFFF",
            )
            self.student_nav_frame.pack_forget()
            self.admin_section.pack(fill="both", expand=True)
        else:
            self.title("StudentLife — Không gian Sinh viên")
            self.sidebar_wrap.configure(fg_color=PALETTE["bg_sidebar"])
            self.sidebar_divider.configure(fg_color=PALETTE["border"])
            self.ws_brand_mark.configure(fg_color=PALETTE["primary"])
            self.ws_brand_title.configure(text_color=PALETTE["text_main"])
            self.ws_role_pill.configure(
                text="SINH VIÊN",
                fg_color=PALETTE["student_soft"],
                text_color=PALETTE["student_text"],
            )
            self.footer_sep.configure(fg_color=PALETTE["border"])
            self.user_card.configure(fg_color="#FFFFFF", border_color=PALETTE["border"])
            self.user_lbl.configure(text_color=PALETTE["text_main"])
            self.user_role_sub.configure(text_color=PALETTE["text_light"])
            self.logout_btn.configure(
                hover_color=PALETTE["danger_bg"],
                text_color=PALETTE["text_muted"],
            )
            self.role_accent_strip.configure(fg_color=PALETTE["bg_app"])
            self.topbar.configure(fg_color=PALETTE["bg_app"])
            self.quick_action_btn.set_text("+ Đăng bài")
            self.quick_action_btn.configure_style(
                bg=PALETTE["student_accent"],
                hover_bg=PALETTE["accent_hover"],
                fg="#FFFFFF",
            )
            self.admin_section.pack_forget()
            self.student_nav_frame.pack(fill="both", expand=True)
        self._apply_ws_conn_badge(*self._conn_state)

    def _apply_ws_conn_badge(self, badge_txt: str, ok: bool | None) -> None:
        self._conn_state = (badge_txt, ok)
        is_admin = self._is_admin_workspace()
        if ok is True:
            color = "#4ADE80" if is_admin else PALETTE["success"]
        elif ok is False:
            color = "#F87171" if is_admin else PALETTE["danger"]
        else:
            color = PALETTE["admin_text_muted"] if is_admin else PALETTE["text_muted"]
        self.ws_conn_badge.configure(text=f"● {badge_txt}", text_color=color)

    def _handle_quick_action(self) -> None:
        if not self._modules_mounted:
            return
        if self._is_admin_workspace():
            self._select_page("m10", nav_id="adm_reports", subtab="reports")
            try:
                self.m10.refresh_all()
            except Exception:
                pass
        else:
            self._select_page("m08", nav_id="sv_m08")
            focus_fn = getattr(self.m08, "focus_composer", None)
            if callable(focus_fn):
                focus_fn()

    @staticmethod
    def _filter_supported_kwargs(cls, kwargs: dict[str, object]) -> dict[str, object]:
        params = inspect.signature(cls.__init__).parameters
        if any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values()):
            return kwargs
        return {k: v for k, v in kwargs.items() if k in params}

    def _ensure_modules_mounted(self) -> None:
        if self._modules_mounted:
            return
        self._mount_all_modules()
        self._modules_mounted = True

    def _mount_all_modules(self) -> None:
        base_url = self.get_server_url()
        self.m01 = Module01View(
            self.content,
            **self._filter_supported_kwargs(
                Module01View,
                {
                    "server_url": base_url,
                    "on_auth_success": self._on_auth_success,
                    "get_server_url": self.get_server_url,
                    "on_logout": self.on_auth_logout,
                    "embedded_shell": True,
                    "on_profile_updated": self._on_profile_updated,
                },
            ),
        )
        self.m02 = Module02View(
            self.content,
            **self._filter_supported_kwargs(
                Module02View,
                {
                    "server_url": base_url,
                    "get_token": self.get_token,
                    "get_server_url": self.get_server_url,
                    "embedded_shell": True,
                    "get_current_user": self.get_current_user,
                },
            ),
        )
        self.m03 = Module03View(
            self.content,
            **self._filter_supported_kwargs(
                Module03View,
                {
                    "server_url": base_url,
                    "get_token": self.get_token,
                    "get_server_url": self.get_server_url,
                    "embedded_shell": True,
                    "get_current_user": self.get_current_user,
                    "on_open_chat": self.open_chat_with,
                },
            ),
        )
        self.m04 = Module04View(
            self.content,
            **self._filter_supported_kwargs(
                Module04View,
                {
                    "server_url": base_url,
                    "token_provider": self.get_token,
                    "server_url_provider": self.get_server_url,
                    "get_current_user": self.get_current_user,
                    "embedded_shell": True,
                },
            ),
        )
        self.m05 = Module05View(
            self.content,
            **self._filter_supported_kwargs(
                Module05View,
                {
                    "server_url": base_url,
                    "token_provider": self.get_token,
                    "server_url_provider": self.get_server_url,
                    "get_current_user": self.get_current_user,
                    "embedded_shell": True,
                },
            ),
        )
        self.m06 = Module06View(
            self.content,
            **self._filter_supported_kwargs(
                Module06View,
                {
                    "server_url": base_url,
                    "get_token": self.get_token,
                    "get_server_url": self.get_server_url,
                    "embedded_shell": True,
                    "on_open_chat": self.open_chat_with,
                },
            ),
        )
        self.m07 = Module07View(
            self.content,
            **self._filter_supported_kwargs(
                Module07View,
                {
                    "server_url": base_url,
                    "get_token": self.get_token,
                    "get_server_url": self.get_server_url,
                    "embedded_shell": True,
                },
            ),
        )
        self.m08 = Module08View(
            self.content,
            **self._filter_supported_kwargs(
                Module08View,
                {
                    "server_url": base_url,
                    "token_provider": self.get_token,
                    "server_url_provider": self.get_server_url,
                    "get_current_user": self.get_current_user,
                    "on_open_chat": self.open_chat_with,
                    "on_open_page": self._select_page,
                    "embedded_shell": True,
                },
            ),
        )
        self.m09 = Module09View(
            self.content,
            **self._filter_supported_kwargs(
                Module09View,
                {
                    "server_url": base_url,
                    "token_provider": self.get_token,
                    "server_url_provider": self.get_server_url,
                    "get_current_user": self.get_current_user,
                    "on_unread_count_changed": self._update_notification_badge,
                    "on_realtime_toast": self._handle_realtime_toast,
                    "embedded_shell": True,
                },
            ),
        )
        self.m10 = Module10View(
            self.content,
            **self._filter_supported_kwargs(
                Module10View,
                {
                    "server_url": base_url,
                    "get_token": self.get_token,
                    "get_server_url": self.get_server_url,
                    "embedded_shell": True,
                },
            ),
        )

        self._pages = {
            "m01": self.m01,
            "m02": self.m02,
            "m03": self.m03,
            "m04": self.m04,
            "m05": self.m05,
            "m06": self.m06,
            "m07": self.m07,
            "m08": self.m08,
            "m09": self.m09,
            "m10": self.m10,
        }

    def get_server_url(self) -> str:
        val = self.url_var.get().strip().rstrip("/")
        return val or DEFAULT_SERVER

    def get_token(self) -> str:
        if self._access_token:
            return self._access_token
        m01 = getattr(self, "m01", None)
        return m01.get_token() if m01 is not None else ""

    def get_current_user(self) -> dict | None:
        return self._current_user

    def _on_server_url_changed(self) -> None:
        self.check_server()
        self.auth_gate.reload_communities_on_server_change()
        if self._modules_mounted and self.get_token():
            self._notify_session_changed()

    def _open_server_settings(self) -> None:
        ServerSettingsDialog(
            self,
            self.url_var,
            self._on_server_url_changed,
        )
        self.destroy()

    def _update_notification_badge(self, unread_count: int) -> None:
        try:
            if not self.winfo_exists():
                return
            count = max(0, int(unread_count))
            if count > 0:
                self.notif_btn.set_text(f"Thông báo · {count}")
                self.notif_btn.configure_style(
                    bg=PALETTE["rose_bg"],
                    hover_bg="#FFE4E6",
                    fg=PALETTE["rose"],
                    border_color="#FECDD3",
                )
            else:
                self.notif_btn.set_text("Thông báo")
                self.notif_btn.configure_style(
                    bg=PALETTE["bg_subtle"],
                    hover_bg=PALETTE["bg_hover"],
                    fg=PALETTE["text_main"],
                    border_color=PALETTE["border"],
                )
        except tk.TclError:
            pass

    def open_chat_with(self, target_type: str, target_id: int, label: str = "") -> None:
        """Jump straight into M09 chat for a specific friend or study group."""
        self._ensure_modules_mounted()
        self._select_page("m09")
        opener = getattr(self.m09, "open_conversation", None)
        if callable(opener):
            opener(target_type, int(target_id), label)

    def _handle_realtime_toast(
        self,
        title: str,
        message: str,
        *,
        target_type: str | None = None,
        target_id: int | None = None,
        target_label: str = "",
    ) -> None:
        """Show a floating toast when a live WS message/notification arrives off-screen."""
        if not self._access_token:
            return
        if target_type and target_id is not None:
            on_click = lambda tt=target_type, tid=int(target_id), lbl=target_label: self.open_chat_with(tt, tid, lbl)
            accent = PALETTE["student_accent"]
        else:
            on_click = self._open_notifications_page
            accent = PALETTE["rose"]
        self.show_toast(title, message, accent=accent, on_click=on_click)

    def _open_notifications_page(self) -> None:
        if not self._modules_mounted:
            return
        self._select_page("m09")
        show_notifs = getattr(self.m09, "show_notifications_tab", None)
        if callable(show_notifs):
            show_notifs()
        else:
            try:
                self.m09.tabs.select(self.m09.notifications_tab)
                self.m09.load_notifications()
            except Exception:
                pass

    def _resolve_nav_id(self, key: str, requested_nav_id: str | None, subtab: str | None) -> str:
        is_admin = self._is_admin_workspace()
        registry = self._admin_nav_entries if is_admin else self._student_nav_entries
        if requested_nav_id and requested_nav_id in registry:
            return requested_nav_id
        for nid, (_btn, _ind, pkey, st) in registry.items():
            if pkey == key and (subtab is None or st == subtab):
                return nid
        for nid, (_btn, _ind, pkey, _st) in registry.items():
            if pkey == key:
                return nid
        return requested_nav_id or ""

    def _select_page(self, key: str, *, nav_id: str | None = None, subtab: str | None = None) -> None:
        if not self._modules_mounted or key not in self._pages:
            return
        if key == "m10" and self._current_role != "QuanTriVien":
            return
        self._active_key = key
        is_admin = self._is_admin_workspace()
        resolved_nav = self._resolve_nav_id(key, nav_id, subtab)
        self._active_nav_id = resolved_nav

        for page_key, widget in self._pages.items():
            if page_key == key:
                widget.pack(fill="both", expand=True)
            else:
                widget.pack_forget()

        # Highlight active item in Student or Admin sidebar
        registry = self._admin_nav_entries if is_admin else self._student_nav_entries
        for nid, (btn, indicator, _pk, _st) in registry.items():
            if nid == resolved_nav:
                if is_admin:
                    btn.configure_style(
                        bg=PALETTE["admin_sidebar_active"],
                        hover_bg=PALETTE["admin_sidebar_active"],
                        fg=PALETTE["admin_text"],
                    )
                    indicator.configure(fg_color=PALETTE["admin_accent"])
                else:
                    btn.configure_style(
                        bg=PALETTE["bg_sidebar_active"],
                        hover_bg=PALETTE["bg_sidebar_active"],
                        fg=PALETTE["text_main"],
                    )
                    indicator.configure(fg_color=PALETTE["student_accent"])
                btn.configure(font=ui_font(13, "bold"))
            else:
                if is_admin:
                    btn.configure_style(
                        bg="transparent",
                        hover_bg=PALETTE["admin_sidebar_hover"],
                        fg=PALETTE["admin_text_muted"],
                    )
                else:
                    btn.configure_style(
                        bg="transparent",
                        hover_bg=PALETTE["bg_sidebar_hover"],
                        fg=PALETTE["text_muted"],
                    )
                indicator.configure(fg_color="transparent")
                btn.configure(font=ui_font(13, "normal"))

        title, subtitle = self._nav_titles.get(
            resolved_nav,
            self._page_default_titles.get(key, ("StudentLife", "")),
        )
        self.page_title_lbl.configure(text=title)
        self.page_sub_lbl.configure(text=subtitle)

        # Deep-link into specific sub-views cleanly
        if key == "m08":
            show_sec = getattr(self.m08, "show_section", None)
            if callable(show_sec) and subtab in {"feed", "my_posts", "privacy"}:
                try:
                    show_sec(subtab)
                except Exception:
                    pass
        elif key == "m10":
            selector = getattr(self.m10, "select_tab", None)
            if callable(selector) and subtab in {"users", "reports", "m02", "m07"}:
                try:
                    selector(subtab)
                except Exception:
                    pass
        elif key == "m01" and self.get_token():
            try:
                self.m01.notebook.select(self.m01.profile_tab)
            except Exception:
                pass
        elif key == "m02" and is_admin:
            try:
                self.m02.notebook.select(self.m02.admin_tab)
            except Exception:
                pass
        elif key == "m07" and is_admin:
            show_sec = getattr(self.m07, "show_section", None)
            if callable(show_sec):
                try:
                    show_sec("admin")
                except Exception:
                    pass

        # Silent stale-while-revalidate sync when switching tabs (cached UI shows instantly, fresh data updates in background)
        if self._access_token:
            self._sync_page_data(key, subtab=subtab, force=False)

    def _sync_topbar_user(self, user: dict | None) -> None:
        if not isinstance(user, dict):
            return
        self._current_user = user
        name = user.get("HoTen") or user.get("Email") or "Người dùng"
        role = user.get("VaiTro") or "SinhVien"
        self._current_role = role
        initials = "".join(part[0] for part in name.split()[:2]).upper() or ("AD" if role == "QuanTriVien" else "SV")
        self.avatar_lbl.configure(
            text=initials,
            fg_color=PALETTE["admin_accent"] if role == "QuanTriVien" else PALETTE["student_accent"],
        )
        role_text = "Quản trị viên hệ thống" if role == "QuanTriVien" else "Sinh viên"
        self.user_lbl.configure(text=name)
        self.user_role_sub.configure(text=role_text)

        chain = user.get("community_chain") or []
        if role == "QuanTriVien":
            self.context_pill.configure(
                text="● Cổng Quản trị",
                fg_color=PALETTE["admin"],
                text_color="#F8FAFC",
            )
        elif chain:
            lop_name = chain[-1].get("TenCongDong", "")
            self.context_pill.configure(
                text=lop_name,
                fg_color=PALETTE["student_soft"],
                text_color=PALETTE["student_text"],
            )
        else:
            self.context_pill.configure(
                text="Không gian Sinh viên",
                fg_color=PALETTE["student_soft"],
                text_color=PALETTE["student_text"],
            )

    def _on_profile_updated(self, user: dict | None) -> None:
        """Sync topbar + cross-module student context (M08 rail, communities, privacy) after M01 save."""
        self._sync_topbar_user(user)
        if not self._modules_mounted or not self._access_token:
            return
        for fn in (
            getattr(self.m08, "_refresh_rail_context", None),
            getattr(self.m08, "_load_communities", None),
            getattr(self.m08, "load_privacy", None),
        ):
            if callable(fn):
                try:
                    fn()
                except Exception:
                    pass

    def _handle_gate_authenticated(self, data: dict, portal_mode: str) -> None:
        self._access_token = data.get("access_token", "")
        self._current_user = data.get("user")
        self._current_portal = portal_mode
        self._ensure_modules_mounted()
        self.m01.access_token = self._access_token
        self.m01.current_user = self._current_user
        self.m01._refresh_session_ui()
        self._on_auth_success(data, preferred_page="m10" if portal_mode == "admin" else "m08")

    def _on_auth_success(self, data: dict, preferred_page: str | None = None) -> None:
        user = data.get("user") if isinstance(data, dict) else None
        if not isinstance(user, dict):
            self.on_auth_logout()
            return

        if data.get("access_token"):
            self._access_token = data["access_token"]
        self._ensure_modules_mounted()
        role = user.get("VaiTro") or "SinhVien"
        if preferred_page == "m10" or role == "QuanTriVien":
            self._current_portal = "admin"
        elif preferred_page == "m08":
            self._current_portal = "student"

        self._sync_topbar_user(user)
        self._apply_workspace_chrome(role == "QuanTriVien")

        self.auth_gate.pack_forget()
        self.workspace.pack(fill="both", expand=True)

        target_page = preferred_page or ("m10" if role == "QuanTriVien" else "m08")
        if target_page == "m10" and role != "QuanTriVien":
            target_page = "m08"
        default_subtab = "reports" if target_page == "m10" else ("feed" if target_page == "m08" else None)
        self._select_page(target_page, subtab=default_subtab)
        self._notify_session_changed()

    def _notify_session_changed(self) -> None:
        if not self._modules_mounted:
            return
        # Hủy các lịch nạp nền cũ nếu đổi phiên nhanh
        for aid in getattr(self, "_stagger_after_ids", []):
            try:
                self.after_cancel(aid)
            except tk.TclError:
                pass
        self._stagger_after_ids: list[str] = []

        if not self._access_token:
            self._last_page_sync = {}
            for tab in self._pages.values():
                hook = getattr(tab, "on_session_changed", None)
                if callable(hook):
                    try:
                        hook()
                    except Exception:
                        pass
            return

        now = time.monotonic()
        self._last_page_sync = {k: now for k in self._pages}

        # Nạp ngay lập tức tab đang mở + kênh Realtime M09 để tránh nghẽn đồng thời
        priority_keys: list[str] = []
        for pk in (self._active_key, "m09"):
            if pk in self._pages and pk not in priority_keys:
                priority_keys.append(pk)

        def _invoke_hook(page_key: str) -> None:
            if not self.winfo_exists() or not self._access_token:
                return
            tab = self._pages.get(page_key)
            hook = getattr(tab, "on_session_changed", None)
            if callable(hook):
                try:
                    hook()
                    self._last_page_sync[page_key] = time.monotonic()
                except Exception:
                    pass

        for pk in priority_keys:
            _invoke_hook(pk)

        # Nạp trước các tab còn lại giãn nhịp nhẹ ở nền để khi chuyển tab dữ liệu có sẵn ngay (0 ms)
        other_keys = [k for k in self._pages.keys() if k not in priority_keys]
        for idx, k in enumerate(other_keys, start=1):
            try:
                aid = self.after(idx * 220, lambda page_key=k: _invoke_hook(page_key))
                self._stagger_after_ids.append(aid)
            except tk.TclError:
                pass

    def _handle_topbar_logout(self) -> None:
        tok = self.get_token()
        base = self.get_server_url()
        self._access_token = ""
        self._current_user = None
        if self._modules_mounted:
            self.m01.access_token = ""
            self.m01.current_user = None
            self.m01._refresh_session_ui()
        self.on_auth_logout()
        if tok:
            threading.Thread(
                target=lambda: tcp_command(base, "M01", "AUTH_LOGOUT", {}, token=tok),
                daemon=True,
            ).start()

    def on_auth_logout(self) -> None:
        clear_local_session()
        self._access_token = ""
        self._current_user = None
        self._current_role = "SinhVien"
        self._current_portal = "student"
        if self._modules_mounted:
            self.m01.access_token = ""
            self.m01.current_user = None
            try:
                self.m01._refresh_session_ui()
            except Exception:
                pass
        self._update_notification_badge(0)
        try:
            if self.winfo_exists():
                self.title("StudentLife — Mạng Xã Hội Sinh Viên")
                self._apply_workspace_chrome(False)
                self.user_lbl.configure(text="Chưa đăng nhập")
                self.user_role_sub.configure(text="Tài khoản cá nhân")
                self.workspace.pack_forget()
                self.auth_gate.reset_inputs()
                self.auth_gate.set_portal_mode("student")
                self.auth_gate.pack(fill="both", expand=True)
        except tk.TclError:
            pass
        self._notify_session_changed()

    def _on_close(self) -> None:
        m09 = getattr(self, "m09", None)
        close_ws = getattr(m09, "close_websocket", None)
        if callable(close_ws):
            try:
                close_ws()
            except Exception:
                pass
        self.destroy()

    def _sync_page_data(self, key: str, *, subtab: str | None = None, force: bool = False, min_interval: float = 30.0) -> None:
        """Silently refresh the specified module's data in background without blocking UI."""
        if not self._modules_mounted or not self._access_token or key not in self._pages:
            return
        now = time.monotonic()
        sync_key = f"{key}:{subtab or ''}"
        last = self._last_page_sync.get(sync_key, self._last_page_sync.get(key, 0.0))
        if not force and (now - last) < min_interval:
            return
        self._last_page_sync[sync_key] = now
        self._last_page_sync[key] = now

        is_admin = self._is_admin_workspace()
        try:
            if key == "m01":
                refresh_prof = getattr(self.m01, "_handle_refresh_profile", None)
                if callable(refresh_prof):
                    refresh_prof(silent=True)
            elif key == "m08":
                if subtab == "my_posts":
                    self.m08.refresh_my_posts()
                else:
                    self.m08.refresh_feed()
            elif key == "m03":
                self.m03.refresh_all()
            elif key == "m04":
                self.m04.refresh_documents()
            elif key == "m05":
                self.m05.refresh_questions()
            elif key == "m06":
                self.m06.load_initial_data()
            elif key == "m07":
                if is_admin:
                    self.m07.load_admin_news()
                else:
                    self.m07.load_student_news()
                load_perms = getattr(self.m07, "load_my_permissions", None)
                if callable(load_perms):
                    load_perms()
            elif key == "m02":
                self.m02.refresh_browser()
                if is_admin:
                    self.m02.load_admin_list()
            elif key == "m09":
                self.m09.load_inbox()
                self.m09.load_notifications()
                ensure_ws = getattr(self.m09, "ensure_connected", None)
                if callable(ensure_ws):
                    ensure_ws()
            elif key == "m10" and is_admin:
                self.m10.refresh_all()
        except Exception:
            pass

    def _is_user_typing(self) -> bool:
        try:
            focused = self.focus_get()
            return isinstance(focused, (tk.Entry, tk.Text))
        except Exception:
            return False

    def _background_sync_tick(self) -> None:
        """Periodic silent sync for the active view & TCP Realtime stream health without disturbing typing."""
        self._autosync_after_id = None
        if not self.winfo_exists():
            return
        try:
            if self._access_token and self._modules_mounted and self._server_online is not False:
                ensure_ws = getattr(getattr(self, "m09", None), "ensure_connected", None)
                if callable(ensure_ws):
                    ensure_ws()
                # Skip rebuilding active list views while user is actively typing in an input/textbox
                if not self._is_user_typing() and self._active_key in {"m04", "m05", "m06", "m07", "m09", "m10"}:
                    self._sync_page_data(self._active_key, force=False, min_interval=45.0)
                elif self._active_key == "m08":
                    # Quietly sync notifications count without disrupting half-typed inline comments
                    try:
                        self.m09.load_notifications()
                    except Exception:
                        pass
        finally:
            if self.winfo_exists():
                self._autosync_after_id = self.after(60_000, self._background_sync_tick)

    def _schedule_next_heartbeat(self, ok: bool) -> None:
        if self._heartbeat_after_id:
            try:
                self.after_cancel(self._heartbeat_after_id)
            except tk.TclError:
                pass
            self._heartbeat_after_id = None
        if not self.winfo_exists():
            return
        # Healthy -> 45s keep-alive (keeps Render awake); Offline -> 6s rapid auto-reconnect
        delay_ms = 45_000 if ok else 6_000
        self._heartbeat_after_id = self.after(delay_ms, lambda: self.check_server(silent=True))

    def check_server(self, *, silent: bool = False) -> None:
        if self._checking_server:
            return
        self._checking_server = True
        server_addr = self.get_server_url()
        if not silent:
            self.auth_gate.set_connection_badge("Đang kết nối TCP Server...", None)
            self._apply_ws_conn_badge("Đang kết nối TCP...", None)

        def worker() -> tuple[str, bool, str]:
            try:
                status, data = tcp_send_command(server_addr, "SYS", "HEALTH", timeout=12.0, retries=0)
                if status != 200:
                    raise RuntimeError(data.get("detail") or f"Lỗi TCP ({status})")
                db_ok = (data.get("db_status") or {}).get("connected")
                tables = (data.get("db_status") or {}).get("tables", 18)
                short_txt = f"TCP OK ({tables} bảng)" if db_ok else "TCP OK (Chưa gắn DB)"
                return f"Kết nối TCP {server_addr} ({data.get('database')})", True, short_txt
            except Exception as exc:
                return f"Lỗi TCP: {exc}", False, "Chưa bật TCP Server"

        def apply(res: tuple[str, bool, str]) -> None:
            self._checking_server = False
            compat_txt, ok, badge_txt = res
            if not self.winfo_exists():
                return
            was_offline = self._server_online is False
            self._server_online = ok
            self.status_lbl.config(text=compat_txt)
            self.auth_gate.set_connection_badge(badge_txt, ok)
            self._apply_ws_conn_badge(badge_txt, ok)

            if ok and was_offline:
                # Auto-recover everything seamlessly once server comes back online
                if not self._access_token:
                    self._try_restore_saved_session()
                elif self._modules_mounted:
                    ensure_ws = getattr(getattr(self, "m09", None), "ensure_connected", None)
                    if callable(ensure_ws):
                        ensure_ws()
                    self._sync_page_data(self._active_key, force=True)
                    self.show_toast(
                        "Đã kết nối lại máy chủ",
                        "Dữ liệu và tin nhắn realtime đã được tự động đồng bộ.",
                        accent=PALETTE["success"],
                    )
            self._schedule_next_heartbeat(ok)

        run_async_tk(self, worker, apply)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="StudentLife Standalone TCP Desktop Client")
    parser.add_argument("--server", dest="server_url", default=None, help="Địa chỉ IP:Port của Máy chủ TCP (vd: 127.0.0.1:9000)")
    parser.add_argument("--fresh", action="store_true", help="Không tự khôi phục phiên đã lưu (để mở nhiều tài khoản cùng lúc)")
    args, _unknown = parser.parse_known_args()
    app = MxhDesktopClient(initial_server_url=args.server_url, fresh_session=args.fresh)
    app.mainloop()
