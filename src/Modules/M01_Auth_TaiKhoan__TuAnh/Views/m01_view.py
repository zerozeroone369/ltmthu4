"""Tkinter + CustomTkinter Desktop View cho M1: Tài khoản, Hồ sơ phân tách Sinh viên / Quản trị viên & OTP (Nguyễn Ngô Tú Anh)."""
from __future__ import annotations

import threading
import tkinter as tk
from tkinter import messagebox, ttk

import customtkinter as ctk

from client_ui import PALETTE, UI_FONT, release_tk_variables, ui_font
from src.Modules.M10_QuanTri_KiemDuyet__TuAnh.Views.m10_view import Module10View
from src.Shared.tcp_view_client import run_async_tk, tcp_command

_COMMUNITY_LEVELS = [
    ("Truong", "Trường"),
    ("Khoa", "Khoa"),
    ("Nganh", "Ngành"),
    ("KhoaHoc", "Khóa"),
    ("Lop", "Lớp"),
]
_PRIVACY_LABELS = {
    "ChiMinhToi": "Chỉ mình tôi",
    "BanBe": "Chỉ bạn bè",
    "CongDong": "Cộng đồng cùng trường",
}
_LABEL_TO_PRIVACY = {v: k for k, v in _PRIVACY_LABELS.items()}


class _CommunityCascadeSelector(ttk.Frame):
    """5-level cascading CongDong selector (Trường → Khoa → Ngành → Khóa → Lớp)."""

    def __init__(self, parent, get_server_url, on_error=None):
        super().__init__(parent)
        self._get_server_url = get_server_url
        self._on_error = on_error
        self._level_items: list[list[dict]] = [[] for _ in _COMMUNITY_LEVELS]
        self._vars: list[tk.StringVar] = []
        self._combos: list[ttk.Combobox] = []
        self._pending_chain_ids: list[int] = []
        self._auto_select: bool = True
        self._req_seq: int = 0
        self._dirty_by_user: bool = False

        for idx, (_, label) in enumerate(_COMMUNITY_LEVELS):
            row = idx // 2
            col = (idx % 2) * 2
            ttk.Label(self, text=f"{label}:").grid(row=row, column=col, sticky="w", padx=(0, 6), pady=4)
            var = tk.StringVar()
            combo = ttk.Combobox(self, textvariable=var, state="readonly", width=28)
            combo.grid(row=row, column=col + 1, sticky="ew", padx=(0, 14), pady=4)
            combo.bind("<<ComboboxSelected>>", lambda _e, level_idx=idx: self._on_select(level_idx))
            self._vars.append(var)
            self._combos.append(combo)

        self.columnconfigure(1, weight=1)
        self.columnconfigure(3, weight=1)

    def load_roots(self, preselect_chain_ids: list[int] | None = None, auto_select: bool = True) -> None:
        self._pending_chain_ids = list(preselect_chain_ids or [])
        self._auto_select = auto_select
        self._dirty_by_user = False
        self._req_seq += 1
        for lvl in range(len(_COMMUNITY_LEVELS)):
            self._level_items[lvl] = []
            self._vars[lvl].set("")
            self._combos[lvl]["values"] = []
        self._fetch_children(0, None, self._req_seq)

    def has_partial_selection(self) -> bool:
        """Return True if the user changed an upper level without picking a Lớp."""
        if not self._dirty_by_user:
            return False
        return self.get_selected_lop_id() is None

    def get_selected_lop_id(self) -> int | None:
        idx = len(_COMMUNITY_LEVELS) - 1
        sel = self._combos[idx].current()
        items = self._level_items[idx]
        if 0 <= sel < len(items):
            return int(items[sel]["MaCongDong"])
        return None

    def _on_select(self, level_idx: int) -> None:
        self._dirty_by_user = True
        self._pending_chain_ids = []
        for downstream in range(level_idx + 1, len(_COMMUNITY_LEVELS)):
            self._level_items[downstream] = []
            self._vars[downstream].set("")
            self._combos[downstream]["values"] = []

        if level_idx + 1 >= len(_COMMUNITY_LEVELS):
            return
        sel = self._combos[level_idx].current()
        if sel < 0 or sel >= len(self._level_items[level_idx]):
            return
        self._req_seq += 1
        parent_id = int(self._level_items[level_idx][sel]["MaCongDong"])
        self._fetch_children(level_idx + 1, parent_id, self._req_seq)

    def _fetch_children(self, level_idx: int, parent_id: int | None, req_seq: int) -> None:
        base = self._get_server_url()

        def worker():
            try:
                if parent_id is None:
                    status, data = tcp_command(base, "M02", "COMMUNITIES_ROOTS", retries=2)
                else:
                    status, data = tcp_command(base, "M02", "COMMUNITIES_CHILDREN", {"parent_id": parent_id}, retries=2)
                if status == 404 or "items" not in data:
                    payload = {} if parent_id is None else {"parent_id": parent_id}
                    status, data = tcp_command(base, "M01", "COMMUNITIES_CHILDREN", payload, retries=2)
                items = data.get("items", []) if status == 200 else []
                err_msg = None if status == 200 else data.get("detail", f"Mã lỗi {status}")
            except (OSError, ValueError) as exc:
                items = []
                err_msg = str(exc)

            def apply():
                if not self.winfo_exists() or req_seq != self._req_seq:
                    return
                if err_msg and self._on_error:
                    self._on_error(f"Không tải được danh sách cộng đồng: {err_msg}")
                self._apply_items(level_idx, items, req_seq)

            try:
                self.after(0, apply)
            except (tk.TclError, RuntimeError):
                pass

        threading.Thread(target=worker, daemon=True).start()

    def _apply_items(self, level_idx: int, items: list[dict], req_seq: int | None = None) -> None:
        self._level_items[level_idx] = items
        labels = [f"{it.get('TenCongDong', '')} ({it.get('KyHieu') or it['MaCongDong']})" for it in items]
        self._combos[level_idx]["values"] = labels
        if not items:
            self._vars[level_idx].set("")
            return

        chosen_idx: int | None = None
        if level_idx < len(self._pending_chain_ids):
            target_id = self._pending_chain_ids[level_idx]
            for i, it in enumerate(items):
                if int(it["MaCongDong"]) == int(target_id):
                    chosen_idx = i
                    break
        if chosen_idx is None and self._auto_select:
            chosen_idx = 0

        if chosen_idx is None:
            self._vars[level_idx].set("")
            return

        self._combos[level_idx].current(chosen_idx)
        if level_idx + 1 < len(_COMMUNITY_LEVELS):
            next_parent = int(items[chosen_idx]["MaCongDong"])
            self._fetch_children(level_idx + 1, next_parent, self._req_seq if req_seq is None else req_seq)


class _EmbeddedNotebookProxy:
    """Notebook-like adapter when Module01View runs inside the main CustomTkinter shell."""

    def __init__(self, view: "Module01View"):
        self._view = view

    def tabs(self) -> tuple[str, ...]:
        return (str(self._view.profile_tab), str(self._view.password_tab))

    def select(self, tab_id=None):
        if tab_id is None:
            return self._view._embedded_active_tab
        if tab_id in (self._view.password_tab, str(self._view.password_tab), "password"):
            self._view._switch_embedded_tab("password")
        else:
            self._view._switch_embedded_tab("profile")
        return self._view._embedded_active_tab

    def tab(self, _tab_id, **_kwargs):
        return None


