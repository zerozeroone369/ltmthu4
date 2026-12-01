"""
App Desktop Client (Python Tkinter — KHÔNG phải trang Web).
Giao diện Mạng xã hội Sinh viên gồm Cổng Đăng nhập (Sinh viên / Quản trị viên)
và Workspace Sidebar tích hợp đủ 10 Module (M1–M10) kết nối Server FastAPI + WebSocket.
"""
from __future__ import annotations

import inspect
import json
import os
import threading
import tkinter as tk
from tkinter import ttk
import urllib.request

from dotenv import load_dotenv

from client_ui import (
    PALETTE,
    UI_FONT,
    AuthGateFrame,
    FlatButton,
    ServerSettingsDialog,
    apply_social_theme,
    release_tk_variables,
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
        "MẠNG XÃ HỘI",
        [
            ("m08", "🏠  Bảng tin", "Bảng tin học thuật & cộng đồng"),
            ("m03", "📝  Bài viết & Bạn bè", "Chia sẻ bài viết, bình luận & kết bạn"),
            ("m09", "💬  Tin nhắn & Thông báo", "Trò chuyện trực tiếp & thông báo tức thì"),
        ],
    ),
    (
        "HỌC TẬP & NHÀ TRƯỜNG",
        [
            ("m04", "📚  Kho tài liệu", "Tài liệu môn học, đề thi & đánh giá sao"),
            ("m05", "❓  Hỏi đáp Q&A", "Thảo luận học thuật & giải đáp bài tập"),
            ("m06", "👥  Nhóm học tập", "Tìm kiếm & sinh hoạt nhóm theo môn"),
            ("m07", "🎓  Tin tức Campus", "Sự kiện, học bổng, thực tập & CLB"),
            ("m02", "🏫  Cây cộng đồng", "Cấu trúc Trường → Khoa → Ngành → Khóa → Lớp"),
        ],
    ),
    (
        "CÁ NHÂN",
        [
            ("m01", "👤  Hồ sơ & Bảo mật", "Thông tin cá nhân, đổi lớp & đổi mật khẩu"),
        ],
    ),
]

_ADMIN_NAV_ITEMS = [
    ("m10", "🛡️  Quản trị & Kiểm duyệt", "Quản lý tài khoản & xử lý báo cáo vi phạm"),
]


