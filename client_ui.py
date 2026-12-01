"""Modern Student Social Network Tkinter theme & shell components."""
from __future__ import annotations

from datetime import UTC, datetime
import sys
import threading
import tkinter as tk
from tkinter import ttk
from typing import Callable

from src.Modules.M01_Auth_TaiKhoan__TuAnh.Views.http_helper import http_json, run_async_tk

UI_FONT = "Helvetica Neue" if sys.platform == "darwin" else ("Segoe UI" if sys.platform.startswith("win") else "DejaVu Sans")

PALETTE = {
    "bg_app": "#f1f5f9",
    "bg_card": "#ffffff",
    "bg_subtle": "#f8fafc",
    "bg_sidebar": "#0f172a",
    "bg_sidebar_hover": "#1e293b",
    "bg_sidebar_active": "#2563eb",
    "border": "#e2e8f0",
    "border_strong": "#cbd5e1",
    "primary": "#2563eb",
    "primary_hover": "#1d4ed8",
    "admin": "#4f46e5",
    "admin_hover": "#4338ca",
    "admin_soft": "#eef2ff",
    "student_soft": "#eff6ff",
    "text_main": "#0f172a",
    "text_muted": "#475569",
    "text_light": "#94a3b8",
    "success": "#15803d",
    "success_bg": "#dcfce7",
    "warning": "#b45309",
    "warning_bg": "#fef3c7",
    "danger": "#dc2626",
    "danger_bg": "#fee2e2",
}


def format_relative_time(raw_value: object) -> str:
    """Format ISO datetime string into concise human-friendly Vietnamese text."""
    text = str(raw_value or "").strip()
    if not text:
        return ""
    try:
        iso = text[:-1] + "+00:00" if text.endswith("Z") else text
        dt = datetime.fromisoformat(iso)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=UTC)
        now = datetime.now(UTC)
        delta_s = int((now - dt.astimezone(UTC)).total_seconds())
        if delta_s < 0:
            return dt.astimezone().strftime("%d/%m/%Y %H:%M")
        if delta_s < 60:
            return "Vừa xong"
        if delta_s < 3600:
            return f"{delta_s // 60} phút trước"
        if delta_s < 86400:
            return f"{delta_s // 3600} giờ trước"
        if delta_s < 7 * 86400:
            return f"{delta_s // 86400} ngày trước"
        return dt.astimezone().strftime("%d/%m/%Y %H:%M")
    except Exception:
        return text[:16].replace("T", " ")

_COMMUNITY_LEVELS = (
    ("Truong", "Trường"),
    ("Khoa", "Khoa"),
    ("Nganh", "Ngành"),
    ("KhoaHoc", "Khóa học"),
    ("Lop", "Lớp sinh hoạt"),
)


def release_tk_variables(widget: tk.Misc) -> None:
    """Recursively drop tk.Variable references on the main thread during teardown."""
    try:
        children = list(widget.winfo_children())
    except tk.TclError:
        children = []
    for child in children:
        release_tk_variables(child)
    for attr, val in list(vars(widget).items()):
        if isinstance(val, tk.Variable):
            setattr(widget, attr, None)
        elif isinstance(val, list) and val and all(isinstance(x, tk.Variable) for x in val):
            val.clear()
        elif isinstance(val, dict) and val and all(isinstance(x, tk.Variable) for x in val.values()):
            val.clear()


def apply_social_theme(root: tk.Misc) -> None:
    """Apply clean flat clam ttk styling across the entire Desktop Client."""
    style = ttk.Style(root)
    if "clam" in style.theme_names():
        style.theme_use("clam")

    root.configure(bg=PALETTE["bg_app"])
    style.configure(".", font=(UI_FONT, 10), background=PALETTE["bg_card"], foreground=PALETTE["text_main"])
    style.configure("TFrame", background=PALETTE["bg_card"])
    style.configure("AppBg.TFrame", background=PALETTE["bg_app"])
    style.configure("Subtle.TFrame", background=PALETTE["bg_subtle"])
    style.configure("TLabel", background=PALETTE["bg_card"], foreground=PALETTE["text_main"])
    style.configure("Muted.TLabel", background=PALETTE["bg_card"], foreground=PALETTE["text_muted"])
    style.configure("TLabelframe", background=PALETTE["bg_card"], bordercolor=PALETTE["border"], relief="solid")
    style.configure("TLabelframe.Label", background=PALETTE["bg_card"], foreground=PALETTE["primary"], font=(UI_FONT, 10, "bold"))

    style.configure(
        "TButton",
        font=(UI_FONT, 10, "bold"),
        padding=(12, 6),
        background="#e2e8f0",
        foreground=PALETTE["text_main"],
        borderwidth=0,
    )
    style.map(
        "TButton",
        background=[("active", "#cbd5e1"), ("disabled", "#f1f5f9")],
        foreground=[("disabled", PALETTE["text_light"])],
    )
    style.configure(
        "Primary.TButton",
        background=PALETTE["primary"],
        foreground="#ffffff",
        padding=(14, 7),
    )
    style.map(
        "Primary.TButton",
        background=[("active", PALETTE["primary_hover"]), ("disabled", "#93c5fd")],
        foreground=[("disabled", "#ffffff")],
    )

    style.configure(
        "TEntry",
        fieldbackground="#ffffff",
        bordercolor=PALETTE["border_strong"],
        lightcolor=PALETTE["primary"],
        padding=(7, 5),
    )
    style.configure(
        "TCombobox",
        fieldbackground="#ffffff",
        background="#f8fafc",
        bordercolor=PALETTE["border_strong"],
        padding=(6, 4),
    )
    style.configure("TNotebook", background=PALETTE["bg_card"], borderwidth=0)
    style.configure(
        "TNotebook.Tab",
        font=(UI_FONT, 10, "bold"),
        padding=(14, 7),
        background=PALETTE["bg_app"],
        foreground=PALETTE["text_muted"],
        borderwidth=0,
    )
    style.map(
        "TNotebook.Tab",
        background=[("selected", "#ffffff"), ("active", "#e2e8f0")],
        foreground=[("selected", PALETTE["primary"])],
    )
    style.configure(
        "Treeview",
        font=(UI_FONT, 10),
        rowheight=28,
        background="#ffffff",
        fieldbackground="#ffffff",
        foreground=PALETTE["text_main"],
        bordercolor=PALETTE["border"],
    )
    style.configure(
        "Treeview.Heading",
        font=(UI_FONT, 10, "bold"),
        background=PALETTE["bg_subtle"],
        foreground="#334155",
        padding=(8, 6),
    )
    style.map(
        "Treeview",
        background=[("selected", "#dbeafe")],
        foreground=[("selected", "#1e3a8a")],
    )
    style.configure("TCheckbutton", background=PALETTE["bg_card"], foreground=PALETTE["text_main"])
    style.configure("TSeparator", background=PALETTE["border"])