class Module01View(ttk.Frame):
    """Màn hình Desktop cho M1 — Hồ sơ & Bảo mật tách biệt rõ cho Quản trị viên vs Sinh viên."""

    def __init__(
        self,
        parent,
        server_url: str = "127.0.0.1:9000",
        on_auth_success=None,
        get_server_url=None,
        on_logout=None,
        embedded_shell: bool = False,
        on_profile_updated=None,
    ):
        super().__init__(parent, padding=0 if embedded_shell else 12)
        self.server_url = server_url or "127.0.0.1:9000"
        self.on_auth_success = on_auth_success
        self._get_server_url_cb = get_server_url
        self.on_logout = on_logout
        self._embedded_shell = embedded_shell
        self._on_profile_updated = on_profile_updated
        self.access_token: str = ""
        self.current_user: dict | None = None
        self._admin_view = None
        self._embedded_active_tab: str = "profile"
        self._is_admin_profile: bool = False

        # Shared form state variables
        self.prof_name = tk.StringVar()
        self.prof_mssv = tk.StringVar()
        self.prof_phone = tk.StringVar()
        self.prof_avatar = tk.StringVar()
        self.prof_bio = tk.StringVar()
        self.prof_email_display = tk.StringVar()
        self.priv_sdt = tk.StringVar(value=_PRIVACY_LABELS["BanBe"])
        self.priv_email = tk.StringVar(value=_PRIVACY_LABELS["CongDong"])
        self.priv_post = tk.StringVar(value=_PRIVACY_LABELS["CongDong"])
        self.login_email = tk.StringVar()
        self.login_pw = tk.StringVar()
        self.login_show_pw = tk.BooleanVar(value=False)
        self.reg_name = tk.StringVar()
        self.reg_email = tk.StringVar()
        self.reg_mssv = tk.StringVar()
        self.reg_phone = tk.StringVar()
        self.reg_pw = tk.StringVar()
        self.reg_pw2 = tk.StringVar()
        self.fp_email = tk.StringVar()
        self.fp_otp = tk.StringVar()
        self.fp_new_pw = tk.StringVar()
        self.cp_old = tk.StringVar()
        self.cp_new = tk.StringVar()
        self.cp_new2 = tk.StringVar()
        self.cp_show_pw = tk.BooleanVar(value=False)

        if self._embedded_shell:
            self._build_embedded_layout()
        else:
            self._build_standalone_layout()
        self._refresh_session_ui()

    def destroy(self) -> None:
        release_tk_variables(self)
        super().destroy()

    def get_server_url(self) -> str:
        if callable(self._get_server_url_cb):
            val = (self._get_server_url_cb() or "").strip().rstrip("/")
            if val:
                return val
        widget = self.master
        while widget is not None:
            master_var = getattr(widget, "url_var", None)
            if master_var is not None:
                val = master_var.get().strip().rstrip("/")
                if val:
                    return val
            widget = getattr(widget, "master", None)
        return self.server_url.strip().rstrip("/")

    def get_token(self) -> str:
        return self.access_token

    def _set_status(self, message: str, is_error: bool = False) -> None:
        color = PALETTE["danger"] if is_error else PALETTE["success"]
        try:
            if not self.winfo_exists():
                return
            if isinstance(self.feedback_lbl, ctk.CTkLabel):
                self.feedback_lbl.configure(text=message, text_color=color)
            else:
                self.feedback_lbl.config(text=message, foreground=color)
        except tk.TclError:
            pass

    def _run_async(self, fn, on_done) -> None:
        run_async_tk(self, fn, on_done)

    # =========================================================================
    # SHELLS: EMBEDDED (CUSTOMTKINTER) vs STANDALONE (6-TAB NOTEBOOK)
    # =========================================================================
    def _build_embedded_layout(self) -> None:
        # Compatibility hidden labels referenced by _refresh_session_ui
        self.session_lbl = ttk.Label(self, text="Trạng thái: Chưa đăng nhập")
        self.logout_btn = ttk.Button(self, text="Đăng xuất", command=self._handle_logout)

        root_bg = ctk.CTkFrame(self, fg_color=PALETTE["bg_canvas"], corner_radius=0)
        root_bg.pack(fill="both", expand=True)

        bar = ctk.CTkFrame(root_bg, fg_color="#FFFFFF", corner_radius=0)
        bar.pack(fill="x")
        bar_in = ctk.CTkFrame(bar, fg_color="transparent")
        bar_in.pack(fill="x", padx=22, pady=10)

        self.tab_segment = ctk.CTkSegmentedButton(
            bar_in,
            values=["Hồ sơ & Riêng tư", "Đổi mật khẩu"],
            command=self._on_embedded_segment,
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
        self.tab_segment.set("Hồ sơ & Riêng tư")
        self.tab_segment.pack(side="left")

        self.feedback_lbl = ctk.CTkLabel(
            bar_in,
            text="",
            font=ui_font(11, "bold"),
            text_color=PALETTE["success"],
            anchor="e",
        )
        self.feedback_lbl.pack(side="right", padx=(12, 0))
        ctk.CTkFrame(bar, fg_color=PALETTE["border"], height=1, corner_radius=0).pack(fill="x")

        stage = ctk.CTkFrame(root_bg, fg_color=PALETTE["bg_canvas"], corner_radius=0)
        stage.pack(fill="both", expand=True)

        self.login_tab = ctk.CTkFrame(stage, fg_color=PALETTE["bg_canvas"])
        self.register_tab = ctk.CTkFrame(stage, fg_color=PALETTE["bg_canvas"])
        self.forgot_tab = ctk.CTkFrame(stage, fg_color=PALETTE["bg_canvas"])
        self.profile_tab = ctk.CTkFrame(stage, fg_color=PALETTE["bg_canvas"], corner_radius=0)
        self.password_tab = ctk.CTkFrame(stage, fg_color=PALETTE["bg_canvas"], corner_radius=0)
        self.admin_tab = ctk.CTkFrame(stage, fg_color=PALETTE["bg_canvas"])
        self.notebook = _EmbeddedNotebookProxy(self)

        self._build_profile_tab()
        self._build_password_tab()
        self._switch_embedded_tab("profile")

    def _on_embedded_segment(self, label: str) -> None:
        if label == "Đổi mật khẩu":
            self._switch_embedded_tab("password")
        else:
            self._switch_embedded_tab("profile")

    def _switch_embedded_tab(self, tab_key: str) -> None:
        self._embedded_active_tab = tab_key
        if tab_key == "password":
            self.profile_tab.pack_forget()
            self.password_tab.pack(fill="both", expand=True)
            try:
                self.tab_segment.set("Đổi mật khẩu")
            except Exception:
                pass
        else:
            self.password_tab.pack_forget()
            self.profile_tab.pack(fill="both", expand=True)
            lbl = "Thông tin Quản trị" if self._is_admin_profile else "Hồ sơ & Riêng tư"
            try:
                self.tab_segment.set(lbl)
            except Exception:
                pass

    def _build_standalone_layout(self) -> None:
        hdr = ttk.Frame(self)
        hdr.pack(fill="x", pady=(0, 8))

        title_box = ttk.Frame(hdr)
        title_box.pack(side="left", fill="x", expand=True)
        ttk.Label(
            title_box,
            text="M1: Tài khoản, Hồ sơ, Riêng tư & Quên mật khẩu (OTP)",
            font=("Segoe UI", 12, "bold"),
        ).pack(anchor="w")
        self.session_lbl = ttk.Label(
            title_box,
            text="Trạng thái: Chưa đăng nhập",
            foreground="#475569",
        )
        self.session_lbl.pack(anchor="w")

        self.logout_btn = ttk.Button(hdr, text="Đăng xuất", command=self._handle_logout, state="disabled")
        self.logout_btn.pack(side="right")

        self.feedback_lbl = ttk.Label(self, text="", wraplength=860)
        self.feedback_lbl.pack(fill="x", pady=(0, 6))

        self.notebook = ttk.Notebook(self)
        self.notebook.pack(fill="both", expand=True)

        self.login_tab = ttk.Frame(self.notebook, padding=14)
        self.register_tab = ttk.Frame(self.notebook, padding=14)
        self.forgot_tab = ttk.Frame(self.notebook, padding=14)
        self.profile_tab = ttk.Frame(self.notebook)
        self.password_tab = ttk.Frame(self.notebook)
        self.admin_tab = ttk.Frame(self.notebook, padding=6)

        self.notebook.add(self.login_tab, text="Đăng nhập")
        self.notebook.add(self.register_tab, text="Đăng ký")
        self.notebook.add(self.forgot_tab, text="Quên mật khẩu (OTP)")
        self.notebook.add(self.profile_tab, text="Hồ sơ & Riêng tư")
        self.notebook.add(self.password_tab, text="Đổi mật khẩu")
        self.notebook.add(self.admin_tab, text="Quản trị Admin (M10)")

        self._build_login_tab()
        self._build_register_tab()
        self._build_forgot_tab()
        self._build_profile_tab()
        self._build_password_tab()
        self._build_admin_tab()

    # =========================================================================
    # STANDALONE AUTH TABS (ONLY USED WHEN RUNNING M01 STANDALONE)
    # =========================================================================
    def _build_login_tab(self) -> None:
        box = ttk.LabelFrame(self.login_tab, text="Đăng nhập hệ thống", padding=14)
        box.pack(anchor="nw", fill="x")

        ttk.Label(box, text="Email sinh viên / Admin:").grid(row=0, column=0, sticky="w", pady=5)
        ttk.Entry(box, textvariable=self.login_email, width=42).grid(row=0, column=1, sticky="w", padx=8, pady=5)

        ttk.Label(box, text="Mật khẩu:").grid(row=1, column=0, sticky="w", pady=5)
        self.login_pw_entry = ttk.Entry(box, textvariable=self.login_pw, width=42, show="*")
        self.login_pw_entry.grid(row=1, column=1, sticky="w", padx=8, pady=5)

        ttk.Checkbutton(
            box,
            text="Hiện mật khẩu",
            variable=self.login_show_pw,
            command=lambda: self.login_pw_entry.config(show="" if self.login_show_pw.get() else "*"),
        ).grid(row=1, column=2, sticky="w")

        ttk.Button(box, text="Đăng nhập", command=self._handle_login).grid(row=2, column=1, sticky="w", padx=8, pady=(10, 2))

    def _build_register_tab(self) -> None:
        box = ttk.LabelFrame(self.register_tab, text="Đăng ký tài khoản Sinh viên theo Lớp", padding=12)
        box.pack(fill="x", anchor="nw")

        fields = [
            ("Họ và tên (*):", self.reg_name, False),
            ("Email (*):", self.reg_email, False),
            ("Mã sinh viên (MSSV):", self.reg_mssv, False),
            ("Số điện thoại:", self.reg_phone, False),
            ("Mật khẩu (*):", self.reg_pw, True),
            ("Xác nhận mật khẩu (*):", self.reg_pw2, True),
        ]
        for idx, (lbl, var, secret) in enumerate(fields):
            r = idx // 2
            c = (idx % 2) * 2
            ttk.Label(box, text=lbl).grid(row=r, column=c, sticky="w", pady=4)
            ttk.Entry(box, textvariable=var, width=28, show="*" if secret else "").grid(
                row=r, column=c + 1, sticky="ew", padx=(6, 16), pady=4
            )

        comm_frame = ttk.LabelFrame(self.register_tab, text="Chọn Cộng đồng 5 Cấp (Trường → Lớp)", padding=10)
        comm_frame.pack(fill="x", pady=(10, 6))
        self.reg_cascade = _CommunityCascadeSelector(
            comm_frame, self.get_server_url, on_error=lambda msg: self._set_status(msg, True)
        )
        self.reg_cascade.pack(fill="x")

        btns = ttk.Frame(self.register_tab)
        btns.pack(fill="x", pady=6)
        ttk.Button(btns, text="Tải danh sách Trường/Lớp", command=lambda: self.reg_cascade.load_roots()).pack(side="left")
        ttk.Button(btns, text="Đăng ký tài khoản", command=self._handle_register).pack(side="left", padx=10)
        self.after(250, self.reg_cascade.load_roots)

    def _build_forgot_tab(self) -> None:
        step1 = ttk.LabelFrame(self.forgot_tab, text="Bước 1: Yêu cầu mã OTP 6 số", padding=12)
        step1.pack(fill="x", anchor="nw")
        ttk.Label(step1, text="Email đã đăng ký:").grid(row=0, column=0, sticky="w", pady=4)
        ttk.Entry(step1, textvariable=self.fp_email, width=40).grid(row=0, column=1, padx=8, pady=4)
        ttk.Button(step1, text="Gửi mã OTP", command=self._handle_request_otp).grid(row=0, column=2, padx=4)
        self.otp_hint_lbl = ttk.Label(step1, text="", foreground="#1d4ed8")
        self.otp_hint_lbl.grid(row=1, column=0, columnspan=3, sticky="w", pady=(4, 0))

        step2 = ttk.LabelFrame(self.forgot_tab, text="Bước 2: Xác nhận OTP & Đặt mật khẩu mới", padding=12)
        step2.pack(fill="x", anchor="nw", pady=(12, 0))
        ttk.Label(step2, text="Mã OTP (6 số):").grid(row=0, column=0, sticky="w", pady=4)
        ttk.Entry(step2, textvariable=self.fp_otp, width=18).grid(row=0, column=1, sticky="w", padx=8, pady=4)
        ttk.Label(step2, text="Mật khẩu mới:").grid(row=1, column=0, sticky="w", pady=4)
        ttk.Entry(step2, textvariable=self.fp_new_pw, width=32, show="*").grid(row=1, column=1, sticky="w", padx=8, pady=4)
        ttk.Button(step2, text="Đặt lại mật khẩu", command=self._handle_reset_pw).grid(row=2, column=1, sticky="w", padx=8, pady=8)

    def _build_admin_tab(self) -> None:
        try:
            self._admin_view = Module10View(
                self.admin_tab,
                server_url=self.get_server_url(),
                get_token=self.get_token,
                get_server_url=self.get_server_url,
            )
            self._admin_view.pack(fill="both", expand=True)
        except (tk.TclError, RuntimeError) as exc:
            ttk.Label(self.admin_tab, text=f"Không thể nạp giao diện Admin M10: {exc}", foreground="#dc2626").pack(
                anchor="w", padx=12, pady=12
            )

    # =========================================================================
    # DUAL-ROLE PROFILE TAB (ADMIN EXECUTIVE PANEL vs STUDENT SOCIAL PROFILE)
    # =========================================================================
    def _styled_entry(self, parent, *, textvariable: tk.StringVar, placeholder: str = "", show: str = "", state: str = "normal") -> ctk.CTkEntry:
        return ctk.CTkEntry(
            parent,
            textvariable=textvariable,
            placeholder_text=placeholder,
            show=show,
            state=state,
            height=36,
            corner_radius=9,
            fg_color=PALETTE["bg_subtle"] if state == "normal" else "#ECEEF2",
            border_width=1,
            border_color=PALETTE["border"],
            text_color=PALETTE["text_main"] if state == "normal" else PALETTE["text_muted"],
            font=ui_font(12),
        )

    def _build_profile_tab(self) -> None:
        scroll = ctk.CTkScrollableFrame(
            self.profile_tab,
            fg_color=PALETTE["bg_canvas"],
            corner_radius=0,
            scrollbar_button_color=PALETTE["border_strong"],
        )
        scroll.pack(fill="both", expand=True, padx=22, pady=16)

        # ---- A. DEDICATED ADMIN ACCOUNT PANEL (NO STUDENT/CLASS/PRIVACY FIELDS!) ----
        self.admin_profile_panel = ctk.CTkFrame(scroll, fg_color="transparent")

        # Executive Midnight Slate Identity Card
        adm_hero = ctk.CTkFrame(
            self.admin_profile_panel,
            fg_color=PALETTE["admin_sidebar"],
            corner_radius=14,
            border_width=1,
            border_color=PALETTE["admin_sidebar_border"],
        )
        adm_hero.pack(fill="x", pady=(0, 14))
        ah_in = ctk.CTkFrame(adm_hero, fg_color="transparent")
        ah_in.pack(fill="x", padx=20, pady=18)

        self.adm_avatar_lbl = ctk.CTkLabel(
            ah_in,
            text="QT",
            fg_color=PALETTE["admin_accent"],
            text_color="#FFFFFF",
            font=ui_font(18, "bold"),
            corner_radius=999,
            width=54,
            height=54,
        )
        self.adm_avatar_lbl.pack(side="left", padx=(0, 16))

        ah_meta = ctk.CTkFrame(ah_in, fg_color="transparent")
        ah_meta.pack(side="left", fill="x", expand=True)
        ah_top = ctk.CTkFrame(ah_meta, fg_color="transparent")
        ah_top.pack(fill="x")
        self.adm_hero_name = ctk.CTkLabel(
            ah_top,
            text="Quản trị viên Hệ thống",
            font=ui_font(17, "bold"),
            text_color="#FFFFFF",
        )
        self.adm_hero_name.pack(side="left")
        ctk.CTkLabel(
            ah_top,
            text="QUẢN TRỊ VIÊN",
            font=ui_font(10, "bold"),
            fg_color="#1E3A8A",
            text_color="#BFDBFE",
            corner_radius=999,
            padx=10,
            pady=3,
        ).pack(side="left", padx=(10, 0))

        self.adm_hero_email = ctk.CTkLabel(
            ah_meta,
            text="admin@studentlife.edu.vn",
            font=ui_font(12),
            text_color=PALETTE["admin_text_muted"],
            anchor="w",
        )
        self.adm_hero_email.pack(anchor="w", pady=(3, 6))

        ah_pills = ctk.CTkFrame(ah_meta, fg_color="transparent")
        ah_pills.pack(anchor="w")
        ctk.CTkLabel(
            ah_pills,
            text="Phạm vi: Toàn hệ thống (M01–M10)",
            font=ui_font(11, "bold"),
            fg_color=PALETTE["admin_sidebar_card"],
            text_color="#CBD5E1",
            corner_radius=999,
            padx=10,
            pady=3,
        ).pack(side="left", padx=(0, 8))
        ctk.CTkLabel(
            ah_pills,
            text="● Phiên hoạt động",
            font=ui_font(11, "bold"),
            fg_color="#052E16",
            text_color="#4ADE80",
            corner_radius=999,
            padx=10,
            pady=3,
        ).pack(side="left")

        # 2-Column Admin Details: Info Form (Left) + Privileges & Session Card (Right)
        adm_cols = ctk.CTkFrame(self.admin_profile_panel, fg_color="transparent")
        adm_cols.pack(fill="x")
        adm_cols.grid_columnconfigure(0, weight=7, uniform="adm_prof")
        adm_cols.grid_columnconfigure(1, weight=5, uniform="adm_prof")

        adm_form_card = ctk.CTkFrame(
            adm_cols,
            fg_color="#FFFFFF",
            corner_radius=14,
            border_width=1,
            border_color=PALETTE["border"],
        )
        adm_form_card.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        af_in = ctk.CTkFrame(adm_form_card, fg_color="transparent")
        af_in.pack(fill="both", expand=True, padx=18, pady=16)

        ctk.CTkLabel(
            af_in,
            text="Thông tin định danh Quản trị viên",
            font=ui_font(14, "bold"),
            text_color=PALETTE["text_main"],
        ).pack(anchor="w", pady=(0, 4))
        ctk.CTkLabel(
            af_in,
            text="Tài khoản quản trị độc lập với sinh viên, không gắn MSSV hay lớp sinh hoạt.",
            font=ui_font(11),
            text_color=PALETTE["text_light"],
        ).pack(anchor="w", pady=(0, 14))

        for lbl, var, state in (
            ("Email quản trị (định danh đăng nhập)", self.prof_email_display, "disabled"),
            ("Họ tên hiển thị (*)", self.prof_name, "normal"),
            ("Số điện thoại liên hệ", self.prof_phone, "normal"),
            ("URL Ảnh đại diện", self.prof_avatar, "normal"),
            ("Ghi chú vai trò / Bộ phận phụ trách", self.prof_bio, "normal"),
        ):
            ctk.CTkLabel(af_in, text=lbl, font=ui_font(11, "bold"), text_color=PALETTE["text_muted"]).pack(
                anchor="w", pady=(0, 4)
            )
            self._styled_entry(af_in, textvariable=var, state=state).pack(fill="x", pady=(0, 10))

        adm_btns = ctk.CTkFrame(af_in, fg_color="transparent")
        adm_btns.pack(fill="x", pady=(6, 0))
        ctk.CTkButton(
            adm_btns,
            text="Lưu hồ sơ quản trị",
            command=self._handle_save_profile,
            fg_color=PALETTE["admin"],
            hover_color=PALETTE["admin_hover"],
            text_color="#FFFFFF",
            font=ui_font(12, "bold"),
            corner_radius=9,
            height=36,
            width=150,
        ).pack(side="left", padx=(0, 8))
        ctk.CTkButton(
            adm_btns,
            text="Tải lại",
            command=self._handle_refresh_profile,
            fg_color=PALETTE["bg_subtle"],
            hover_color=PALETTE["bg_hover"],
            text_color=PALETTE["text_main"],
            border_width=1,
            border_color=PALETTE["border"],
            font=ui_font(12),
            corner_radius=9,
            height=36,
            width=82,
        ).pack(side="left")

        # Right Column: Admin Privileges & Quick Security Actions
        adm_priv_card = ctk.CTkFrame(
            adm_cols,
            fg_color="#FFFFFF",
            corner_radius=14,
            border_width=1,
            border_color=PALETTE["border"],
        )
        adm_priv_card.grid(row=0, column=1, sticky="nsew")
        ap_in = ctk.CTkFrame(adm_priv_card, fg_color="transparent")
        ap_in.pack(fill="both", expand=True, padx=18, pady=16)

        ctk.CTkLabel(
            ap_in,
            text="Quyền hạn điều hành đang bật",
            font=ui_font(14, "bold"),
            text_color=PALETTE["text_main"],
        ).pack(anchor="w", pady=(0, 12))

        privileges = [
            ("Kiểm duyệt vi phạm (M10)", "Xem nội dung gốc bị báo cáo, ẩn/xóa nội dung và khóa tài khoản vi phạm."),
            ("Quản trị Tài khoản (M10)", "Khóa, mở khóa, cấp hoặc thu hồi quyền Quản trị viên."),
            ("Cộng đồng 5 cấp (M02)", "Thêm, sửa, tạm ngưng và xóa vĩnh viễn đơn vị Trường → Lớp."),
            ("Tin tức Campus (M07)", "Đăng thông báo toàn trường và ủy quyền chuyên mục cho sinh viên."),
        ]
        for idx, (ptitle, pdesc) in enumerate(privileges):
            if idx > 0:
                ctk.CTkFrame(ap_in, fg_color=PALETTE["border"], height=1).pack(fill="x", pady=8)
            row = ctk.CTkFrame(ap_in, fg_color="transparent")
            row.pack(fill="x")
            ctk.CTkLabel(row, text="●", font=ui_font(10, "bold"), text_color=PALETTE["admin_accent"], width=16).pack(
                side="left", anchor="n", pady=(2, 0)
            )
            col = ctk.CTkFrame(row, fg_color="transparent")
            col.pack(side="left", fill="x", expand=True)
            ctk.CTkLabel(col, text=ptitle, font=ui_font(12, "bold"), text_color=PALETTE["text_main"]).pack(anchor="w")
            ctk.CTkLabel(
                col,
                text=pdesc,
                font=ui_font(11),
                text_color=PALETTE["text_muted"],
                wraplength=280,
                justify="left",
            ).pack(anchor="w", pady=(1, 0))

        ctk.CTkFrame(ap_in, fg_color=PALETTE["border"], height=1).pack(fill="x", pady=(14, 12))
        ctk.CTkButton(
            ap_in,
            text="Đổi mật khẩu tài khoản Admin",
            command=lambda: self.notebook.select(self.password_tab),
            fg_color=PALETTE["admin_soft"],
            hover_color="#DBEAFE",
            text_color=PALETTE["admin_accent"],
            font=ui_font(12, "bold"),
            corner_radius=9,
            height=34,
        ).pack(fill="x", pady=(0, 8))
        ctk.CTkButton(
            ap_in,
            text="Đăng xuất phiên Quản trị",
            command=self._handle_logout,
            fg_color=PALETTE["danger_bg"],
            hover_color="#FEE2E2",
            text_color=PALETTE["danger"],
            font=ui_font(12, "bold"),
            corner_radius=9,
            height=34,
        ).pack(fill="x")

        # ---- B. STUDENT PROFILE & CLASS / PRIVACY PANEL ----
        self.student_profile_panel = ctk.CTkFrame(scroll, fg_color="transparent")

        sv_hero = ctk.CTkFrame(
            self.student_profile_panel,
            fg_color="#FFFFFF",
            corner_radius=14,
            border_width=1,
            border_color=PALETTE["border"],
        )
        sv_hero.pack(fill="x", pady=(0, 12))
        sh_in = ctk.CTkFrame(sv_hero, fg_color="transparent")
        sh_in.pack(fill="x", padx=18, pady=14)

        self.sv_avatar_lbl = ctk.CTkLabel(
            sh_in,
            text="SV",
            fg_color=PALETTE["student_accent"],
            text_color="#FFFFFF",
            font=ui_font(16, "bold"),
            corner_radius=999,
            width=48,
            height=48,
        )
        self.sv_avatar_lbl.pack(side="left", padx=(0, 14))

        sh_meta = ctk.CTkFrame(sh_in, fg_color="transparent")
        sh_meta.pack(side="left", fill="x", expand=True)
        sh_top = ctk.CTkFrame(sh_meta, fg_color="transparent")
        sh_top.pack(fill="x")
        self.sv_hero_name = ctk.CTkLabel(sh_top, text="Sinh viên", font=ui_font(16, "bold"), text_color=PALETTE["text_main"])
        self.sv_hero_name.pack(side="left")
        ctk.CTkLabel(
            sh_top,
            text="SINH VIÊN",
            font=ui_font(9, "bold"),
            fg_color=PALETTE["student_soft"],
            text_color=PALETTE["student_text"],
            corner_radius=999,
            padx=9,
            pady=2,
        ).pack(side="left", padx=(10, 0))

        self.prof_chain_lbl = ctk.CTkLabel(
            sh_meta,
            text="Chuỗi cộng đồng: (Chưa gắn lớp)",
            font=ui_font(12),
            text_color=PALETTE["student_accent"],
            anchor="w",
        )
        self.prof_chain_lbl.pack(anchor="w", pady=(3, 0))

        # Student Personal Info Card
        info_card = ctk.CTkFrame(
            self.student_profile_panel,
            fg_color="#FFFFFF",
            corner_radius=14,
            border_width=1,
            border_color=PALETTE["border"],
        )
        info_card.pack(fill="x", pady=(0, 12))
        ic_in = ctk.CTkFrame(info_card, fg_color="transparent")
        ic_in.pack(fill="x", padx=18, pady=14)

        ctk.CTkLabel(ic_in, text="Thông tin cá nhân Sinh viên", font=ui_font(14, "bold"), text_color=PALETTE["text_main"]).pack(
            anchor="w", pady=(0, 10)
        )

        grid_in = ctk.CTkFrame(ic_in, fg_color="transparent")
        grid_in.pack(fill="x")
        grid_in.grid_columnconfigure(0, weight=1)
        grid_in.grid_columnconfigure(1, weight=1)

        sv_pairs = [
            ("Họ tên (*)", self.prof_name, 0, 0),
            ("Mã sinh viên (MSSV)", self.prof_mssv, 0, 1),
            ("Số điện thoại", self.prof_phone, 1, 0),
            ("URL Ảnh đại diện", self.prof_avatar, 1, 1),
        ]
        for lbl, var, r, c in sv_pairs:
            cell = ctk.CTkFrame(grid_in, fg_color="transparent")
            cell.grid(row=r, column=c, sticky="ew", padx=(0, 10) if c == 0 else (10, 0), pady=(0, 8))
            ctk.CTkLabel(cell, text=lbl, font=ui_font(11, "bold"), text_color=PALETTE["text_muted"]).pack(anchor="w", pady=(0, 3))
            self._styled_entry(cell, textvariable=var).pack(fill="x")

        ctk.CTkLabel(ic_in, text="Giới thiệu bản thân", font=ui_font(11, "bold"), text_color=PALETTE["text_muted"]).pack(
            anchor="w", pady=(2, 3)
        )
        self._styled_entry(ic_in, textvariable=self.prof_bio).pack(fill="x")

        # Student 5-Level Class Change Card
        cls_card = ctk.CTkFrame(
            self.student_profile_panel,
            fg_color="#FFFFFF",
            corner_radius=14,
            border_width=1,
            border_color=PALETTE["border"],
        )
        cls_card.pack(fill="x", pady=(0, 12))
        cc_in = ctk.CTkFrame(cls_card, fg_color="transparent")
        cc_in.pack(fill="x", padx=18, pady=14)
        ctk.CTkLabel(
            cc_in,
            text="Chuyển lớp sinh hoạt (Cộng đồng 5 cấp)",
            font=ui_font(14, "bold"),
            text_color=PALETTE["text_main"],
        ).pack(anchor="w", pady=(0, 8))

        self.prof_cascade_err_lbl = ttk.Label(cc_in, text="", foreground="#dc2626")
        self.prof_cascade = _CommunityCascadeSelector(
            cc_in,
            self.get_server_url,
            on_error=lambda msg: self.prof_cascade_err_lbl.config(text=msg),
        )
        self.prof_cascade.pack(fill="x")
        self.prof_cascade_err_lbl.pack(anchor="w", pady=(2, 0))

        # Student Privacy Card
        priv_card = ctk.CTkFrame(
            self.student_profile_panel,
            fg_color="#FFFFFF",
            corner_radius=14,
            border_width=1,
            border_color=PALETTE["border"],
        )
        priv_card.pack(fill="x", pady=(0, 12))
        pc_in = ctk.CTkFrame(priv_card, fg_color="transparent")
        pc_in.pack(fill="x", padx=18, pady=14)
        ctk.CTkLabel(pc_in, text="Quyền riêng tư hiển thị", font=ui_font(14, "bold"), text_color=PALETTE["text_main"]).pack(
            anchor="w", pady=(0, 10)
        )
        p_row = ctk.CTkFrame(pc_in, fg_color="transparent")
        p_row.pack(fill="x")
        for col_idx, (lbl, var) in enumerate(
            [("Số điện thoại", self.priv_sdt), ("Email sinh viên", self.priv_email), ("Ai xem bài viết", self.priv_post)]
        ):
            p_row.grid_columnconfigure(col_idx, weight=1)
            p_cell = ctk.CTkFrame(p_row, fg_color="transparent")
            p_cell.grid(row=0, column=col_idx, sticky="ew", padx=(0, 12) if col_idx < 2 else (0, 0))
            ctk.CTkLabel(p_cell, text=lbl, font=ui_font(11, "bold"), text_color=PALETTE["text_muted"]).pack(anchor="w", pady=(0, 4))
            ttk.Combobox(p_cell, textvariable=var, values=list(_PRIVACY_LABELS.values()), state="readonly").pack(fill="x")

        sv_btns = ctk.CTkFrame(self.student_profile_panel, fg_color="transparent")
        sv_btns.pack(fill="x")
        ctk.CTkButton(
            sv_btns,
            text="Lưu hồ sơ & Riêng tư",
            command=self._handle_save_profile,
            fg_color=PALETTE["student_accent"],
            hover_color=PALETTE["accent_hover"],
            text_color="#FFFFFF",
            font=ui_font(12, "bold"),
            corner_radius=9,
            height=36,
            width=164,
        ).pack(side="left", padx=(0, 10))
        ctk.CTkButton(
            sv_btns,
            text="Tải lại hồ sơ",
            command=self._handle_refresh_profile,
            fg_color="#FFFFFF",
            hover_color=PALETTE["bg_hover"],
            text_color=PALETTE["text_main"],
            border_width=1,
            border_color=PALETTE["border"],
            font=ui_font(12),
            corner_radius=9,
            height=36,
            width=110,
        ).pack(side="left")

        # Default pack student view until role is populated
        self.student_profile_panel.pack(fill="both", expand=True)

    def _build_password_tab(self) -> None:
        wrap = ctk.CTkFrame(self.password_tab, fg_color=PALETTE["bg_canvas"], corner_radius=0)
        wrap.pack(fill="both", expand=True, padx=24, pady=20)

        card = ctk.CTkFrame(
            wrap,
            fg_color="#FFFFFF",
            corner_radius=14,
            border_width=1,
            border_color=PALETTE["border"],
            width=500,
        )
        card.pack(anchor="nw")

        inner = ctk.CTkFrame(card, fg_color="transparent")
        inner.pack(fill="both", expand=True, padx=22, pady=20)

        self.pw_card_title = ctk.CTkLabel(
            inner,
            text="Đổi mật khẩu tài khoản",
            font=ui_font(16, "bold"),
            text_color=PALETTE["text_main"],
        )
        self.pw_card_title.pack(anchor="w", pady=(0, 4))
        ctk.CTkLabel(
            inner,
            text="Sử dụng mật khẩu tối thiểu 6 ký tự và không chia sẻ cho người khác.",
            font=ui_font(12),
            text_color=PALETTE["text_muted"],
        ).pack(anchor="w", pady=(0, 16))

        self._cp_entries: list[ctk.CTkEntry] = []
        for lbl, var in (
            ("Mật khẩu hiện tại", self.cp_old),
            ("Mật khẩu mới (>= 6 ký tự)", self.cp_new),
            ("Nhập lại mật khẩu mới", self.cp_new2),
        ):
            ctk.CTkLabel(inner, text=lbl, font=ui_font(11, "bold"), text_color=PALETTE["text_muted"]).pack(anchor="w", pady=(0, 4))
            ent = self._styled_entry(inner, textvariable=var, show="•")
            ent.configure(width=440)
            ent.pack(fill="x", pady=(0, 12))
            self._cp_entries.append(ent)

        def _toggle_cp_pw() -> None:
            mask = "" if self.cp_show_pw.get() else "•"
            for e in self._cp_entries:
                e.configure(show=mask)

        ctk.CTkCheckBox(
            inner,
            text="Hiện mật khẩu",
            variable=self.cp_show_pw,
            command=_toggle_cp_pw,
            font=ui_font(12),
            text_color=PALETTE["text_muted"],
            fg_color=PALETTE["primary"],
            hover_color=PALETTE["primary_hover"],
            border_color=PALETTE["border_strong"],
            checkbox_width=18,
            checkbox_height=18,
            corner_radius=5,
        ).pack(anchor="w", pady=(0, 16))

        self.btn_update_pw = ctk.CTkButton(
            inner,
            text="Cập nhật mật khẩu",
            command=self._handle_change_password,
            fg_color=PALETTE["primary"],
            hover_color=PALETTE["primary_hover"],
            text_color="#FFFFFF",
            font=ui_font(13, "bold"),
            corner_radius=9,
            height=38,
            width=180,
        )
        self.btn_update_pw.pack(anchor="w")

    # =========================================================================
    # SESSION & ROLE SWITCHING
    # =========================================================================
    def on_session_changed(self) -> None:
        self._refresh_session_ui()

    def _apply_role_profile_layout(self, is_admin: bool) -> None:
        self._is_admin_profile = is_admin
        if is_admin:
            self.student_profile_panel.pack_forget()
            self.admin_profile_panel.pack(fill="both", expand=True)
            self.pw_card_title.configure(text="Đổi mật khẩu Quản trị viên")
            self.btn_update_pw.configure(fg_color=PALETTE["admin"], hover_color=PALETTE["admin_hover"])
            if self._embedded_shell and hasattr(self, "tab_segment"):
                self.tab_segment.configure(
                    values=["Thông tin Quản trị", "Đổi mật khẩu"],
                    fg_color=PALETTE["admin"],
                    selected_color=PALETTE["admin_accent"],
                    selected_hover_color=PALETTE["admin_accent_hover"],
                    unselected_color=PALETTE["admin"],
                    unselected_hover_color=PALETTE["admin_hover"],
                    text_color="#F8FAFC",
                )
                self.tab_segment.set("Đổi mật khẩu" if self._embedded_active_tab == "password" else "Thông tin Quản trị")
        else:
            self.admin_profile_panel.pack_forget()
            self.student_profile_panel.pack(fill="both", expand=True)
            self.pw_card_title.configure(text="Đổi mật khẩu tài khoản Sinh viên")
            self.btn_update_pw.configure(fg_color=PALETTE["student_accent"], hover_color=PALETTE["accent_hover"])
            if self._embedded_shell and hasattr(self, "tab_segment"):
                self.tab_segment.configure(
                    values=["Hồ sơ & Riêng tư", "Đổi mật khẩu"],
                    fg_color=PALETTE["bg_subtle"],
                    selected_color="#FFFFFF",
                    selected_hover_color="#FFFFFF",
                    unselected_color=PALETTE["bg_subtle"],
                    unselected_hover_color=PALETTE["bg_hover"],
                    text_color=PALETTE["text_main"],
                )
                self.tab_segment.set("Đổi mật khẩu" if self._embedded_active_tab == "password" else "Hồ sơ & Riêng tư")

    def _refresh_session_ui(self) -> None:
        logged_in = bool(self.access_token and self.current_user)
        if logged_in and self.current_user:
            u = self.current_user
            role = u.get("VaiTro", "SinhVien")
            self.session_lbl.config(
                text=f"Đang đăng nhập: {u.get('HoTen')} ({u.get('Email')}) • Vai trò: {role}",
                foreground="#15803d",
            )
            self.logout_btn.config(state="normal")
            if not self._embedded_shell:
                self.notebook.tab(self.profile_tab, state="normal")
                self.notebook.tab(self.password_tab, state="normal")
                self.notebook.tab(self.admin_tab, state="normal" if role == "QuanTriVien" else "hidden")
            else:
                self._switch_embedded_tab("profile")
            self._populate_profile(u)
            if not self._embedded_shell and role == "QuanTriVien" and self._admin_view is not None:
                self._admin_view.refresh_all()
        else:
            self.session_lbl.config(text="Trạng thái: Chưa đăng nhập", foreground="#475569")
            self.logout_btn.config(state="disabled")
            if not self._embedded_shell:
                self.notebook.tab(self.profile_tab, state="disabled")
                self.notebook.tab(self.password_tab, state="disabled")
                self.notebook.tab(self.admin_tab, state="hidden")
            self._apply_role_profile_layout(False)
            for var in (
                self.prof_name,
                self.prof_mssv,
                self.prof_phone,
                self.prof_avatar,
                self.prof_bio,
                self.prof_email_display,
                self.cp_old,
                self.cp_new,
                self.cp_new2,
                self.login_pw,
                self.fp_otp,
                self.fp_new_pw,
            ):
                var.set("")
            if hasattr(self, "cp_show_pw"):
                self.cp_show_pw.set(False)
                for ent in getattr(self, "_cp_entries", ()):
                    try:
                        ent.configure(show="•")
                    except Exception:
                        pass
            self._set_status("", False)
            if self._admin_view is not None and hasattr(self._admin_view, "on_session_changed"):
                self._admin_view.on_session_changed()

    def _populate_profile(self, user: dict) -> None:
        role = user.get("VaiTro") or "SinhVien"
        is_admin = role == "QuanTriVien"
        self._apply_role_profile_layout(is_admin)

        name = user.get("HoTen") or ""
        email = user.get("Email") or ""
        initials = "".join(p[0] for p in name.split()[:2]).upper() or ("QT" if is_admin else "SV")

        self.prof_name.set(name)
        self.prof_email_display.set(email)
        self.prof_mssv.set(user.get("MaSinhVien") or "")
        self.prof_phone.set(user.get("SoDienThoai") or "")
        self.prof_avatar.set(user.get("AnhDaiDien") or "")
        self.prof_bio.set(user.get("GioiThieu") or "")

        if is_admin:
            self.adm_avatar_lbl.configure(text=initials)
            self.adm_hero_name.configure(text=name or "Quản trị viên Hệ thống")
            self.adm_hero_email.configure(text=email or "-")
            self.prof_cascade_err_lbl.config(text="")
            return

        self.sv_avatar_lbl.configure(text=initials)
        self.sv_hero_name.configure(text=name or "Sinh viên")

        priv = user.get("CaiDatRiengTu") or {}
        self.priv_sdt.set(_PRIVACY_LABELS.get(priv.get("hienSdt", "BanBe"), _PRIVACY_LABELS["BanBe"]))
        self.priv_email.set(_PRIVACY_LABELS.get(priv.get("hienEmail", "CongDong"), _PRIVACY_LABELS["CongDong"]))
        self.priv_post.set(_PRIVACY_LABELS.get(priv.get("hienBaiViet", "CongDong"), _PRIVACY_LABELS["CongDong"]))

        self.prof_cascade_err_lbl.config(text="")
        chain = user.get("community_chain") or []
        if chain:
            chain_text = " › ".join(item.get("TenCongDong", "") for item in chain)
            self.prof_chain_lbl.configure(text=chain_text)
            self.prof_cascade.load_roots([int(item["MaCongDong"]) for item in chain], auto_select=False)
        else:
            self.prof_chain_lbl.configure(text="Chưa gắn lớp sinh hoạt")
            self.prof_cascade.load_roots(auto_select=False)

    # =========================================================================
    # API ACTIONS
    # =========================================================================
    def _handle_login(self) -> None:
        email = self.login_email.get().strip()
        pw = self.login_pw.get()
        if not email or not pw:
            self._set_status("Vui lòng nhập đầy đủ Email và Mật khẩu.", True)
            return

        base = self.get_server_url()
        self._set_status("Đang đăng nhập...", False)

        def on_done(res):
            status, data = res
            if status == 200 and data.get("access_token"):
                self.access_token = data["access_token"]
                self.current_user = data.get("user")
                self._refresh_session_ui()
                self.notebook.select(
                    self.admin_tab if (self.current_user or {}).get("VaiTro") == "QuanTriVien" else self.profile_tab
                )
                self._set_status(data.get("message", "Đăng nhập thành công."), False)
                if self.on_auth_success:
                    self.on_auth_success(data)
            else:
                self._set_status(data.get("detail", f"Đăng nhập thất bại (mã {status})."), True)

        self._run_async(lambda: tcp_command(base, "M01", "AUTH_LOGIN", {"email": email, "password": pw}), on_done)

    def _handle_register(self) -> None:
        pw = self.reg_pw.get()
        if pw != self.reg_pw2.get():
            self._set_status("Mật khẩu xác nhận không khớp.", True)
            return
        lop_id = self.reg_cascade.get_selected_lop_id()
        if lop_id is None:
            self._set_status("Vui lòng chọn đầy đủ đến cấp Lớp trước khi đăng ký.", True)
            return

        payload = {
            "ho_ten": self.reg_name.get().strip(),
            "email": self.reg_email.get().strip(),
            "password": pw,
            "ma_lop": lop_id,
            "ma_sinh_vien": self.reg_mssv.get().strip() or None,
            "so_dien_thoai": self.reg_phone.get().strip() or None,
        }
        base = self.get_server_url()
        self._set_status("Đang đăng ký tài khoản...", False)

        def on_done(res):
            status, data = res
            if status == 201 and data.get("access_token"):
                self.access_token = data["access_token"]
                self.current_user = data.get("user")
                self._refresh_session_ui()
                self.notebook.select(self.profile_tab)
                self._set_status(data.get("message", "Đăng ký thành công."), False)
                if self.on_auth_success:
                    self.on_auth_success(data)
            else:
                self._set_status(data.get("detail", f"Đăng ký thất bại (mã {status})."), True)

        self._run_async(lambda: tcp_command(base, "M01", "AUTH_REGISTER", payload), on_done)

    def _handle_logout(self) -> None:
        if not self.access_token:
            return
        base = self.get_server_url()
        tok = self.access_token

        def on_done(_res):
            self.access_token = ""
            self.current_user = None
            self._refresh_session_ui()
            if not self._embedded_shell:
                self.notebook.select(self.login_tab)
            self._set_status("Đã đăng xuất khỏi hệ thống.", False)
            if callable(self.on_logout):
                self.on_logout()

        self._run_async(lambda: tcp_command(base, "M01", "AUTH_LOGOUT", {}, token=tok), on_done)

    def _handle_request_otp(self) -> None:
        email = self.fp_email.get().strip()
        if not email:
            self._set_status("Vui lòng nhập email đã đăng ký.", True)
            return
        base = self.get_server_url()

        def on_done(res):
            status, data = res
            if status == 200:
                demo = data.get("demo_otp")
                hint = f"{data.get('message', '')}"
                if demo:
                    hint += f" | Mã OTP demo: {demo}"
                    self.fp_otp.set(demo)
                self.otp_hint_lbl.config(text=hint)
                self._set_status("Đã gửi yêu cầu OTP.", False)
            else:
                self._set_status(data.get("detail", f"Lỗi gửi OTP (mã {status})."), True)

        self._run_async(lambda: tcp_command(base, "M01", "AUTH_FORGOT_OTP", {"email": email}), on_done)

    def _handle_reset_pw(self) -> None:
        email = self.fp_email.get().strip()
        otp = self.fp_otp.get().strip()
        new_pw = self.fp_new_pw.get()
        if not email or not otp or not new_pw:
            self._set_status("Vui lòng nhập đầy đủ Email, OTP và Mật khẩu mới.", True)
            return
        base = self.get_server_url()

        def on_done(res):
            status, data = res
            if status == 200:
                self.fp_otp.set("")
                self.fp_new_pw.set("")
                self.notebook.select(self.login_tab)
                self._set_status(data.get("message", "Đặt lại mật khẩu thành công."), False)
            else:
                self._set_status(data.get("detail", f"Đặt lại mật khẩu thất bại (mã {status})."), True)

        self._run_async(
            lambda: tcp_command(
                base,
                "M01",
                "AUTH_RESET_PW",
                {"email": email, "otp": otp, "new_password": new_pw},
            ),
            on_done,
        )

    def _handle_refresh_profile(self, *, silent: bool = False) -> None:
        if not self.access_token:
            return
        base = self.get_server_url()
        tok = self.access_token

        def on_done(res):
            status, data = res
            if status == 200 and data.get("user"):
                self.current_user = data["user"]
                self._populate_profile(self.current_user)
                if callable(self._on_profile_updated):
                    self._on_profile_updated(self.current_user)
                if not silent:
                    self._set_status("Đã tải lại thông tin tài khoản.", False)
            elif not silent:
                self._set_status(data.get("detail", f"Không tải được hồ sơ (mã {status})."), True)

        self._run_async(lambda: tcp_command(base, "M01", "USER_ME", token=tok, retries=2), on_done)

    def _handle_save_profile(self) -> None:
        if not self.access_token:
            return
        ho_ten = self.prof_name.get().strip()
        if len(ho_ten) < 2:
            self._set_status("Họ tên phải có ít nhất 2 ký tự.", True)
            return
        if self._is_admin_profile:
            payload: dict[str, object] = {
                "ho_ten": ho_ten,
                "so_dien_thoai": self.prof_phone.get().strip(),
                "anh_dai_dien": self.prof_avatar.get().strip(),
                "gioi_thieu": self.prof_bio.get().strip(),
            }
        else:
            if self.prof_cascade.has_partial_selection():
                self._set_status(
                    "Bạn đã thay đổi đơn vị đào tạo nhưng chưa chọn Lớp sinh hoạt mới. Vui lòng chọn đủ tới cấp Lớp.",
                    True,
                )
                return
            lop_id = self.prof_cascade.get_selected_lop_id()
            payload = {
                "ho_ten": ho_ten,
                "ma_sinh_vien": self.prof_mssv.get().strip(),
                "so_dien_thoai": self.prof_phone.get().strip(),
                "anh_dai_dien": self.prof_avatar.get().strip(),
                "gioi_thieu": self.prof_bio.get().strip(),
                "cai_dat_rieng_tu": {
                    "hienSdt": _LABEL_TO_PRIVACY.get(self.priv_sdt.get(), self.priv_sdt.get()),
                    "hienEmail": _LABEL_TO_PRIVACY.get(self.priv_email.get(), self.priv_email.get()),
                    "hienBaiViet": _LABEL_TO_PRIVACY.get(self.priv_post.get(), self.priv_post.get()),
                },
            }
            if lop_id is not None:
                payload["ma_lop"] = lop_id

        base = self.get_server_url()
        tok = self.access_token

        def on_done(res):
            status, data = res
            if status == 200 and data.get("user"):
                self.current_user = data["user"]
                self._refresh_session_ui()
                if callable(self._on_profile_updated):
                    self._on_profile_updated(self.current_user)
                self._set_status(data.get("message", "Cập nhật hồ sơ thành công."), False)
            else:
                self._set_status(data.get("detail", f"Lưu hồ sơ thất bại (mã {status})."), True)

        self._run_async(lambda: tcp_command(base, "M01", "USER_PROFILE_UPDATE", payload, token=tok), on_done)

    def _handle_change_password(self) -> None:
        if not self.access_token:
            return
        old_pw = self.cp_old.get()
        new_pw = self.cp_new.get()
        if not old_pw:
            self._set_status("Vui lòng nhập mật khẩu hiện tại.", True)
            return
        if len(new_pw) < 6:
            self._set_status("Mật khẩu mới phải có ít nhất 6 ký tự.", True)
            return
        if new_pw != self.cp_new2.get():
            self._set_status("Mật khẩu mới nhập lại không khớp.", True)
            return
        payload = {"old_password": old_pw, "new_password": new_pw}
        base = self.get_server_url()
        tok = self.access_token

        def on_done(res):
            status, data = res
            if status == 200:
                self.cp_old.set("")
                self.cp_new.set("")
                self.cp_new2.set("")
                msg = data.get(
                    "message",
                    "Đổi mật khẩu thành công. Phiên cũ đã được thu hồi — vui lòng đăng nhập lại bằng mật khẩu mới.",
                )
                messagebox.showinfo("Đổi mật khẩu thành công", msg)
                self.access_token = ""
                self.current_user = None
                self._refresh_session_ui()
                if callable(self.on_logout):
                    self.on_logout()
            else:
                self._set_status(data.get("detail", f"Đổi mật khẩu thất bại (mã {status})."), True)

        self._run_async(lambda: tcp_command(base, "M01", "USER_PASSWORD", payload, token=tok), on_done)