class MxhDesktopClient(tk.Tk):
    """Cửa sổ chính StudentLife Desktop Client với Auth Gate 2 cổng & Sidebar MXH."""

    def __init__(self):
        super().__init__()
        self.title("StudentLife — Mạng Xã Hội Sinh Viên")
        self.geometry("1220x780")
        self.minsize(960, 640)
        apply_social_theme(self)

        self.url_var = tk.StringVar(value=DEFAULT_SERVER)
        self.status_lbl = ttk.Label(self, text="Chưa kiểm tra")  # kept for compatibility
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
        self.workspace = tk.Frame(self, bg=PALETTE["bg_app"])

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
        topbar = tk.Frame(
            self.workspace,
            bg=PALETTE["bg_card"],
            height=58,
            highlightthickness=1,
            highlightbackground=PALETTE["border"],
            padx=18,
            pady=10,
        )
        topbar.pack(fill="x")

        left = tk.Frame(topbar, bg=PALETTE["bg_card"])
        left.pack(side="left")
        tk.Label(
            left,
            text="SL",
            bg=PALETTE["primary"],
            fg="#ffffff",
            font=(UI_FONT, 11, "bold"),
            padx=8,
            pady=4,
        ).pack(side="left")
        tk.Label(
            left,
            text="  StudentLife",
            bg=PALETTE["bg_card"],
            fg=PALETTE["text_main"],
            font=(UI_FONT, 13, "bold"),
        ).pack(side="left")
        self.context_pill = tk.Label(
            left,
            text="Không gian Sinh viên",
            bg=PALETTE["student_soft"],
            fg=PALETTE["primary"],
            font=(UI_FONT, 9, "bold"),
            padx=10,
            pady=3,
        )
        self.context_pill.pack(side="left", padx=12)

        right = tk.Frame(topbar, bg=PALETTE["bg_card"])
        right.pack(side="right")

        self.ws_conn_badge = tk.Label(
            right,
            text="● Server OK",
            bg=PALETTE["success_bg"],
            fg=PALETTE["success"],
            font=(UI_FONT, 9, "bold"),
            padx=9,
            pady=4,
            cursor="hand2",
        )
        self.ws_conn_badge.pack(side="left", padx=(0, 8))
        self.ws_conn_badge.bind("<Button-1>", lambda _e: self._open_server_settings())

        self.notif_btn = FlatButton(
            right,
            "🔔 Thông báo",
            self._open_notifications_page,
            bg=PALETTE["bg_subtle"],
            hover_bg="#e2e8f0",
            fg=PALETTE["text_main"],
            font=(UI_FONT, 9, "bold"),
            padx=10,
            pady=5,
            border_color=PALETTE["border_strong"],
        )
        self.notif_btn.pack(side="left", padx=(0, 8))

        self.avatar_lbl = tk.Label(
            right,
            text="SV",
            bg=PALETTE["primary"],
            fg="#ffffff",
            font=(UI_FONT, 9, "bold"),
            padx=8,
            pady=4,
            cursor="hand2",
        )
        self.avatar_lbl.pack(side="left")
        self.avatar_lbl.bind("<Button-1>", lambda _e: self._select_page("m01"))

        self.user_lbl = tk.Label(
            right,
            text="Chưa đăng nhập",
            bg=PALETTE["bg_card"],
            fg=PALETTE["text_main"],
            font=(UI_FONT, 10, "bold"),
            padx=8,
            cursor="hand2",
        )
        self.user_lbl.pack(side="left", padx=(2, 10))
        self.user_lbl.bind("<Button-1>", lambda _e: self._select_page("m01"))

        FlatButton(
            right,
            "Đăng xuất",
            self._handle_topbar_logout,
            bg=PALETTE["danger_bg"],
            hover_bg="#fecaca",
            fg=PALETTE["danger"],
            font=(UI_FONT, 9, "bold"),
            padx=11,
            pady=5,
        ).pack(side="left")

        body = tk.Frame(self.workspace, bg=PALETTE["bg_app"])
        body.pack(fill="both", expand=True)

        self.sidebar = tk.Frame(body, bg=PALETTE["bg_sidebar"], width=232, padx=10, pady=14)
        self.sidebar.pack(side="left", fill="y")
        self.sidebar.pack_propagate(False)

        self._build_sidebar_items()

        main_area = tk.Frame(body, bg=PALETTE["bg_app"], padx=16, pady=14)
        main_area.pack(side="left", fill="both", expand=True)

        page_hdr = tk.Frame(main_area, bg=PALETTE["bg_app"])
        page_hdr.pack(fill="x", pady=(0, 10))
        self.page_title_lbl = tk.Label(
            page_hdr,
            text="Bảng tin",
            bg=PALETTE["bg_app"],
            fg=PALETTE["text_main"],
            font=(UI_FONT, 16, "bold"),
        )
        self.page_title_lbl.pack(side="left")
        self.page_sub_lbl = tk.Label(
            page_hdr,
            text="",
            bg=PALETTE["bg_app"],
            fg=PALETTE["text_muted"],
            font=(UI_FONT, 10),
        )
        self.page_sub_lbl.pack(side="left", padx=12)

        self.content = tk.Frame(
            main_area,
            bg=PALETTE["bg_card"],
            highlightthickness=1,
            highlightbackground=PALETTE["border"],
        )
        self.content.pack(fill="both", expand=True)

    def _build_sidebar_items(self) -> None:
        self.admin_section = tk.Frame(self.sidebar, bg=PALETTE["bg_sidebar"])
        tk.Label(
            self.admin_section,
            text="QUẢN TRỊ HỆ THỐNG",
            bg=PALETTE["bg_sidebar"],
            fg="#a5b4fc",
            font=(UI_FONT, 8, "bold"),
            padx=10,
            pady=4,
        ).pack(anchor="w")
        for key, label, subtitle in _ADMIN_NAV_ITEMS:
            self._add_nav_button(self.admin_section, key, label, subtitle)

        for section_title, items in _NAV_GROUPS:
            tk.Label(
                self.sidebar,
                text=section_title,
                bg=PALETTE["bg_sidebar"],
                fg=PALETTE["text_light"],
                font=(UI_FONT, 8, "bold"),
                padx=10,
                pady=6,
            ).pack(anchor="w", pady=(8, 2))
            for key, label, subtitle in items:
                self._add_nav_button(self.sidebar, key, label, subtitle)

    def _add_nav_button(self, parent: tk.Frame, key: str, label: str, subtitle: str) -> None:
        btn = FlatButton(
            parent,
            label,
            lambda k=key: self._select_page(k),
            bg=PALETTE["bg_sidebar"],
            hover_bg=PALETTE["bg_sidebar_hover"],
            fg="#e2e8f0",
            font=(UI_FONT, 10, "bold"),
            padx=12,
            pady=8,
            anchor="w",
        )
        btn.pack(fill="x", pady=2)
        self._nav_buttons[key] = btn
        self._page_titles[key] = (label.split("  ", 1)[-1], subtitle)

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
                self.notif_btn.set_text(f"🔔 Thông báo ({count})")
                self.notif_btn.configure_style(
                    bg=PALETTE["danger_bg"],
                    hover_bg="#fecaca",
                    fg=PALETTE["danger"],
                    border_color="#fca5a5",
                )
            else:
                self.notif_btn.set_text("🔔 Thông báo")
                self.notif_btn.configure_style(
                    bg=PALETTE["bg_subtle"],
                    hover_bg="#e2e8f0",
                    fg=PALETTE["text_main"],
                    border_color=PALETTE["border_strong"],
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
        else:
            try:
                self.m09.tabs.select(self.m09.chat_tab)
                self.m09.target_type_var.set("Nhóm học" if target_type == "group" else "Cá nhân")
                self.m09.target_id_var.set(str(int(target_id)))
                self.m09.load_history()
            except Exception:
                pass

    def _open_notifications_page(self) -> None:
        if not self._modules_mounted:
            return
        self._select_page("m09")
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
                active_bg = PALETTE["admin"] if btn_key == "m10" else PALETTE["bg_sidebar_active"]
                btn.configure_style(bg=active_bg, hover_bg=active_bg, fg="#ffffff")
            else:
                btn.configure_style(bg=PALETTE["bg_sidebar"], hover_bg=PALETTE["bg_sidebar_hover"], fg="#e2e8f0")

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
            bg=PALETTE["admin"] if role == "QuanTriVien" else PALETTE["primary"],
        )
        role_text = "Quản trị viên" if role == "QuanTriVien" else "Sinh viên"
        self.user_lbl.configure(text=f"{name} ({role_text})")

        chain = user.get("community_chain") or []
        if role == "QuanTriVien" and self._current_portal == "admin":
            self.context_pill.configure(text="🛡️ Cổng Quản trị Hệ thống", bg=PALETTE["admin_soft"], fg=PALETTE["admin"])
        elif chain:
            lop_name = chain[-1].get("TenCongDong", "")
            self.context_pill.configure(text=f"🏫 {lop_name}", bg=PALETTE["student_soft"], fg=PALETTE["primary"])
        else:
            self.context_pill.configure(text="🎓 Không gian Sinh viên", bg=PALETTE["student_soft"], fg=PALETTE["primary"])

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
            self.admin_section.pack(fill="x", pady=(0, 8), before=self.sidebar.winfo_children()[1])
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
        self._update_notification_badge(0)
        try:
            if self.winfo_exists():
                self.user_lbl.configure(text="Chưa đăng nhập")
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
                    bg=PALETTE["success_bg"] if ok else PALETTE["danger_bg"],
                    fg=PALETTE["success"] if ok else PALETTE["danger"],
                )

        run_async_tk(self, worker, apply)


if __name__ == "__main__":
    app = MxhDesktopClient()
    app.mainloop()