class FlatButton(tk.Frame):
    """Cross-platform flat clickable pill button respecting background colors on macOS."""

    def __init__(
        self,
        parent,
        text: str,
        command: Callable[[], None],
        *,
        bg: str = PALETTE["primary"],
        hover_bg: str = PALETTE["primary_hover"],
        fg: str = "#ffffff",
        font: tuple = (UI_FONT, 10, "bold"),
        padx: int = 14,
        pady: int = 8,
        anchor: str = "center",
        border_color: str | None = None,
    ):
        super().__init__(
            parent,
            bg=bg,
            highlightthickness=1 if border_color else 0,
            highlightbackground=border_color or bg,
            cursor="hand2",
        )
        self._base_bg = bg
        self._hover_bg = hover_bg
        self._base_fg = fg
        self._command = command
        self._enabled = True

        self.label = tk.Label(
            self,
            text=text,
            bg=bg,
            fg=fg,
            font=font,
            padx=padx,
            pady=pady,
            anchor=anchor,
            cursor="hand2",
        )
        self.label.pack(fill="both", expand=True)

        for widget in (self, self.label):
            widget.bind("<Button-1>", self._on_click)
            widget.bind("<Enter>", self._on_enter)
            widget.bind("<Leave>", self._on_leave)

    def _on_click(self, _event=None) -> None:
        if self._enabled and callable(self._command):
            self._command()

    def _on_enter(self, _event=None) -> None:
        if self._enabled:
            self.set_colors(self._hover_bg, self._base_fg)

    def _on_leave(self, _event=None) -> None:
        self.set_colors(self._base_bg, self._base_fg)

    def set_colors(self, bg: str, fg: str | None = None) -> None:
        self.configure(bg=bg)
        self.label.configure(bg=bg, fg=fg if fg is not None else self._base_fg)

    def configure_style(self, *, bg: str, hover_bg: str, fg: str, border_color: str | None = None) -> None:
        self._base_bg = bg
        self._hover_bg = hover_bg
        self._base_fg = fg
        self.configure(
            bg=bg,
            highlightthickness=1 if border_color else 0,
            highlightbackground=border_color or bg,
        )
        self.label.configure(bg=bg, fg=fg)

    def set_text(self, text: str) -> None:
        self.label.configure(text=text)

    def set_enabled(self, enabled: bool) -> None:
        self._enabled = enabled
        cursor = "hand2" if enabled else "arrow"
        self.configure(cursor=cursor)
        self.label.configure(cursor=cursor)


class ServerSettingsDialog(tk.Toplevel):
    """Modal popup keeping technical Server URL controls out of the social UI."""

    def __init__(
        self,
        parent,
        url_var: tk.StringVar,
        on_check_server: Callable[[], None],
    ):
        super().__init__(parent)
        self.title("Cài đặt kết nối máy chủ")
        self.resizable(False, False)
        self.configure(bg=PALETTE["bg_card"], padx=18, pady=16)
        self._target_var = url_var
        self._draft_var = tk.StringVar(value=url_var.get())
        self._on_check = on_check_server

        tk.Label(
            self,
            text="Kết nối Python Network Server",
            bg=PALETTE["bg_card"],
            fg=PALETTE["text_main"],
            font=(UI_FONT, 12, "bold"),
        ).pack(anchor="w")
        tk.Label(
            self,
            text="Chọn máy chủ Cloud Render hoặc Server Local đang chạy FastAPI.",
            bg=PALETTE["bg_card"],
            fg=PALETTE["text_muted"],
            font=(UI_FONT, 9),
        ).pack(anchor="w", pady=(2, 10))

        ttk.Entry(self, textvariable=self._draft_var, width=48).pack(fill="x", pady=(0, 8))

        presets = tk.Frame(self, bg=PALETTE["bg_card"])
        presets.pack(fill="x", pady=(0, 10))
        FlatButton(
            presets,
            "Dùng Cloud Render",
            lambda: self._draft_var.set("https://ltmthu4.onrender.com"),
            bg=PALETTE["student_soft"],
            hover_bg="#dbeafe",
            fg=PALETTE["primary"],
            font=(UI_FONT, 9, "bold"),
            padx=10,
            pady=5,
            border_color="#bfdbfe",
        ).pack(side="left")
        FlatButton(
            presets,
            "Dùng Local (8000)",
            lambda: self._draft_var.set("http://127.0.0.1:8000"),
            bg=PALETTE["bg_subtle"],
            hover_bg="#e2e8f0",
            fg=PALETTE["text_main"],
            font=(UI_FONT, 9, "bold"),
            padx=10,
            pady=5,
            border_color=PALETTE["border_strong"],
        ).pack(side="left", padx=8)

        self.result_lbl = tk.Label(
            self,
            text="",
            bg=PALETTE["bg_card"],
            fg=PALETTE["text_muted"],
            font=(UI_FONT, 9),
        )
        self.result_lbl.pack(anchor="w", pady=(0, 10))

        actions = tk.Frame(self, bg=PALETTE["bg_card"])
        actions.pack(fill="x")
        FlatButton(
            actions,
            "Lưu & Kiểm tra",
            self._save_and_test,
            bg=PALETTE["primary"],
            hover_bg=PALETTE["primary_hover"],
            padx=14,
            pady=6,
        ).pack(side="left")
        FlatButton(
            actions,
            "Đóng",
            self.destroy,
            bg="#e2e8f0",
            hover_bg="#cbd5e1",
            fg=PALETTE["text_main"],
            padx=14,
            pady=6,
        ).pack(side="right")

        self.transient(parent)
        self.grab_set()

    def _save_and_test(self) -> None:
        cleaned = self._draft_var.get().strip().rstrip("/")
        if cleaned:
            self._target_var.set(cleaned)
        self._on_check()
        self.result_lbl.configure(text=f"Đã lưu URL: {self._target_var.get()}", fg=PALETTE["success"])


