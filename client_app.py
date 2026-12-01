"""
App Desktop Client (Python Tkinter + CustomTkinter — KHÔNG phải trang Web).
Giao diện Sáng tối giản kiểu Apple / Notion / Threads gồm Cổng Đăng nhập 2 vai trò
(Sinh viên / Quản trị viên) và Workspace Sidebar sáng đồng bộ tích hợp đủ 10 Module (M1–M10).
"""
from __future__ import annotations

import inspect
import json
import os
import threading
import tkinter as tk
from tkinter import ttk
import urllib.request

import customtkinter as ctk
from dotenv import load_dotenv

from client_ui import (
    PALETTE,
    UI_FONT,
    AuthGateFrame,
    FlatButton,
    ServerSettingsDialog,
    apply_social_theme,
    release_tk_variables,
    ui_font,
)
from src.Modules.M01_Auth_TaiKhoan__TuAnh.Views.http_helper import http_json, run_async_tk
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

load_dotenv()
DEFAULT_SERVER = os.getenv("SERVER_URL", "https://ltmthu4.onrender.com")

_NAV_GROUPS = [
    (
        "KHÔNG GIAN",
        [
            ("m08", "Bảng tin", "Bảng tin học thuật và hoạt động cộng đồng"),
            ("m03", "Bài viết & Bạn bè", "Đăng bài, tương tác và kết nối bạn học"),
            ("m09", "Tin nhắn & Thông báo", "Trò chuyện trực tiếp và thông báo thời gian thực"),
        ],
    ),
    (
        "HỌC TẬP",
        [
            ("m04", "Kho tài liệu", "Tài liệu môn học, đề thi và đánh giá chất lượng"),
            ("m05", "Hỏi đáp Q&A", "Thảo luận học thuật và bình chọn đáp án đúng"),
            ("m06", "Nhóm học tập", "Tìm kiếm và sinh hoạt nhóm theo môn học"),
            ("m07", "Tin tức Campus", "Sự kiện, học bổng, thực tập và câu lạc bộ"),
            ("m02", "Cây cộng đồng", "Cấu trúc Trường → Khoa → Ngành → Khóa → Lớp"),
        ],
    ),
    (
        "TÀI KHOẢN",
        [
            ("m01", "Hồ sơ & Bảo mật", "Thông tin cá nhân, lớp học và đổi mật khẩu"),
        ],
    ),
]

_ADMIN_NAV_ITEMS = [
    ("m10", "Quản trị & Kiểm duyệt", "Quản lý tài khoản và xử lý báo cáo vi phạm"),
]


class MxhDesktopClient(ctk.CTk):
    """Cửa sổ chính StudentLife Desktop Client theo phong cách Apple / Notion tối giản."""

    def __init__(self):
        super().__init__()
        self.title("StudentLife — Mạng Xã Hội Sinh Viên")
        self.geometry("1260x800")
        self.minsize(980, 650)
        apply_social_theme(self)

        self.url_var = tk.StringVar(value=DEFAULT_SERVER)
        self.status_lbl = ttk.Label(self, text="Chưa kiểm tra")  # compatibility ref
        self._active_key = "m08"
        self._current_role = "SinhVien"
        self._current_portal = "student"
        self._access_token = ""
        self._current_user: dict | None = None
        self._modules_mounted = False
        self._pages: dict[str, tk.Widget] = {}
        self._nav_buttons: dict[str, FlatButton] = {}
        self._page_titles: dict[str, tuple[str, str]] = {}

        self.auth_gate = AuthGateFrame(
            self,
            get_server_url=self.get_server_url,
            on_authenticated=self._handle_gate_authenticated,
            on_open_settings=self._open_server_settings,
        )
        self.workspace = ctk.CTkFrame(self, fg_color=PALETTE["bg_app"], corner_radius=0)

        self._build_workspace()

        self.auth_gate.pack(fill="both", expand=True)
        self._health_after_id = self.after(200, self.check_server)
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def destroy(self) -> None:
        aid = getattr(self, "_health_after_id", None)
        if aid:
            try:
                self.after_cancel(aid)
            except tk.TclError:
                pass
            self._health_after_id = None
        release_tk_variables(self)
        super().destroy()

    def _build_workspace(self) -> None:
        # Full-height Unified Light Sidebar (Apple / Notion layout)
        sidebar_wrap = ctk.CTkFrame(self.workspace, fg_color=PALETTE["bg_sidebar"], width=242, corner_radius=0)
        sidebar_wrap.pack(side="left", fill="y")
        sidebar_wrap.pack_propagate(False)

        # Crisp 1px vertical hairline separating sidebar from main canvas
        ctk.CTkFrame(sidebar_wrap, fg_color=PALETTE["border"], width=1, corner_radius=0).pack(side="right", fill="y")

        sidebar_body = ctk.CTkFrame(sidebar_wrap, fg_color="transparent")
        sidebar_body.pack(side="left", fill="both", expand=True, padx=12, pady=16)

        # Workspace Brand Header
        brand = ctk.CTkFrame(sidebar_body, fg_color="transparent")
        brand.pack(fill="x", padx=6, pady=(0, 14))
        mark = ctk.CTkFrame(brand, fg_color=PALETTE["primary"], corner_radius=8, width=28, height=28)
        mark.pack(side="left")
        mark.pack_propagate(False)
        ctk.CTkLabel(mark, text="SL", font=ui_font(11, "bold"), text_color="#FFFFFF").pack(expand=True)
        ctk.CTkLabel(
            brand,
            text="StudentLife",
            font=ui_font(15, "bold"),
            text_color=PALETTE["text_main"],
        ).pack(side="left", padx=(9, 0))

        # Navigation List
        self.sidebar = ctk.CTkFrame(sidebar_body, fg_color="transparent")
        self.sidebar.pack(fill="both", expand=True)
        self._build_sidebar_items()

        # Bottom Sidebar Footer (User Card + Server Status + Logout)
        ctk.CTkFrame(sidebar_body, fg_color=PALETTE["border"], height=1).pack(fill="x", pady=(10, 10))

        user_card = ctk.CTkFrame(
            sidebar_body,
            fg_color="#FFFFFF",
            corner_radius=10,
            border_width=1,
            border_color=PALETTE["border"],
            cursor="hand2",
        )
        user_card.pack(fill="x", pady=(0, 8))
        user_inner = ctk.CTkFrame(user_card, fg_color="transparent")
        user_inner.pack(fill="x", padx=9, pady=8)

        self.avatar_lbl = ctk.CTkLabel(
            user_inner,
            text="SV",
            fg_color=PALETTE["primary"],
            text_color="#FFFFFF",
            font=ui_font(11, "bold"),
            corner_radius=999,
            width=30,
            height=30,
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

        for w in (user_card, user_inner, self.avatar_lbl, user_meta, self.user_lbl, self.user_role_sub):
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

        ctk.CTkButton(
            foot_row,
            text="Đăng xuất",
            command=self._handle_topbar_logout,
            fg_color="transparent",
            hover_color=PALETTE["danger_bg"],
            text_color=PALETTE["text_muted"],
            font=ui_font(11, "bold"),
            corner_radius=7,
            height=26,
            width=74,
        ).pack(side="right")

        # RIGHT: Main White Stage
        main_stage = ctk.CTkFrame(self.workspace, fg_color=PALETTE["bg_app"], corner_radius=0)
        main_stage.pack(side="left", fill="both", expand=True)

        # Slim Minimal Topbar
        topbar = ctk.CTkFrame(main_stage, fg_color=PALETTE["bg_app"], height=56, corner_radius=0)
        topbar.pack(fill="x")
        topbar.pack_propagate(False)

        topbar_inner = ctk.CTkFrame(topbar, fg_color="transparent")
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
            fg_color=PALETTE["bg_subtle"],
            text_color=PALETTE["text_muted"],
            font=ui_font(11, "bold"),
            corner_radius=999,
            padx=12,
            pady=4,
        )
        self.context_pill.pack(side="left", padx=(0, 8))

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
        self.admin_section = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        ctk.CTkLabel(
            self.admin_section,
            text="QUẢN TRỊ",
            font=ui_font(10, "bold"),
            text_color=PALETTE["admin"],
            anchor="w",
        ).pack(anchor="w", padx=10, pady=(2, 4))
        for key, label, subtitle in _ADMIN_NAV_ITEMS:
            self._add_nav_button(self.admin_section, key, label, subtitle)

        self._first_nav_header = None
        for idx, (section_title, items) in enumerate(_NAV_GROUPS):
            hdr = ctk.CTkLabel(
                self.sidebar,
                text=section_title,
                font=ui_font(10, "bold"),
                text_color=PALETTE["text_light"],
                anchor="w",
            )
            hdr.pack(anchor="w", padx=10, pady=(4 if idx == 0 else 12, 4))
            if self._first_nav_header is None:
                self._first_nav_header = hdr
            for key, label, subtitle in items:
                self._add_nav_button(self.sidebar, key, label, subtitle)

    def _add_nav_button(self, parent, key: str, label: str, subtitle: str) -> None:
        btn = FlatButton(
            parent,
            f"  {label}",
            lambda k=key: self._select_page(k),
            bg="transparent",
            hover_bg=PALETTE["bg_sidebar_hover"],
            fg=PALETTE["text_muted"],
            font=ui_font(13, "normal"),
            anchor="w",
            corner_radius=8,
            height=34,
        )
        btn.pack(fill="x", pady=1)
        self._nav_buttons[key] = btn
        self._page_titles[key] = (label, subtitle)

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
                    "on_profile_updated": self._sync_topbar_user,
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
        ServerSettingsDialog(self, self.url_var, self._on_server_url_changed)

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

    def _select_page(self, key: str) -> None:
        if not self._modules_mounted or key not in self._pages:
            return
        if key == "m10" and self._current_role != "QuanTriVien":
            return
        self._active_key = key
        for page_key, widget in self._pages.items():
            if page_key == key:
                widget.pack(fill="both", expand=True)
            else:
                widget.pack_forget()

        for btn_key, btn in self._nav_buttons.items():
            if btn_key == key:
                if btn_key == "m10":
                    btn.configure_style(bg=PALETTE["admin"], hover_bg=PALETTE["admin_hover"], fg="#FFFFFF")
                else:
                    btn.configure_style(bg=PALETTE["bg_sidebar_active"], hover_bg=PALETTE["bg_sidebar_active"], fg=PALETTE["text_main"])
                btn.configure(font=ui_font(13, "bold"))
            else:
                btn.configure_style(bg="transparent", hover_bg=PALETTE["bg_sidebar_hover"], fg=PALETTE["text_muted"])
                btn.configure(font=ui_font(13, "normal"))

        title, subtitle = self._page_titles.get(key, ("StudentLife", ""))
        self.page_title_lbl.configure(text=title)
        self.page_sub_lbl.configure(text=subtitle)

        if key == "m01" and self.get_token():
            try:
                self.m01.notebook.select(self.m01.profile_tab)
            except Exception:
                pass
        elif key == "m02" and self._current_role == "QuanTriVien":
            try:
                self.m02.notebook.select(self.m02.admin_tab)
                self.m02.load_admin_list()
            except Exception:
                pass

    def _sync_topbar_user(self, user: dict | None) -> None:
        if not isinstance(user, dict):
            return
        self._current_user = user
        name = user.get("HoTen") or user.get("Email") or "Người dùng"
        role = user.get("VaiTro") or "SinhVien"
        self._current_role = role
        initials = "".join(part[0] for part in name.split()[:2]).upper() or "SV"
        self.avatar_lbl.configure(
            text=initials,
            fg_color=PALETTE["admin"] if role == "QuanTriVien" else PALETTE["primary"],
        )
        role_text = "Quản trị viên" if role == "QuanTriVien" else "Sinh viên"
        self.user_lbl.configure(text=name)
        self.user_role_sub.configure(text=role_text)

        chain = user.get("community_chain") or []
        if role == "QuanTriVien" and self._current_portal == "admin":
            self.context_pill.configure(text="Cổng Quản trị", fg_color=PALETTE["admin_soft"], text_color=PALETTE["admin"])
        elif chain:
            lop_name = chain[-1].get("TenCongDong", "")
            self.context_pill.configure(text=lop_name, fg_color=PALETTE["bg_subtle"], text_color=PALETTE["text_muted"])
        else:
            self.context_pill.configure(text="Sinh viên", fg_color=PALETTE["bg_subtle"], text_color=PALETTE["text_muted"])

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
        if preferred_page == "m10":
            self._current_portal = "admin"
        elif preferred_page == "m08":
            self._current_portal = "student"

        self._sync_topbar_user(user)
        role = user.get("VaiTro") or "SinhVien"

        if role == "QuanTriVien":
            pack_kwargs = {"fill": "x", "pady": (0, 8)}
            if self._first_nav_header is not None:
                pack_kwargs["before"] = self._first_nav_header
            self.admin_section.pack(**pack_kwargs)
        else:
            self.admin_section.pack_forget()

        self.auth_gate.pack_forget()
        self.workspace.pack(fill="both", expand=True)

        target_page = preferred_page or ("m10" if role == "QuanTriVien" else "m08")
        if target_page == "m10" and role != "QuanTriVien":
            target_page = "m08"
        self._select_page(target_page)
        self._notify_session_changed()

    def _notify_session_changed(self) -> None:
        if not self._modules_mounted:
            return
        for tab in self._pages.values():
            hook = getattr(tab, "on_session_changed", None)
            if callable(hook):
                try:
                    hook()
                except Exception:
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
                target=lambda: http_json(f"{base}/api/m01/auth/logout", "POST", {}, token=tok),
                daemon=True,
            ).start()

    def on_auth_logout(self) -> None:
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

    def check_server(self) -> None:
        url = self.get_server_url() + "/health"
        self.auth_gate.set_connection_badge("Đang kiểm tra máy chủ...", None)

        def worker() -> tuple[str, bool, str]:
            try:
                with urllib.request.urlopen(url, timeout=15) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                db_ok = (data.get("db_status") or {}).get("connected")
                tables = (data.get("db_status") or {}).get("tables", 18)
                short_txt = f"Server OK ({tables} bảng)" if db_ok else "Server OK"
                return f"Kết nối OK ({data.get('database')})", True, short_txt
            except Exception as exc:
                return f"Lỗi: {exc}", False, "Mất kết nối máy chủ"

        def apply(res: tuple[str, bool, str]) -> None:
            compat_txt, ok, badge_txt = res
            if self.winfo_exists():
                self.status_lbl.config(text=compat_txt)
                self.auth_gate.set_connection_badge(badge_txt, ok)
                self.ws_conn_badge.configure(
                    text=f"● {badge_txt}",
                    text_color=PALETTE["success"] if ok else PALETTE["danger"],
                )

        run_async_tk(self, worker, apply)


if __name__ == "__main__":
    app = MxhDesktopClient()
    app.mainloop()