_REPORT_REASONS = (
    "Spam / Quảng cáo không phù hợp",
    "Ngôn từ xúc phạm / Quấy rối",
    "Thông tin sai sự thật / Gây hiểu nhầm",
    "Vi phạm bản quyền / Học thuật",
    "Nội dung vi phạm quy định cộng đồng",
)


class ReportViolationDialog(tk.Toplevel):
    """Reusable modal dialog allowing students to submit M10 violation reports."""

    def __init__(
        self,
        parent,
        *,
        get_server_url: Callable[[], str],
        get_token: Callable[[], str],
        loai_noi_dung: str,
        id_noi_dung: int,
        target_label: str = "",
        on_submitted: Callable[[str], None] | None = None,
    ):
        super().__init__(parent)
        self.title("🚩 Báo cáo vi phạm")
        self.resizable(False, False)
        self.configure(bg=PALETTE["bg_card"], padx=18, pady=16)

        self._get_server_url = get_server_url
        self._get_token = get_token
        self._loai = loai_noi_dung
        self._target_id = int(id_noi_dung)
        self._on_submitted = on_submitted

        tk.Label(
            self,
            text="Gửi báo cáo vi phạm tới Quản trị viên",
            bg=PALETTE["bg_card"],
            fg=PALETTE["text_main"],
            font=(UI_FONT, 12, "bold"),
        ).pack(anchor="w")
        subtitle = target_label or f"{loai_noi_dung} #{id_noi_dung}"
        tk.Label(
            self,
            text=f"Đối tượng: {subtitle}",
            bg=PALETTE["bg_card"],
            fg=PALETTE["text_muted"],
            font=(UI_FONT, 9),
            wraplength=420,
            justify="left",
        ).pack(anchor="w", pady=(2, 10))

        tk.Label(
            self,
            text="Lý do báo cáo (*)",
            bg=PALETTE["bg_card"],
            fg=PALETTE["text_main"],
            font=(UI_FONT, 9, "bold"),
        ).pack(anchor="w")
        self.reason_var = tk.StringVar(value=_REPORT_REASONS[0])
        ttk.Combobox(
            self,
            textvariable=self.reason_var,
            values=list(_REPORT_REASONS),
            width=48,
        ).pack(fill="x", pady=(3, 8))

        tk.Label(
            self,
            text="Mô tả chi tiết (không bắt buộc)",
            bg=PALETTE["bg_card"],
            fg=PALETTE["text_main"],
            font=(UI_FONT, 9, "bold"),
        ).pack(anchor="w")
        self.detail_txt = tk.Text(
            self,
            height=4,
            width=50,
            wrap="word",
            bg="#ffffff",
            fg=PALETTE["text_main"],
            font=(UI_FONT, 10),
            relief="solid",
            bd=1,
            highlightthickness=0,
        )
        self.detail_txt.pack(fill="x", pady=(3, 8))

        self.status_lbl = tk.Label(
            self,
            text="",
            bg=PALETTE["bg_card"],
            fg=PALETTE["danger"],
            font=(UI_FONT, 9, "bold"),
            wraplength=420,
            justify="left",
        )
        self.status_lbl.pack(anchor="w", pady=(0, 8))

        actions = tk.Frame(self, bg=PALETTE["bg_card"])
        actions.pack(fill="x")
        self.submit_btn = FlatButton(
            actions,
            "Gửi báo cáo",
            self._submit,
            bg=PALETTE["danger"],
            hover_bg="#b91c1c",
            padx=14,
            pady=6,
        )
        self.submit_btn.pack(side="left")
        FlatButton(
            actions,
            "Hủy",
            self.destroy,
            bg="#e2e8f0",
            hover_bg="#cbd5e1",
            fg=PALETTE["text_main"],
            padx=14,
            pady=6,
        ).pack(side="right")

        self.transient(parent)
        self.grab_set()

    def _submit(self) -> None:
        tok = self._get_token()
        if not tok:
            self.status_lbl.configure(text="Vui lòng đăng nhập trước khi gửi báo cáo.", fg=PALETTE["danger"])
            return
        reason = self.reason_var.get().strip()
        if not reason:
            self.status_lbl.configure(text="Vui lòng chọn hoặc nhập lý do báo cáo.", fg=PALETTE["danger"])
            return
        detail = self.detail_txt.get("1.0", "end").strip() or None
        base = self._get_server_url()
        self.submit_btn.set_enabled(False)
        self.status_lbl.configure(text="Đang gửi báo cáo...", fg=PALETTE["text_muted"])

        def on_done(res):
            status, data = res
            self.submit_btn.set_enabled(True)
            if status in (200, 201):
                msg = data.get("message", "Đã gửi báo cáo vi phạm lên Quản trị viên.")
                if callable(self._on_submitted):
                    self._on_submitted(msg)
                self.destroy()
            else:
                self.status_lbl.configure(
                    text=data.get("detail", f"Gửi báo cáo thất bại (HTTP {status})."),
                    fg=PALETTE["danger"],
                )

        payload = {
            "loai_noi_dung": self._loai,
            "id_noi_dung": self._target_id,
            "ly_do": reason,
            "chi_tiet": detail,
        }
        run_async_tk(self, lambda: http_json(f"{base}/api/m10/reports", "POST", payload, token=tok), on_done)


class _AuthCascadePicker(ttk.Frame):
    """5-level community dropdowns for Student registration."""

    def __init__(self, parent, get_server_url: Callable[[], str], on_error: Callable[[str], None]):
        super().__init__(parent)
        self._get_server_url = get_server_url
        self._on_error = on_error
        self._items: list[list[dict]] = [[] for _ in _COMMUNITY_LEVELS]
        self._vars: list[tk.StringVar] = []
        self._combos: list[ttk.Combobox] = []

        for idx, (_code, label) in enumerate(_COMMUNITY_LEVELS):
            r = idx // 2
            c = (idx % 2) * 2
            ttk.Label(self, text=f"{label}:").grid(row=r, column=c, sticky="w", padx=(0, 6), pady=3)
            var = tk.StringVar()
            combo = ttk.Combobox(self, textvariable=var, state="readonly", width=22)
            combo.grid(row=r, column=c + 1, sticky="ew", padx=(0, 10), pady=3)
            combo.bind("<<ComboboxSelected>>", lambda _e, i=idx: self._on_select(i))
            self._vars.append(var)
            self._combos.append(combo)

        self.columnconfigure(1, weight=1)
        self.columnconfigure(3, weight=1)

    def destroy(self) -> None:
        super().destroy()
        release_tk_variables(self)

    def load_roots(self) -> None:
        self._fetch_children(0, None)

    def selected_lop_id(self) -> int | None:
        idx = len(_COMMUNITY_LEVELS) - 1
        sel = self._combos[idx].current()
        rows = self._items[idx]
        if 0 <= sel < len(rows):
            return int(rows[sel]["MaCongDong"])
        return None

    def _on_select(self, level_idx: int) -> None:
        for downstream in range(level_idx + 1, len(_COMMUNITY_LEVELS)):
            self._items[downstream] = []
            self._vars[downstream].set("")
            self._combos[downstream]["values"] = []
        if level_idx + 1 >= len(_COMMUNITY_LEVELS):
            return
        sel = self._combos[level_idx].current()
        if 0 <= sel < len(self._items[level_idx]):
            parent_id = int(self._items[level_idx][sel]["MaCongDong"])
            self._fetch_children(level_idx + 1, parent_id)

    def _fetch_children(self, level_idx: int, parent_id: int | None) -> None:
        base = self._get_server_url()

        def worker():
            url = (
                f"{base}/api/m02/communities/roots"
                if parent_id is None
                else f"{base}/api/m02/communities/{parent_id}/children"
            )
            status, data = http_json(url)
            if status == 404 or "items" not in data:
                q = "" if parent_id is None else f"?parent_id={parent_id}"
                status, data = http_json(f"{base}/api/m01/communities/children{q}")
            return status, data

        def on_done(res):
            status, data = res
            if status != 200:
                self._on_error(data.get("detail", f"Không tải được danh sách lớp (HTTP {status})."))
                return
            rows = data.get("items", [])
            self._items[level_idx] = rows
            self._combos[level_idx]["values"] = [
                f"{it.get('TenCongDong', '')} ({it.get('KyHieu') or it['MaCongDong']})" for it in rows
            ]
            if rows:
                self._combos[level_idx].current(0)
                if level_idx + 1 < len(_COMMUNITY_LEVELS):
                    self._fetch_children(level_idx + 1, int(rows[0]["MaCongDong"]))
            else:
                self._vars[level_idx].set("")

        run_async_tk(self, worker, on_done)


class AuthGateFrame(tk.Frame):
    """Centered modern Login / Register / OTP screen with dedicated Student & Admin portals."""

    def __init__(
        self,
        parent,
        *,
        get_server_url: Callable[[], str],
        on_authenticated: Callable[[dict, str], None],
        on_open_settings: Callable[[], None],
    ):
        super().__init__(parent, bg=PALETTE["bg_app"])
        self._get_server_url = get_server_url
        self._on_authenticated = on_authenticated
        self._on_open_settings = on_open_settings

        self._portal_mode = "student"  # "student" | "admin"
        self._student_submode = "login"  # "login" | "register" | "forgot"
        self._cascade_loaded = False

        self._build_layout()
        self.set_portal_mode("student")

    def destroy(self) -> None:
        super().destroy()
        release_tk_variables(self)

    def _build_layout(self) -> None:
        topbar = tk.Frame(self, bg=PALETTE["bg_app"], padx=20, pady=12)
        topbar.pack(fill="x")

        brand = tk.Frame(topbar, bg=PALETTE["bg_app"])
        brand.pack(side="left")
        logo = tk.Label(
            brand,
            text="SL",
            bg=PALETTE["primary"],
            fg="#ffffff",
            font=(UI_FONT, 12, "bold"),
            padx=9,
            pady=4,
        )
        logo.pack(side="left")
        tk.Label(
            brand,
            text="  StudentLife",
            bg=PALETTE["bg_app"],
            fg=PALETTE["text_main"],
            font=(UI_FONT, 14, "bold"),
        ).pack(side="left")
        tk.Label(
            brand,
            text=" · Mạng xã hội Sinh viên",
            bg=PALETTE["bg_app"],
            fg=PALETTE["text_muted"],
            font=(UI_FONT, 11),
        ).pack(side="left")

        right_bar = tk.Frame(topbar, bg=PALETTE["bg_app"])
        right_bar.pack(side="right")
        self.conn_badge = tk.Label(
            right_bar,
            text="● Đang kiểm tra máy chủ...",
            bg=PALETTE["bg_card"],
            fg=PALETTE["text_muted"],
            font=(UI_FONT, 9, "bold"),
            padx=10,
            pady=5,
        )
        self.conn_badge.pack(side="left", padx=(0, 8))
        FlatButton(
            right_bar,
            "⚙ Máy chủ",
            self._on_open_settings,
            bg="#ffffff",
            hover_bg="#e2e8f0",
            fg=PALETTE["text_main"],
            font=(UI_FONT, 9, "bold"),
            padx=10,
            pady=5,
            border_color=PALETTE["border_strong"],
        ).pack(side="left")

        center = tk.Frame(self, bg=PALETTE["bg_app"])
        center.pack(fill="both", expand=True)
        center.grid_rowconfigure(0, weight=1)
        center.grid_columnconfigure(0, weight=1)

        self.card = tk.Frame(
            center,
            bg=PALETTE["bg_card"],
            highlightthickness=1,
            highlightbackground=PALETTE["border"],
            padx=28,
            pady=24,
        )
        self.card.grid(row=0, column=0, padx=24, pady=12)

        self.card_title = tk.Label(
            self.card,
            text="Chào mừng trở lại StudentLife",
            bg=PALETTE["bg_card"],
            fg=PALETTE["text_main"],
            font=(UI_FONT, 17, "bold"),
        )
        self.card_title.pack(anchor="w")
        self.card_subtitle = tk.Label(
            self.card,
            text="Chọn cổng đăng nhập phù hợp với vai trò của bạn để tiếp tục.",
            bg=PALETTE["bg_card"],
            fg=PALETTE["text_muted"],
            font=(UI_FONT, 10),
        )
        self.card_subtitle.pack(anchor="w", pady=(2, 14))

        role_row = tk.Frame(self.card, bg=PALETTE["bg_subtle"], padx=4, pady=4, highlightthickness=1, highlightbackground=PALETTE["border"])
        role_row.pack(fill="x", pady=(0, 14))
        self.btn_role_student = FlatButton(
            role_row,
            "🎓  Cổng Sinh viên",
            lambda: self.set_portal_mode("student"),
            padx=18,
            pady=9,
        )
        self.btn_role_student.pack(side="left", fill="x", expand=True, padx=(0, 3))
        self.btn_role_admin = FlatButton(
            role_row,
            "🛡️  Cổng Quản trị viên (Admin)",
            lambda: self.set_portal_mode("admin"),
            padx=18,
            pady=9,
        )
        self.btn_role_admin.pack(side="left", fill="x", expand=True, padx=(3, 0))

        self.feedback_banner = tk.Label(
            self.card,
            text="",
            bg=PALETTE["bg_card"],
            fg=PALETTE["danger"],
            font=(UI_FONT, 9, "bold"),
            wraplength=520,
            justify="left",
            padx=10,
            pady=6,
        )

        self.body_container = tk.Frame(self.card, bg=PALETTE["bg_card"], width=540)
        self.body_container.pack(fill="both", expand=True)

        self._build_student_login_form()
        self._build_student_register_form()
        self._build_forgot_pw_form()
        self._build_admin_login_form()

    def _build_student_login_form(self) -> None:
        self.f_sv_login = tk.Frame(self.body_container, bg=PALETTE["bg_card"])
        self.sv_email = tk.StringVar()
        self.sv_pw = tk.StringVar()
        self.sv_show = tk.BooleanVar(value=False)

        tk.Label(self.f_sv_login, text="Email sinh viên", bg=PALETTE["bg_card"], fg=PALETTE["text_main"], font=(UI_FONT, 10, "bold")).pack(anchor="w", pady=(2, 3))
        e_mail = ttk.Entry(self.f_sv_login, textvariable=self.sv_email, width=50)
        e_mail.pack(fill="x", pady=(0, 10))

        tk.Label(self.f_sv_login, text="Mật khẩu", bg=PALETTE["bg_card"], fg=PALETTE["text_main"], font=(UI_FONT, 10, "bold")).pack(anchor="w", pady=(0, 3))
        self.sv_pw_entry = ttk.Entry(self.f_sv_login, textvariable=self.sv_pw, show="*", width=50)
        self.sv_pw_entry.pack(fill="x", pady=(0, 6))
        self.sv_pw_entry.bind("<Return>", lambda _e: self._submit_login("student"))

        opt_row = tk.Frame(self.f_sv_login, bg=PALETTE["bg_card"])
        opt_row.pack(fill="x", pady=(0, 12))
        ttk.Checkbutton(
            opt_row,
            text="Hiện mật khẩu",
            variable=self.sv_show,
            command=lambda: self.sv_pw_entry.configure(show="" if self.sv_show.get() else "*"),
        ).pack(side="left")

        forgot_lbl = tk.Label(
            opt_row,
            text="Quên mật khẩu?",
            bg=PALETTE["bg_card"],
            fg=PALETTE["primary"],
            font=(UI_FONT, 9, "bold"),
            cursor="hand2",
        )
        forgot_lbl.pack(side="right")
        forgot_lbl.bind("<Button-1>", lambda _e: self._set_student_submode("forgot"))

        FlatButton(
            self.f_sv_login,
            "Đăng nhập Sinh viên",
            lambda: self._submit_login("student"),
            bg=PALETTE["primary"],
            hover_bg=PALETTE["primary_hover"],
            font=(UI_FONT, 11, "bold"),
            pady=10,
        ).pack(fill="x", pady=(0, 12))

        footer = tk.Frame(self.f_sv_login, bg=PALETTE["bg_card"])
        footer.pack(fill="x")
        tk.Label(footer, text="Chưa có tài khoản sinh viên? ", bg=PALETTE["bg_card"], fg=PALETTE["text_muted"], font=(UI_FONT, 10)).pack(side="left")
        reg_link = tk.Label(
            footer,
            text="Đăng ký theo lớp ngay →",
            bg=PALETTE["bg_card"],
            fg=PALETTE["primary"],
            font=(UI_FONT, 10, "bold"),
            cursor="hand2",
        )
        reg_link.pack(side="left")
        reg_link.bind("<Button-1>", lambda _e: self._set_student_submode("register"))

    def _build_student_register_form(self) -> None:
        self.f_sv_reg = tk.Frame(self.body_container, bg=PALETTE["bg_card"])
        self.reg_name = tk.StringVar()
        self.reg_email = tk.StringVar()
        self.reg_mssv = tk.StringVar()
        self.reg_phone = tk.StringVar()
        self.reg_pw = tk.StringVar()
        self.reg_pw2 = tk.StringVar()

        grid = tk.Frame(self.f_sv_reg, bg=PALETTE["bg_card"])
        grid.pack(fill="x")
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
            tk.Label(grid, text=lbl, bg=PALETTE["bg_card"], fg=PALETTE["text_main"], font=(UI_FONT, 9, "bold")).grid(row=r, column=c, sticky="w", pady=3)
            ttk.Entry(grid, textvariable=var, width=22, show="*" if secret else "").grid(row=r, column=c + 1, sticky="ew", padx=(6, 12), pady=3)
        grid.columnconfigure(1, weight=1)
        grid.columnconfigure(3, weight=1)

        cls_box = ttk.LabelFrame(self.f_sv_reg, text="Chọn Cộng đồng học tập (Trường → Lớp)", padding=8)
        cls_box.pack(fill="x", pady=8)
        self.reg_cascade = _AuthCascadePicker(
            cls_box,
            self._get_server_url,
            lambda msg: self.set_feedback(msg, is_error=True),
        )
        self.reg_cascade.pack(fill="x")

        btn_row = tk.Frame(self.f_sv_reg, bg=PALETTE["bg_card"])
        btn_row.pack(fill="x", pady=(4, 0))
        FlatButton(
            btn_row,
            "Tạo tài khoản & Vào app",
            self._submit_register,
            bg=PALETTE["primary"],
            hover_bg=PALETTE["primary_hover"],
            pady=9,
        ).pack(side="left", fill="x", expand=True, padx=(0, 8))
        FlatButton(
            btn_row,
            "← Quay lại Đăng nhập",
            lambda: self._set_student_submode("login"),
            bg="#e2e8f0",
            hover_bg="#cbd5e1",
            fg=PALETTE["text_main"],
            pady=9,
        ).pack(side="left")

    def _build_forgot_pw_form(self) -> None:
        self.f_sv_forgot = tk.Frame(self.body_container, bg=PALETTE["bg_card"])
        self.fp_email = tk.StringVar()
        self.fp_otp = tk.StringVar()
        self.fp_new_pw = tk.StringVar()

        tk.Label(self.f_sv_forgot, text="Email đã đăng ký", bg=PALETTE["bg_card"], fg=PALETTE["text_main"], font=(UI_FONT, 10, "bold")).pack(anchor="w")
        row_otp = tk.Frame(self.f_sv_forgot, bg=PALETTE["bg_card"])
        row_otp.pack(fill="x", pady=(4, 8))
        ttk.Entry(row_otp, textvariable=self.fp_email).pack(side="left", fill="x", expand=True, padx=(0, 8))
        FlatButton(
            row_otp,
            "Gửi mã OTP",
            self._submit_request_otp,
            bg=PALETTE["student_soft"],
            hover_bg="#dbeafe",
            fg=PALETTE["primary"],
            border_color="#bfdbfe",
            pady=6,
        ).pack(side="left")

        tk.Label(self.f_sv_forgot, text="Mã OTP (6 số)", bg=PALETTE["bg_card"], fg=PALETTE["text_main"], font=(UI_FONT, 10, "bold")).pack(anchor="w")
        ttk.Entry(self.f_sv_forgot, textvariable=self.fp_otp).pack(fill="x", pady=(3, 8))

        tk.Label(self.f_sv_forgot, text="Mật khẩu mới (>= 6 ký tự)", bg=PALETTE["bg_card"], fg=PALETTE["text_main"], font=(UI_FONT, 10, "bold")).pack(anchor="w")
        ttk.Entry(self.f_sv_forgot, textvariable=self.fp_new_pw, show="*").pack(fill="x", pady=(3, 12))

        btns = tk.Frame(self.f_sv_forgot, bg=PALETTE["bg_card"])
        btns.pack(fill="x")
        FlatButton(
            btns,
            "Xác nhận đổi mật khẩu",
            self._submit_reset_pw,
            bg=PALETTE["primary"],
            hover_bg=PALETTE["primary_hover"],
            pady=9,
        ).pack(side="left", fill="x", expand=True, padx=(0, 8))
        FlatButton(
            btns,
            "← Quay lại",
            lambda: self._set_student_submode("login"),
            bg="#e2e8f0",
            hover_bg="#cbd5e1",
            fg=PALETTE["text_main"],
            pady=9,
        ).pack(side="left")

    def _build_admin_login_form(self) -> None:
        self.f_admin_login = tk.Frame(self.body_container, bg=PALETTE["bg_card"])
        self.adm_email = tk.StringVar()
        self.adm_pw = tk.StringVar()
        self.adm_show = tk.BooleanVar(value=False)

        banner = tk.Label(
            self.f_admin_login,
            text="🛡️ Cổng dành riêng cho Quản trị viên (QuanTriVien).\nHỗ trợ kiểm duyệt nội dung vi phạm, quản lý tài khoản, Cây Trường–Lớp & Campus.",
            bg=PALETTE["admin_soft"],
            fg="#312e81",
            font=(UI_FONT, 9),
            justify="left",
            padx=12,
            pady=8,
            wraplength=500,
        )
        banner.pack(fill="x", pady=(0, 12))

        tk.Label(self.f_admin_login, text="Email Quản trị viên", bg=PALETTE["bg_card"], fg=PALETTE["text_main"], font=(UI_FONT, 10, "bold")).pack(anchor="w", pady=(0, 3))
        ttk.Entry(self.f_admin_login, textvariable=self.adm_email, width=50).pack(fill="x", pady=(0, 10))

        tk.Label(self.f_admin_login, text="Mật khẩu Quản trị", bg=PALETTE["bg_card"], fg=PALETTE["text_main"], font=(UI_FONT, 10, "bold")).pack(anchor="w", pady=(0, 3))
        self.adm_pw_entry = ttk.Entry(self.f_admin_login, textvariable=self.adm_pw, show="*", width=50)
        self.adm_pw_entry.pack(fill="x", pady=(0, 6))
        self.adm_pw_entry.bind("<Return>", lambda _e: self._submit_login("admin"))

        ttk.Checkbutton(
            self.f_admin_login,
            text="Hiện mật khẩu",
            variable=self.adm_show,
            command=lambda: self.adm_pw_entry.configure(show="" if self.adm_show.get() else "*"),
        ).pack(anchor="w", pady=(0, 12))

        FlatButton(
            self.f_admin_login,
            "Đăng nhập vào Cổng Quản trị",
            lambda: self._submit_login("admin"),
            bg=PALETTE["admin"],
            hover_bg=PALETTE["admin_hover"],
            font=(UI_FONT, 11, "bold"),
            pady=10,
        ).pack(fill="x")

    def set_connection_badge(self, text: str, ok: bool | None) -> None:
        if ok is True:
            self.conn_badge.configure(text=f"● {text}", bg=PALETTE["success_bg"], fg=PALETTE["success"])
        elif ok is False:
            self.conn_badge.configure(text=f"● {text}", bg=PALETTE["danger_bg"], fg=PALETTE["danger"])
        else:
            self.conn_badge.configure(text=f"● {text}", bg=PALETTE["bg_card"], fg=PALETTE["text_muted"])

    def set_feedback(self, message: str, *, is_error: bool = False) -> None:
        if not message:
            self.feedback_banner.pack_forget()
            return
        bg = PALETTE["danger_bg"] if is_error else PALETTE["success_bg"]
        fg = PALETTE["danger"] if is_error else PALETTE["success"]
        self.feedback_banner.configure(text=message, bg=bg, fg=fg)
        self.feedback_banner.pack(fill="x", pady=(0, 10), before=self.body_container)

    def reset_inputs(self) -> None:
        """Clear sensitive form fields and banners when returning to the Auth Gate on logout."""
        for var in (
            self.sv_pw,
            self.adm_pw,
            self.reg_name,
            self.reg_email,
            self.reg_mssv,
            self.reg_phone,
            self.reg_pw,
            self.reg_pw2,
            self.fp_email,
            self.fp_otp,
            self.fp_new_pw,
        ):
            var.set("")
        self.set_feedback("")

    def reload_communities_on_server_change(self) -> None:
        self._cascade_loaded = False
        if self._portal_mode == "student" and self._student_submode == "register":
            self._cascade_loaded = True
            self.reg_cascade.load_roots()

    def _hide_all_forms(self) -> None:
        for frame in (self.f_sv_login, self.f_sv_reg, self.f_sv_forgot, self.f_admin_login):
            frame.pack_forget()

    def set_portal_mode(self, mode: str) -> None:
        self._portal_mode = mode
        self.set_feedback("")
        self._hide_all_forms()
        if mode == "admin":
            self.btn_role_student.configure_style(bg=PALETTE["bg_subtle"], hover_bg="#e2e8f0", fg=PALETTE["text_muted"])
            self.btn_role_admin.configure_style(bg=PALETTE["admin"], hover_bg=PALETTE["admin_hover"], fg="#ffffff")
            self.card_title.configure(text="Đăng nhập Quản trị viên")
            self.card_subtitle.configure(text="Điều hành hệ thống, kiểm duyệt nội dung và quản lý đơn vị đào tạo.")
            self.f_admin_login.pack(fill="both", expand=True)
        else:
            self.btn_role_student.configure_style(bg=PALETTE["primary"], hover_bg=PALETTE["primary_hover"], fg="#ffffff")
            self.btn_role_admin.configure_style(bg=PALETTE["bg_subtle"], hover_bg="#e2e8f0", fg=PALETTE["text_muted"])
            self._set_student_submode("login")

    def _set_student_submode(self, submode: str) -> None:
        self._student_submode = submode
        self.set_feedback("")
        self._hide_all_forms()
        if submode == "register":
            self.card_title.configure(text="Tạo tài khoản Sinh viên")
            self.card_subtitle.configure(text="Tham gia cộng đồng theo đúng Lớp, Khoa và Trường của bạn.")
            self.f_sv_reg.pack(fill="both", expand=True)
            if not self._cascade_loaded:
                self._cascade_loaded = True
                self.reg_cascade.load_roots()
        elif submode == "forgot":
            self.card_title.configure(text="Khôi phục mật khẩu qua OTP")
            self.card_subtitle.configure(text="Nhập email đã đăng ký để nhận mã xác thực 6 số.")
            self.f_sv_forgot.pack(fill="both", expand=True)
        else:
            self.card_title.configure(text="Chào mừng trở lại StudentLife")
            self.card_subtitle.configure(text="Đăng nhập để xem bảng tin, nhắn tin và chia sẻ tài liệu cùng lớp.")
            self.f_sv_login.pack(fill="both", expand=True)

    def _submit_login(self, portal_mode: str) -> None:
        email = (self.adm_email.get() if portal_mode == "admin" else self.sv_email.get()).strip()
        pw = self.adm_pw.get() if portal_mode == "admin" else self.sv_pw.get()
        if not email or not pw:
            self.set_feedback("Vui lòng nhập đầy đủ Email và Mật khẩu.", is_error=True)
            return

        base = self._get_server_url()
        self.set_feedback("Đang xác thực tài khoản trên Server...", is_error=False)

        def on_done(res):
            status, data = res
            if status != 200 or not data.get("access_token"):
                self.set_feedback(data.get("detail", f"Đăng nhập thất bại (HTTP {status})."), is_error=True)
                return

            user = data.get("user") or {}
            role = user.get("VaiTro", "SinhVien")
            if portal_mode == "admin" and role != "QuanTriVien":
                tok = data["access_token"]
                threading.Thread(
                    target=lambda: http_json(f"{base}/api/m01/auth/logout", "POST", {}, token=tok),
                    daemon=True,
                ).start()
                self.set_feedback(
                    "Tài khoản này có vai trò Sinh viên, không có quyền Quản trị viên. Vui lòng chuyển sang Cổng Sinh viên!",
                    is_error=True,
                )
                return

            self.sv_pw.set("")
            self.adm_pw.set("")
            self.set_feedback("")
            self._on_authenticated(data, portal_mode)

        run_async_tk(self, lambda: http_json(f"{base}/api/m01/auth/login", "POST", {"email": email, "password": pw}), on_done)

    def _submit_register(self) -> None:
        pw = self.reg_pw.get()
        if pw != self.reg_pw2.get():
            self.set_feedback("Mật khẩu xác nhận không khớp.", is_error=True)
            return
        lop_id = self.reg_cascade.selected_lop_id()
        if lop_id is None:
            self.set_feedback("Vui lòng chọn đầy đủ đến cấp Lớp sinh hoạt.", is_error=True)
            return

        payload = {
            "ho_ten": self.reg_name.get().strip(),
            "email": self.reg_email.get().strip(),
            "password": pw,
            "ma_lop": lop_id,
            "ma_sinh_vien": self.reg_mssv.get().strip() or None,
            "so_dien_thoai": self.reg_phone.get().strip() or None,
        }
        base = self._get_server_url()
        self.set_feedback("Đang đăng ký tài khoản sinh viên...", is_error=False)

        def on_done(res):
            status, data = res
            if status == 201 and data.get("access_token"):
                self.reg_pw.set("")
                self.reg_pw2.set("")
                self.set_feedback("")
                self._on_authenticated(data, "student")
            else:
                self.set_feedback(data.get("detail", f"Đăng ký thất bại (HTTP {status})."), is_error=True)

        run_async_tk(self, lambda: http_json(f"{base}/api/m01/auth/register", "POST", payload), on_done)

    def _submit_request_otp(self) -> None:
        email = self.fp_email.get().strip()
        if not email:
            self.set_feedback("Vui lòng nhập email đã đăng ký.", is_error=True)
            return
        base = self._get_server_url()

        def on_done(res):
            status, data = res
            if status == 200:
                demo = data.get("demo_otp")
                msg = data.get("message", "Đã gửi mã OTP.")
                if demo:
                    self.fp_otp.set(demo)
                    msg += f" | Mã OTP demo: {demo}"
                self.set_feedback(msg, is_error=False)
            else:
                self.set_feedback(data.get("detail", f"Không gửi được OTP (HTTP {status})."), is_error=True)

        run_async_tk(self, lambda: http_json(f"{base}/api/m01/auth/forgot-otp", "POST", {"email": email}), on_done)

    def _submit_reset_pw(self) -> None:
        email = self.fp_email.get().strip()
        otp = self.fp_otp.get().strip()
        new_pw = self.fp_new_pw.get()
        if not email or not otp or not new_pw:
            self.set_feedback("Vui lòng nhập đầy đủ Email, OTP và Mật khẩu mới.", is_error=True)
            return
        base = self._get_server_url()

        def on_done(res):
            status, data = res
            if status == 200:
                self.fp_otp.set("")
                self.fp_new_pw.set("")
                self._set_student_submode("login")
                self.sv_email.set(email)
                self.set_feedback(data.get("message", "Đổi mật khẩu thành công. Hãy đăng nhập lại."), is_error=False)
            else:
                self.set_feedback(data.get("detail", f"Đặt lại mật khẩu thất bại (HTTP {status})."), is_error=True)

        run_async_tk(
            self,
            lambda: http_json(f"{base}/api/m01/auth/reset-pw", "POST", {"email": email, "otp": otp, "new_password": new_pw}),
            on_done,
        )
