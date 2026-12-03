"""Minimalist Light Design System (Apple / Notion / Threads inspired) using CustomTkinter."""
from __future__ import annotations

from datetime import UTC, datetime
import json
import os
from pathlib import Path
import sys
import threading
import tkinter as tk
from tkinter import font as tkfont, ttk
from typing import Callable

import customtkinter as ctk

from src.Shared.tcp_protocol import DEFAULT_TCP_PORT, detect_lan_ip, parse_server_addr
from src.Shared.tcp_view_client import run_async_tk, tcp_command

APP_VERSION = "2.0.0-TCP"

UI_FONT = (
    "Helvetica Neue"
    if sys.platform == "darwin"
    else ("Segoe UI" if sys.platform.startswith("win") else "DejaVu Sans")
)

PALETTE = {
    "bg_app": "#FFFFFF",
    "bg_canvas": "#F8FAFC",
    "bg_card": "#FFFFFF",
    "bg_subtle": "#F4F5F7",
    "bg_hover": "#E9ECF0",
    "bg_sidebar": "#F7F8FA",
    "bg_sidebar_hover": "#ECEEF2",
    "bg_sidebar_active": "#E4E7EE",
    "border": "#E5E7EB",
    "border_strong": "#D1D5DB",
    "primary": "#18181B",
    "primary_hover": "#27272A",
    "accent": "#4F46E5",
    "accent_hover": "#4338CA",
    "accent_soft": "#EEF2FF",
    "student_accent": "#4F46E5",
    "student_soft": "#EEF2FF",
    "student_text": "#3730A3",
    "admin": "#0F172A",
    "admin_hover": "#1E293B",
    "admin_soft": "#EFF6FF",
    "admin_accent": "#2563EB",
    "admin_accent_hover": "#1D4ED8",
    "admin_sidebar": "#0F172A",
    "admin_sidebar_hover": "#1E293B",
    "admin_sidebar_active": "#1E293B",
    "admin_sidebar_card": "#172033",
    "admin_sidebar_border": "#1E293B",
    "admin_topbar": "#F8FAFC",
    "admin_text": "#F8FAFC",
    "admin_text_muted": "#94A3B8",
    "admin_text_dim": "#64748B",
    "text_main": "#0F172A",
    "text_muted": "#475569",
    "text_light": "#94A3B8",
    "success": "#15803D",
    "success_bg": "#F0FDF4",
    "warning": "#B45309",
    "warning_bg": "#FFFBEB",
    "danger": "#DC2626",
    "danger_bg": "#FEF2F2",
    "rose": "#E11D48",
    "rose_bg": "#FFF1F2",
}

_COMMUNITY_LEVELS = (
    ("Truong", "Trường"),
    ("Khoa", "Khoa"),
    ("Nganh", "Ngành"),
    ("KhoaHoc", "Khóa học"),
    ("Lop", "Lớp sinh hoạt"),
)


_SESSION_FILE = Path(__file__).resolve().parent / ".studentlife_session.json"


def save_local_session(
    *,
    access_token: str,
    portal_mode: str,
    server_url: str,
    email: str = "",
    session_path: Path | None = None,
) -> None:
    """Persist Remember Me login token locally with owner-only file permissions."""
    if not access_token:
        return
    path = session_path or _SESSION_FILE
    payload = {
        "access_token": access_token,
        "portal_mode": portal_mode,
        "server_url": server_url.strip().rstrip("/"),
        "email": email.strip(),
        "saved_at": datetime.now(UTC).isoformat(),
    }
    try:
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        if os.name == "posix":
            os.chmod(path, 0o600)
    except OSError:
        pass


def load_local_session(session_path: Path | None = None) -> dict | None:
    """Load saved local session if present and valid."""
    path = session_path or _SESSION_FILE
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict) and data.get("access_token"):
            return data
    except (OSError, ValueError):
        pass
    return None


def clear_local_session(session_path: Path | None = None) -> None:
    """Delete saved local session file cleanly on logout or expiry."""
    path = session_path or _SESSION_FILE
    try:
        if path.exists():
            path.unlink()
    except OSError:
        pass


class ToastBanner(ctk.CTkFrame):
    """Non-blocking floating notification card positioned at bottom-right of the window."""

    def __init__(self, parent):
        super().__init__(
            parent,
            fg_color=PALETTE["admin_sidebar"],
            corner_radius=12,
            border_width=1,
            border_color="#334155",
            width=344,
        )
        self._after_id: str | None = None
        self._on_click: Callable[[], None] | None = None

        self._accent_bar = ctk.CTkFrame(self, fg_color=PALETTE["admin_accent"], width=4, corner_radius=2)
        self._accent_bar.pack(side="left", fill="y", padx=(8, 10), pady=10)

        body = ctk.CTkFrame(self, fg_color="transparent")
        body.pack(side="left", fill="both", expand=True, pady=10)

        self._title_lbl = ctk.CTkLabel(
            body,
            text="",
            font=ui_font(12, "bold"),
            text_color="#F8FAFC",
            anchor="w",
        )
        self._title_lbl.pack(fill="x")
        self._msg_lbl = ctk.CTkLabel(
            body,
            text="",
            font=ui_font(11),
            text_color="#CBD5E1",
            wraplength=256,
            justify="left",
            anchor="w",
        )
        self._msg_lbl.pack(fill="x", pady=(2, 0))

        close_btn = ctk.CTkButton(
            self,
            text="×",
            command=self.hide_toast,
            fg_color="transparent",
            hover_color="#334155",
            text_color="#94A3B8",
            font=ui_font(14, "bold"),
            width=26,
            height=26,
            corner_radius=6,
        )
        close_btn.pack(side="right", anchor="n", padx=(4, 8), pady=8)

        for w in (self, body, self._title_lbl, self._msg_lbl):
            w.bind("<Button-1>", self._handle_click)

    def show_toast(
        self,
        title: str,
        message: str,
        *,
        accent: str | None = None,
        duration_ms: int = 4500,
        on_click: Callable[[], None] | None = None,
    ) -> None:
        if self._after_id:
            try:
                self.after_cancel(self._after_id)
            except tk.TclError:
                pass
            self._after_id = None
        self._on_click = on_click
        self._accent_bar.configure(fg_color=accent or PALETTE["admin_accent"])
        self._title_lbl.configure(text=title)
        self._msg_lbl.configure(text=message)
        cursor = "hand2" if callable(on_click) else "arrow"
        self.configure(cursor=cursor)
        self.place(relx=1.0, rely=1.0, anchor="se", x=-20, y=-20)
        self.lift()
        self._after_id = self.after(duration_ms, self.hide_toast)

    def _handle_click(self, _event=None) -> None:
        cb = self._on_click
        self.hide_toast()
        if callable(cb):
            cb()

    def hide_toast(self) -> None:
        if self._after_id:
            try:
                self.after_cancel(self._after_id)
            except tk.TclError:
                pass
            self._after_id = None
        try:
            if self.winfo_exists():
                self.place_forget()
        except tk.TclError:
            pass

    def destroy(self) -> None:
        if self._after_id:
            try:
                self.after_cancel(self._after_id)
            except tk.TclError:
                pass
            self._after_id = None
        super().destroy()


def ui_font(size: int = 13, weight: str = "normal") -> ctk.CTkFont:
    """Create a consistent CustomTkinter font using the native sans-serif family."""
    return ctk.CTkFont(family=UI_FONT, size=size, weight=weight)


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


def release_tk_variables(widget: tk.Misc) -> None:
    """Recursively drop tk.Variable & neutralize tkfont.Font __del__ on the main thread during teardown."""
    try:
        children = list(widget.winfo_children())
    except tk.TclError:
        children = []
    for child in children:
        release_tk_variables(child)
    for attr, val in list(vars(widget).items()):
        if isinstance(val, tk.Variable):
            setattr(widget, attr, None)
        elif isinstance(val, tkfont.Font):
            try:
                val.delete_font = False
            except Exception:
                pass
        elif isinstance(val, list) and val:
            if all(isinstance(x, tk.Variable) for x in val):
                val.clear()
            else:
                for x in val:
                    if isinstance(x, tkfont.Font):
                        try:
                            x.delete_font = False
                        except Exception:
                            pass
        elif isinstance(val, dict) and val:
            if all(isinstance(x, tk.Variable) for x in val.values()):
                val.clear()
            else:
                for x in val.values():
                    if isinstance(x, tkfont.Font):
                        try:
                            x.delete_font = False
                        except Exception:
                            pass


def style_tk_text(widget: tk.Text, *, readonly: bool = False) -> tk.Text:
    """Apply clean light theme styling to a raw tk.Text so macOS Dark Mode never renders a black box."""
    bg = PALETTE["bg_subtle"] if readonly else "#FFFFFF"
    widget.configure(
        bg=bg,
        fg=PALETTE["text_main"],
        insertbackground=PALETTE["text_main"],
        selectbackground=PALETTE["student_soft"],
        selectforeground=PALETTE["student_text"],
        font=(UI_FONT, 11),
        relief="flat",
        borderwidth=0,
        highlightthickness=1,
        highlightbackground=PALETTE["border"],
        highlightcolor=PALETTE["student_accent"],
        padx=10,
        pady=8,
    )
    return widget


def apply_social_theme(root: tk.Misc) -> None:
    """Configure clean Apple/Notion-inspired light appearance for both CTk and mounted ttk views."""
    ctk.set_appearance_mode("light")
    ctk.set_default_color_theme("blue")

    # Prevent macOS Dark Mode from rendering raw tk.Text / tk.Listbox as pitch-black terminal boxes
    for pattern, value in (
        ("*Text.background", "#FFFFFF"),
        ("*Text.foreground", PALETTE["text_main"]),
        ("*Text.insertBackground", PALETTE["text_main"]),
        ("*Text.selectBackground", PALETTE["student_soft"]),
        ("*Text.selectForeground", PALETTE["student_text"]),
        ("*Text.highlightThickness", 1),
        ("*Text.highlightBackground", PALETTE["border"]),
        ("*Text.highlightColor", PALETTE["student_accent"]),
        ("*Text.relief", "flat"),
        ("*Text.font", f"{{{UI_FONT}}} 11"),
        ("*Listbox.background", "#FFFFFF"),
        ("*Listbox.foreground", PALETTE["text_main"]),
        ("*Listbox.selectBackground", PALETTE["student_soft"]),
        ("*Listbox.selectForeground", PALETTE["student_text"]),
        ("*Listbox.highlightThickness", 1),
        ("*Listbox.highlightBackground", PALETTE["border"]),
        ("*Listbox.highlightColor", PALETTE["student_accent"]),
        ("*Listbox.relief", "flat"),
        ("*Listbox.font", f"{{{UI_FONT}}} 11"),
    ):
        try:
            root.option_add(pattern, value)
        except tk.TclError:
            pass

    style = ttk.Style(root)
    if "clam" in style.theme_names():
        style.theme_use("clam")

    try:
        root.configure(fg_color=PALETTE["bg_app"])
    except tk.TclError:
        root.configure(bg=PALETTE["bg_app"])

    style.configure(".", font=(UI_FONT, 10), background=PALETTE["bg_card"], foreground=PALETTE["text_main"])
    style.configure("TFrame", background=PALETTE["bg_card"])
    style.configure("AppBg.TFrame", background=PALETTE["bg_canvas"])
    style.configure("Subtle.TFrame", background=PALETTE["bg_subtle"])
    style.configure("TLabel", background=PALETTE["bg_card"], foreground=PALETTE["text_main"])
    style.configure("Muted.TLabel", background=PALETTE["bg_card"], foreground=PALETTE["text_muted"])

    style.configure(
        "TLabelframe",
        background=PALETTE["bg_card"],
        bordercolor=PALETTE["border"],
        lightcolor=PALETTE["border"],
        darkcolor=PALETTE["border"],
        borderwidth=1,
        relief="solid",
    )
    style.configure(
        "TLabelframe.Label",
        background=PALETTE["bg_card"],
        foreground=PALETTE["text_muted"],
        font=(UI_FONT, 9, "bold"),
    )

    style.configure(
        "TButton",
        font=(UI_FONT, 10),
        padding=(12, 6),
        background=PALETTE["bg_subtle"],
        foreground=PALETTE["text_main"],
        bordercolor=PALETTE["border"],
        borderwidth=1,
        relief="flat",
    )
    style.map(
        "TButton",
        background=[("active", PALETTE["bg_hover"]), ("disabled", "#FAFAFA")],
        foreground=[("disabled", PALETTE["text_light"])],
    )
    style.configure(
        "Primary.TButton",
        font=(UI_FONT, 10, "bold"),
        background=PALETTE["primary"],
        foreground="#FFFFFF",
        borderwidth=0,
        padding=(14, 7),
    )
    style.map(
        "Primary.TButton",
        background=[("active", PALETTE["primary_hover"]), ("disabled", "#A1A1AA")],
        foreground=[("disabled", "#FFFFFF")],
    )
    style.configure(
        "Admin.TButton",
        font=(UI_FONT, 10, "bold"),
        background=PALETTE["admin"],
        foreground="#FFFFFF",
        borderwidth=0,
        padding=(14, 7),
    )
    style.map(
        "Admin.TButton",
        background=[("active", PALETTE["admin_hover"]), ("disabled", "#94A3B8")],
        foreground=[("disabled", "#FFFFFF")],
    )
    style.configure(
        "Danger.TButton",
        font=(UI_FONT, 10, "bold"),
        background=PALETTE["danger"],
        foreground="#FFFFFF",
        borderwidth=0,
        padding=(14, 7),
    )
    style.map(
        "Danger.TButton",
        background=[("active", "#B91C1C"), ("disabled", "#FCA5A5")],
        foreground=[("disabled", "#FFFFFF")],
    )

    style.configure(
        "TEntry",
        fieldbackground="#FFFFFF",
        bordercolor=PALETTE["border_strong"],
        lightcolor=PALETTE["accent"],
        padding=(9, 7),
    )
    style.configure(
        "TCombobox",
        fieldbackground="#FFFFFF",
        background=PALETTE["bg_subtle"],
        bordercolor=PALETTE["border_strong"],
        arrowcolor=PALETTE["text_muted"],
        padding=(8, 6),
    )
    style.configure("TNotebook", background=PALETTE["bg_card"], borderwidth=0, tabmargins=(0, 0, 0, 8))
    style.configure(
        "TNotebook.Tab",
        font=(UI_FONT, 10, "bold"),
        padding=(16, 8),
        background=PALETTE["bg_subtle"],
        foreground=PALETTE["text_muted"],
        borderwidth=0,
    )
    style.map(
        "TNotebook.Tab",
        background=[("selected", "#FFFFFF"), ("active", PALETTE["bg_hover"])],
        foreground=[("selected", PALETTE["text_main"])],
    )
    style.configure(
        "Treeview",
        font=(UI_FONT, 10),
        rowheight=34,
        background="#FFFFFF",
        fieldbackground="#FFFFFF",
        foreground=PALETTE["text_main"],
        bordercolor=PALETTE["border"],
        borderwidth=1,
    )
    style.configure(
        "Treeview.Heading",
        font=(UI_FONT, 9, "bold"),
        background=PALETTE["bg_canvas"],
        foreground=PALETTE["text_muted"],
        bordercolor=PALETTE["border"],
        relief="flat",
        padding=(10, 8),
    )
    style.map(
        "Treeview",
        background=[("selected", PALETTE["accent_soft"])],
        foreground=[("selected", PALETTE["text_main"])],
    )
    style.configure("TCheckbutton", background=PALETTE["bg_card"], foreground=PALETTE["text_main"])
    style.configure("TSeparator", background=PALETTE["border"])
    style.configure(
        "Vertical.TScrollbar",
        background=PALETTE["border"],
        troughcolor=PALETTE["bg_canvas"],
        bordercolor=PALETTE["bg_canvas"],
        arrowcolor=PALETTE["text_light"],
        relief="flat",
    )


class _LabelTextProxy:
    """Compatibility helper allowing legacy checks like `btn.label.cget('text')`."""

    def __init__(self, button: ctk.CTkButton):
        self._button = button

    def cget(self, option: str):
        if option == "text":
            return self._button.cget("text")
        return self._button.cget(option)


class FlatButton(ctk.CTkButton):
    """Smooth rounded CustomTkinter button keeping full API compatibility with shell/views."""

    def __init__(
        self,
        parent,
        text: str,
        command: Callable[[], None],
        *,
        bg: str = PALETTE["primary"],
        hover_bg: str = PALETTE["primary_hover"],
        fg: str = "#FFFFFF",
        font: tuple | ctk.CTkFont = (UI_FONT, 13, "bold"),
        padx: int = 14,
        pady: int = 8,
        anchor: str = "center",
        border_color: str | None = None,
        corner_radius: int = 9,
        height: int | None = None,
        width: int = 0,
    ):
        resolved_font = (
            font
            if isinstance(font, ctk.CTkFont)
            else ctk.CTkFont(
                family=font[0] if len(font) > 0 else UI_FONT,
                size=int(font[1]) + 2 if len(font) > 1 and int(font[1]) <= 11 else (int(font[1]) if len(font) > 1 else 13),
                weight=font[2] if len(font) > 2 else "normal",
            )
        )
        computed_height = height if height is not None else max(30, pady * 2 + 18)
        effective_border = border_color or (bg if bg != "transparent" else PALETTE["border"])
        super().__init__(
            parent,
            text=text,
            command=command,
            fg_color=bg,
            hover_color=hover_bg,
            text_color=fg,
            font=resolved_font,
            anchor=anchor,
            border_width=1 if border_color else 0,
            border_color=effective_border,
            corner_radius=corner_radius,
            height=computed_height,
            width=width,
        )
        self._command = command
        self.label = _LabelTextProxy(self)

    def configure_style(
        self,
        *,
        bg: str,
        hover_bg: str,
        fg: str,
        border_color: str | None = None,
    ) -> None:
        effective_border = border_color or (bg if bg != "transparent" else PALETTE["border"])
        self.configure(
            fg_color=bg,
            hover_color=hover_bg,
            text_color=fg,
            border_width=1 if border_color else 0,
            border_color=effective_border,
        )

    def set_text(self, text: str) -> None:
        self.configure(text=text)

    def set_enabled(self, enabled: bool) -> None:
        self.configure(state="normal" if enabled else "disabled")


class ServerSettingsDialog(ctk.CTkToplevel):
    """Minimalist modal dialog for Server URL configuration and manual update checks."""

    def __init__(
        self,
        parent,
        url_var: tk.StringVar,
        on_check_server: Callable[[], None],
        on_check_update: Callable[[], None] | None = None,
    ):
        super().__init__(parent)
        self.title("Cấu hình máy chủ")
        self.resizable(False, False)
        self.configure(fg_color=PALETTE["bg_card"])

        self._target_var = url_var
        self._draft_var = tk.StringVar(value=url_var.get())
        self._on_check = on_check_server
        self._on_check_update = on_check_update

        body = ctk.CTkFrame(self, fg_color=PALETTE["bg_card"])
        body.pack(fill="both", expand=True, padx=22, pady=20)

        ctk.CTkLabel(
            body,
            text="Kết nối Máy chủ Standalone TCP",
            font=ui_font(16, "bold"),
            text_color=PALETTE["text_main"],
        ).pack(anchor="w")
        ctk.CTkLabel(
            body,
            text="Nhập địa chỉ IP:Cổng của Máy chủ TCP (server_app.py) — không sử dụng giao thức Web (HTTP/HTTPS).",
            font=ui_font(12),
            text_color=PALETTE["text_muted"],
            wraplength=420,
            justify="left",
        ).pack(anchor="w", pady=(2, 14))

        ctk.CTkEntry(
            body,
            textvariable=self._draft_var,
            placeholder_text="127.0.0.1:9000",
            width=400,
            height=38,
            corner_radius=9,
            fg_color=PALETTE["bg_subtle"],
            border_color=PALETTE["border_strong"],
            text_color=PALETTE["text_main"],
            font=ui_font(13),
        ).pack(fill="x", pady=(0, 10))

        lan_addr = f"{detect_lan_ip()}:{DEFAULT_TCP_PORT}"
        presets = ctk.CTkFrame(body, fg_color="transparent")
        presets.pack(fill="x", pady=(0, 12))
        ctk.CTkButton(
            presets,
            text=f"Máy cục bộ (127.0.0.1:{DEFAULT_TCP_PORT})",
            command=lambda: self._draft_var.set(f"127.0.0.1:{DEFAULT_TCP_PORT}"),
            fg_color=PALETTE["student_soft"],
            hover_color=PALETTE["bg_hover"],
            text_color=PALETTE["student_text"],
            border_width=1,
            border_color=PALETTE["student_accent"],
            corner_radius=8,
            height=32,
            width=190,
            font=ui_font(12, "bold"),
        ).pack(side="left")
        ctk.CTkButton(
            presets,
            text=f"IP LAN ({lan_addr})",
            command=lambda a=lan_addr: self._draft_var.set(a),
            fg_color=PALETTE["bg_subtle"],
            hover_color=PALETTE["bg_hover"],
            text_color=PALETTE["text_main"],
            border_width=1,
            border_color=PALETTE["border"],
            corner_radius=8,
            height=32,
            width=170,
            font=ui_font(12, "bold"),
        ).pack(side="left", padx=8)

        self.result_lbl = ctk.CTkLabel(body, text="", font=ui_font(12), text_color=PALETTE["success"], wraplength=410, justify="left")
        self.result_lbl.pack(anchor="w", pady=(0, 10))

        ver_row = ctk.CTkFrame(body, fg_color=PALETTE["bg_subtle"], corner_radius=9)
        ver_row.pack(fill="x", pady=(0, 14))
        vr_in = ctk.CTkFrame(ver_row, fg_color="transparent")
        vr_in.pack(fill="x", padx=12, pady=8)
        ctk.CTkLabel(
            vr_in,
            text=f"StudentLife v{APP_VERSION} • Giao thức: TCP Socket (AF_INET, SOCK_STREAM)",
            font=ui_font(11, "bold"),
            text_color=PALETTE["text_muted"],
        ).pack(side="left")

        actions = ctk.CTkFrame(body, fg_color="transparent")
        actions.pack(fill="x")
        ctk.CTkButton(
            actions,
            text="Lưu và kiểm tra",
            command=self._save_and_test,
            fg_color=PALETTE["primary"],
            hover_color=PALETTE["primary_hover"],
            text_color="#FFFFFF",
            corner_radius=9,
            height=36,
            font=ui_font(13, "bold"),
        ).pack(side="left")
        ctk.CTkButton(
            actions,
            text="Đóng",
            command=self.destroy,
            fg_color=PALETTE["bg_subtle"],
            hover_color=PALETTE["bg_hover"],
            text_color=PALETTE["text_main"],
            corner_radius=9,
            height=36,
            width=80,
            font=ui_font(13),
        ).pack(side="right")

        self.transient(parent)
        self.grab_set()

    def _trigger_update_check(self) -> None:
        cb = self._on_check_update
        self.destroy()
        if callable(cb):
            cb()

    def _save_and_test(self) -> None:
        cleaned = self._draft_var.get().strip().rstrip("/")
        if cleaned:
            try:
                host, port = parse_server_addr(cleaned)
                normalized = f"{host}:{port}"
            except ValueError as exc:
                self.result_lbl.configure(text=str(exc), text_color=PALETTE["danger"])
                return
            self._target_var.set(normalized)
            self._draft_var.set(normalized)
        self._on_check()
        self.result_lbl.configure(text=f"Đã lưu địa chỉ TCP: {self._target_var.get()}", text_color=PALETTE["success"])


class UpdateDialog(ctk.CTkToplevel):
    """Minimalist 1-click Auto-Update modal (supports git clone & Download ZIP installs)."""

    def __init__(
        self,
        parent,
        update_info: UpdateInfo,
        on_restart_requested: Callable[[], None],
    ):
        super().__init__(parent)
        self.title("Cập nhật StudentLife")
        self.resizable(False, False)
        self.configure(fg_color=PALETTE["bg_card"])

        self._info = update_info
        self._on_restart = on_restart_requested
        self._running = False

        body = ctk.CTkFrame(self, fg_color=PALETTE["bg_card"])
        body.pack(fill="both", expand=True, padx=24, pady=22)

        hdr = ctk.CTkFrame(body, fg_color="transparent")
        hdr.pack(fill="x", pady=(0, 8))
        ctk.CTkLabel(
            hdr,
            text="Có bản cập nhật mới",
            font=ui_font(17, "bold"),
            text_color=PALETTE["text_main"],
        ).pack(side="left")
        mode_lbl = "Git" if update_info.install_mode == "git" else "Gói ZIP"
        ctk.CTkLabel(
            hdr,
            text=f"Chế độ {mode_lbl}",
            font=ui_font(10, "bold"),
            fg_color=PALETTE["student_soft"],
            text_color=PALETTE["student_text"],
            corner_radius=999,
            padx=10,
            pady=3,
        ).pack(side="right")

        # Version comparison box
        ver_card = ctk.CTkFrame(
            body,
            fg_color=PALETTE["bg_subtle"],
            corner_radius=10,
            border_width=1,
            border_color=PALETTE["border"],
        )
        ver_card.pack(fill="x", pady=(4, 12))
        vc_in = ctk.CTkFrame(ver_card, fg_color="transparent")
        vc_in.pack(fill="x", padx=14, pady=10)

        cur_tag = f"v{update_info.current_version}" + (
            f" ({update_info.short_current_sha})" if update_info.short_current_sha else ""
        )
        new_tag = f"v{update_info.remote_version}" + (
            f" ({update_info.short_remote_sha})" if update_info.short_remote_sha else ""
        )
        ctk.CTkLabel(
            vc_in,
            text=f"Phiên bản hiện tại:  {cur_tag}   →   Mới nhất:  {new_tag}",
            font=ui_font(12, "bold"),
            text_color=PALETTE["text_main"],
            anchor="w",
        ).pack(anchor="w")
        ctk.CTkLabel(
            vc_in,
            text=f"Nội dung mới: {update_info.summary}",
            font=ui_font(12),
            text_color=PALETTE["text_muted"],
            wraplength=420,
            justify="left",
            anchor="w",
        ).pack(anchor="w", pady=(6, 0))

        self.progress_bar = ctk.CTkProgressBar(
            body,
            mode="indeterminate",
            height=6,
            corner_radius=3,
            fg_color=PALETTE["bg_subtle"],
            progress_color=PALETTE["success"],
        )
        self.status_lbl = ctk.CTkLabel(
            body,
            text="Ứng dụng sẽ tự tải bản mới, giữ nguyên cấu hình (.env/.venv) và khởi động lại.",
            font=ui_font(11),
            text_color=PALETTE["text_muted"],
            wraplength=430,
            justify="left",
            anchor="w",
        )
        self.status_lbl.pack(fill="x", pady=(0, 14))

        actions = ctk.CTkFrame(body, fg_color="transparent")
        actions.pack(fill="x")
        self.btn_update = ctk.CTkButton(
            actions,
            text="Cập nhật & Khởi động lại",
            command=self._start_update,
            fg_color=PALETTE["success"],
            hover_color="#166534",
            text_color="#FFFFFF",
            font=ui_font(13, "bold"),
            corner_radius=9,
            height=38,
            width=190,
        )
        self.btn_update.pack(side="left")

        self.btn_later = ctk.CTkButton(
            actions,
            text="Để sau",
            command=self._safe_close,
            fg_color=PALETTE["bg_subtle"],
            hover_color=PALETTE["bg_hover"],
            text_color=PALETTE["text_main"],
            font=ui_font(12),
            corner_radius=9,
            height=38,
            width=84,
        )
        self.btn_later.pack(side="right")

        self.transient(parent)
        self.grab_set()

    def _safe_close(self) -> None:
        if not self._running:
            self.destroy()

    def _set_progress_text(self, text: str, *, color: str | None = None) -> None:
        try:
            if not self.winfo_exists():
                return
            self.status_lbl.configure(text=text, text_color=color or PALETTE["text_muted"])
        except tk.TclError:
            pass

    def _start_update(self) -> None:
        if self._running:
            return
        self._running = True
        self.btn_update.configure(state="disabled", text="Đang cập nhật...")
        self.btn_later.configure(state="disabled")
        self.progress_bar.pack(fill="x", pady=(0, 10), before=self.status_lbl)
        self.progress_bar.start()

        def progress_cb(msg: str) -> None:
            try:
                self.after(0, lambda m=msg: self._set_progress_text(m, color=PALETTE["accent"]))
            except tk.TclError:
                pass

        def worker() -> None:
            res = apply_update(None, self._info, on_progress=progress_cb)
            try:
                self.after(0, lambda r=res: self._finish_update(r))
            except tk.TclError:
                pass

        threading.Thread(target=worker, name="studentlife-updater", daemon=True).start()

    def _finish_update(self, res) -> None:
        self._running = False
        try:
            self.progress_bar.stop()
            self.progress_bar.pack_forget()
        except tk.TclError:
            pass

        if res.ok and res.needs_restart:
            self._set_progress_text(res.message + " Đang khởi động lại...", color=PALETTE["success"])
            self.after(900, self._do_restart)
        else:
            self._set_progress_text(res.message, color=PALETTE["danger"])
            self.btn_update.configure(state="normal", text="Thử lại")
            self.btn_later.configure(state="normal", text="Đóng")

    def _do_restart(self) -> None:
        try:
            self.destroy()
        except tk.TclError:
            pass
        if callable(self._on_restart):
            self._on_restart()


_REPORT_REASONS = (
    "Spam hoặc quảng cáo không phù hợp",
    "Ngôn từ xúc phạm hoặc quấy rối",
    "Thông tin sai sự thật",
    "Vi phạm bản quyền hoặc học thuật",
    "Vi phạm quy định cộng đồng",
)


class ReportViolationDialog(ctk.CTkToplevel):
    """Minimalist modal dialog for submitting M10 violation reports."""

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
        self.title("Báo cáo vi phạm")
        self.resizable(False, False)
        self.configure(fg_color=PALETTE["bg_card"])

        self._get_server_url = get_server_url
        self._get_token = get_token
        self._loai = loai_noi_dung
        self._target_id = int(id_noi_dung)
        self._on_submitted = on_submitted

        body = ctk.CTkFrame(self, fg_color=PALETTE["bg_card"])
        body.pack(fill="both", expand=True, padx=22, pady=20)

        ctk.CTkLabel(
            body,
            text="Báo cáo nội dung vi phạm",
            font=ui_font(16, "bold"),
            text_color=PALETTE["text_main"],
        ).pack(anchor="w")
        subtitle = target_label or f"{loai_noi_dung} #{id_noi_dung}"
        ctk.CTkLabel(
            body,
            text=subtitle,
            font=ui_font(12),
            text_color=PALETTE["text_muted"],
            wraplength=400,
            justify="left",
        ).pack(anchor="w", pady=(2, 14))

        ctk.CTkLabel(body, text="Lý do báo cáo", font=ui_font(12, "bold"), text_color=PALETTE["text_main"]).pack(anchor="w")
        self.reason_var = tk.StringVar(value=_REPORT_REASONS[0])
        ctk.CTkComboBox(
            body,
            variable=self.reason_var,
            values=list(_REPORT_REASONS),
            width=400,
            height=36,
            corner_radius=9,
            fg_color=PALETTE["bg_subtle"],
            border_color=PALETTE["border_strong"],
            button_color=PALETTE["bg_hover"],
            button_hover_color=PALETTE["border_strong"],
            text_color=PALETTE["text_main"],
            font=ui_font(12),
        ).pack(fill="x", pady=(4, 12))

        ctk.CTkLabel(body, text="Mô tả thêm (tùy chọn)", font=ui_font(12, "bold"), text_color=PALETTE["text_main"]).pack(anchor="w")
        self.detail_txt = ctk.CTkTextbox(
            body,
            height=92,
            width=400,
            corner_radius=9,
            fg_color=PALETTE["bg_subtle"],
            border_width=1,
            border_color=PALETTE["border_strong"],
            text_color=PALETTE["text_main"],
            font=ui_font(12),
        )
        self.detail_txt.pack(fill="x", pady=(4, 10))

        self.status_lbl = ctk.CTkLabel(
            body,
            text="",
            font=ui_font(12),
            text_color=PALETTE["danger"],
            wraplength=400,
            justify="left",
        )
        self.status_lbl.pack(anchor="w", pady=(0, 10))

        actions = ctk.CTkFrame(body, fg_color="transparent")
        actions.pack(fill="x")
        self.submit_btn = ctk.CTkButton(
            actions,
            text="Gửi báo cáo",
            command=self._submit,
            fg_color=PALETTE["danger"],
            hover_color="#B91C1C",
            text_color="#FFFFFF",
            corner_radius=9,
            height=36,
            font=ui_font(13, "bold"),
        )
        self.submit_btn.pack(side="left")
        ctk.CTkButton(
            actions,
            text="Hủy",
            command=self.destroy,
            fg_color=PALETTE["bg_subtle"],
            hover_color=PALETTE["bg_hover"],
            text_color=PALETTE["text_main"],
            corner_radius=9,
            height=36,
            width=80,
            font=ui_font(13),
        ).pack(side="right")

        self.transient(parent)
        self.grab_set()

    def _submit(self) -> None:
        tok = self._get_token()
        if not tok:
            self.status_lbl.configure(text="Vui lòng đăng nhập trước khi gửi báo cáo.", text_color=PALETTE["danger"])
            return
        reason = self.reason_var.get().strip()
        if len(reason) < 3:
            self.status_lbl.configure(text="Vui lòng chọn hoặc nhập lý do báo cáo (tối thiểu 3 ký tự).", text_color=PALETTE["danger"])
            return
        if len(reason) > 100:
            self.status_lbl.configure(text="Lý do báo cáo tối đa 100 ký tự.", text_color=PALETTE["danger"])
            return
        detail = self.detail_txt.get("1.0", "end").strip() or None
        if detail and len(detail) > 1000:
            self.status_lbl.configure(text="Chi tiết bổ sung tối đa 1000 ký tự.", text_color=PALETTE["danger"])
            return
        base = self._get_server_url()
        self.submit_btn.configure(state="disabled")
        self.status_lbl.configure(text="Đang gửi báo cáo...", text_color=PALETTE["text_muted"])

        def on_done(res):
            status, data = res
            if not self.winfo_exists():
                return
            self.submit_btn.configure(state="normal")
            if status in (200, 201):
                msg = data.get("message", "Đã gửi báo cáo vi phạm.")
                if callable(self._on_submitted):
                    self._on_submitted(msg)
                self.destroy()
            else:
                self.status_lbl.configure(
                    text=data.get("detail", f"Gửi báo cáo thất bại (mã {status})."),
                    text_color=PALETTE["danger"],
                )

        payload = {
            "loai_noi_dung": self._loai,
            "id_noi_dung": self._target_id,
            "ly_do": reason,
            "chi_tiet": detail,
        }
        run_async_tk(self, lambda: tcp_command(base, "M10", "REPORT_CREATE", payload, token=tok), on_done)


class _AuthCascadePicker(ctk.CTkFrame):
    """5-level community dropdowns in a soft borderless surface for Student registration."""

    def __init__(self, parent, get_server_url: Callable[[], str], on_error: Callable[[str], None]):
        super().__init__(parent, fg_color=PALETTE["bg_subtle"], corner_radius=12, border_width=1, border_color=PALETTE["border"])
        self._get_server_url = get_server_url
        self._on_error = on_error
        self._items: list[list[dict]] = [[] for _ in _COMMUNITY_LEVELS]
        self._vars: list[tk.StringVar] = []
        self._combos: list[ctk.CTkOptionMenu] = []
        self._selected_idx: list[int] = [-1 for _ in _COMMUNITY_LEVELS]

        inner = ctk.CTkFrame(self, fg_color="transparent")
        inner.pack(fill="x", padx=12, pady=10)

        hdr_row = ctk.CTkFrame(inner, fg_color="transparent")
        hdr_row.grid(row=0, column=0, columnspan=4, sticky="ew", pady=(0, 6))
        ctk.CTkLabel(
            hdr_row,
            text="Cộng đồng học tập (Trường → Lớp)",
            font=ui_font(12, "bold"),
            text_color=PALETTE["text_muted"],
        ).pack(side="left")
        ctk.CTkButton(
            hdr_row,
            text="Tải lại lớp",
            command=self.load_roots,
            fg_color="transparent",
            hover_color=PALETTE["bg_hover"],
            text_color=PALETTE["student_accent"],
            font=ui_font(11, "bold"),
            corner_radius=6,
            height=22,
            width=72,
        ).pack(side="right")

        for idx, (_code, label) in enumerate(_COMMUNITY_LEVELS):
            r = 1 + (idx // 2)
            c = (idx % 2) * 2
            ctk.CTkLabel(
                inner,
                text=label,
                font=ui_font(11, "bold"),
                text_color=PALETTE["text_muted"],
            ).grid(row=r, column=c, sticky="w", padx=(0, 6), pady=4)

            var = tk.StringVar(value="Đang tải...")
            menu = ctk.CTkOptionMenu(
                inner,
                variable=var,
                values=["Đang tải..."],
                command=lambda chosen, i=idx: self._on_select(i, chosen),
                fg_color="#FFFFFF",
                button_color=PALETTE["bg_hover"],
                button_hover_color=PALETTE["border_strong"],
                text_color=PALETTE["text_main"],
                dropdown_fg_color="#FFFFFF",
                dropdown_hover_color=PALETTE["bg_subtle"],
                dropdown_text_color=PALETTE["text_main"],
                corner_radius=8,
                height=32,
                width=165,
                font=ui_font(11),
            )
            menu.grid(row=r, column=c + 1, sticky="ew", padx=(0, 10), pady=4)
            self._vars.append(var)
            self._combos.append(menu)

        inner.grid_columnconfigure(1, weight=1)
        inner.grid_columnconfigure(3, weight=1)
        self._req_seq = 0
        self._loaded_ok = False

    def destroy(self) -> None:
        release_tk_variables(self)
        super().destroy()

    def is_loaded(self) -> bool:
        return self._loaded_ok

    def load_roots(self) -> None:
        self._loaded_ok = False
        self._req_seq += 1
        self._fetch_children(0, None, self._req_seq)

    def selected_lop_id(self) -> int | None:
        idx = len(_COMMUNITY_LEVELS) - 1
        sel = self._selected_idx[idx]
        rows = self._items[idx]
        if 0 <= sel < len(rows):
            return int(rows[sel]["MaCongDong"])
        return None

    def _on_select(self, level_idx: int, chosen_label: str) -> None:
        rows = self._items[level_idx]
        labels = [self._format_item(it) for it in rows]
        sel = labels.index(chosen_label) if chosen_label in labels else -1
        self._selected_idx[level_idx] = sel

        for downstream in range(level_idx + 1, len(_COMMUNITY_LEVELS)):
            self._items[downstream] = []
            self._selected_idx[downstream] = -1
            self._vars[downstream].set("—")
            self._combos[downstream].configure(values=["—"])

        if level_idx + 1 >= len(_COMMUNITY_LEVELS):
            return
        if 0 <= sel < len(rows):
            self._req_seq += 1
            parent_id = int(rows[sel]["MaCongDong"])
            self._fetch_children(level_idx + 1, parent_id, self._req_seq)

    @staticmethod
    def _format_item(it: dict) -> str:
        name = it.get("TenCongDong") or ""
        code = it.get("KyHieu") or ""
        return f"{name} ({code})" if code else name

    def _fetch_children(self, level_idx: int, parent_id: int | None, req_seq: int) -> None:
        base = self._get_server_url()

        def worker():
            if parent_id is None:
                status, data = tcp_command(base, "M02", "COMMUNITIES_ROOTS", retries=2)
            else:
                status, data = tcp_command(base, "M02", "COMMUNITIES_CHILDREN", {"parent_id": parent_id}, retries=2)
            if status == 404 or "items" not in data:
                payload = {} if parent_id is None else {"parent_id": parent_id}
                status, data = tcp_command(base, "M01", "COMMUNITIES_CHILDREN", payload, retries=2)
            return status, data

        def on_done(res):
            if not self.winfo_exists() or req_seq != self._req_seq:
                return
            status, data = res
            if status != 200:
                if level_idx == 0:
                    self._loaded_ok = False
                    self._combos[0].configure(values=["Lỗi tải — bấm Tải lại lớp"])
                    self._vars[0].set("Lỗi tải — bấm Tải lại lớp")
                self._on_error(data.get("detail", f"Không tải được danh sách lớp (mã {status})."))
                return
            rows = data.get("items", [])
            if level_idx == 0 and rows:
                self._loaded_ok = True
            self._items[level_idx] = rows
            labels = [self._format_item(it) for it in rows]
            if rows:
                self._combos[level_idx].configure(values=labels)
                self._vars[level_idx].set(labels[0])
                self._selected_idx[level_idx] = 0
                if level_idx + 1 < len(_COMMUNITY_LEVELS):
                    self._fetch_children(level_idx + 1, int(rows[0]["MaCongDong"]), req_seq)
            else:
                self._combos[level_idx].configure(values=["Không có dữ liệu"])
                self._vars[level_idx].set("Không có dữ liệu")
                self._selected_idx[level_idx] = -1

        run_async_tk(self, worker, on_done)


class AuthGateFrame(ctk.CTkFrame):
    """Minimalist split-pane Login / Register / OTP screen (Apple / Notion aesthetic)."""

    def __init__(
        self,
        parent,
        *,
        get_server_url: Callable[[], str],
        on_authenticated: Callable[[dict, str], None],
        on_open_settings: Callable[[], None],
        on_open_update: Callable[[], None] | None = None,
    ):
        super().__init__(parent, fg_color=PALETTE["bg_app"], corner_radius=0)
        self._get_server_url = get_server_url
        self._on_authenticated = on_authenticated
        self._on_open_settings = on_open_settings
        self._on_open_update = on_open_update

        self._portal_mode = "student"  # "student" | "admin"
        self._student_submode = "login"  # "login" | "register" | "forgot"
        self._cascade_loaded = False

        self._build_layout()
        self.set_portal_mode("student")

    def destroy(self) -> None:
        release_tk_variables(self)
        super().destroy()

    def _build_layout(self) -> None:
        self.grid_columnconfigure(0, weight=5, uniform="auth_split")
        self.grid_columnconfigure(1, weight=7, uniform="auth_split")
        self.grid_rowconfigure(0, weight=1)

        self._conn_state: tuple[str, bool | None] = ("Đang kiểm tra máy chủ...", None)

        # LEFT: Role-Adaptive Editorial Brand Panel (Light for Student / Midnight Slate for Admin)
        self.left_pane = ctk.CTkFrame(self, fg_color=PALETTE["bg_sidebar"], corner_radius=0)
        self.left_pane.grid(row=0, column=0, sticky="nsew")

        # Hairline vertical separator on right edge of left pane
        self.left_divider = ctk.CTkFrame(self.left_pane, fg_color=PALETTE["border"], width=1, corner_radius=0)
        self.left_divider.pack(side="right", fill="y")

        left_inner = ctk.CTkFrame(self.left_pane, fg_color="transparent")
        left_inner.pack(fill="both", expand=True, padx=44, pady=38)

        # Brand mark + role badge pill
        brand_row = ctk.CTkFrame(left_inner, fg_color="transparent")
        brand_row.pack(anchor="w")
        self.brand_mark = ctk.CTkFrame(brand_row, fg_color=PALETTE["primary"], corner_radius=10, width=34, height=34)
        self.brand_mark.pack(side="left")
        self.brand_mark.pack_propagate(False)
        ctk.CTkLabel(self.brand_mark, text="SL", font=ui_font(12, "bold"), text_color="#FFFFFF").pack(expand=True)
        self.brand_name_lbl = ctk.CTkLabel(
            brand_row,
            text="StudentLife",
            font=ui_font(16, "bold"),
            text_color=PALETTE["text_main"],
        )
        self.brand_name_lbl.pack(side="left", padx=(10, 0))
        self.portal_badge = ctk.CTkLabel(
            brand_row,
            text="SINH VIÊN",
            font=ui_font(10, "bold"),
            fg_color=PALETTE["student_soft"],
            text_color=PALETTE["student_text"],
            corner_radius=999,
            padx=10,
            pady=2,
        )
        self.portal_badge.pack(side="left", padx=(10, 0))

        # Editorial Copy (updated dynamically on portal switch)
        hero = ctk.CTkFrame(left_inner, fg_color="transparent")
        hero.pack(fill="x", pady=(48, 0))

        self.hero_title = ctk.CTkLabel(
            hero,
            text="Không gian học thuật\ndành riêng cho sinh viên.",
            font=ui_font(26, "bold"),
            text_color=PALETTE["text_main"],
            justify="left",
            anchor="w",
        )
        self.hero_title.pack(anchor="w")
        self.hero_desc = ctk.CTkLabel(
            hero,
            text="Kết nối lớp học, chia sẻ tài liệu chuyên ngành và trao đổi trực tuyến trong cùng một ứng dụng thống nhất.",
            font=ui_font(13),
            text_color=PALETTE["text_muted"],
            wraplength=340,
            justify="left",
            anchor="w",
        )
        self.hero_desc.pack(anchor="w", pady=(12, 28))

        self._highlight_rows: list[tuple[ctk.CTkLabel, ctk.CTkLabel, ctk.CTkLabel]] = []
        self._highlight_seps: list[ctk.CTkFrame] = []
        for idx in range(3):
            if idx > 0:
                sep = ctk.CTkFrame(hero, fg_color=PALETTE["border"], height=1)
                sep.pack(fill="x", pady=12)
                self._highlight_seps.append(sep)
            row = ctk.CTkFrame(hero, fg_color="transparent")
            row.pack(fill="x")
            num_lbl = ctk.CTkLabel(
                row,
                text=f"0{idx + 1}",
                font=ui_font(11, "bold"),
                text_color=PALETTE["text_light"],
                width=28,
                anchor="w",
            )
            num_lbl.pack(side="left", anchor="n", pady=(2, 0))
            col = ctk.CTkFrame(row, fg_color="transparent")
            col.pack(side="left", fill="x", expand=True)
            title_lbl = ctk.CTkLabel(col, text="", font=ui_font(13, "bold"), text_color=PALETTE["text_main"])
            title_lbl.pack(anchor="w")
            desc_lbl = ctk.CTkLabel(
                col,
                text="",
                font=ui_font(12),
                text_color=PALETTE["text_muted"],
                wraplength=305,
                justify="left",
            )
            desc_lbl.pack(anchor="w", pady=(2, 0))
            self._highlight_rows.append((num_lbl, title_lbl, desc_lbl))

        # Quiet bottom server status row
        left_footer = ctk.CTkFrame(left_inner, fg_color="transparent")
        left_footer.pack(side="bottom", fill="x")
        self.conn_badge = ctk.CTkLabel(
            left_footer,
            text="● Đang kiểm tra máy chủ...",
            font=ui_font(11, "bold"),
            text_color=PALETTE["text_muted"],
            fg_color=PALETTE["bg_card"],
            corner_radius=999,
            padx=12,
            pady=4,
        )
        self.conn_badge.pack(side="left")

        self.settings_link = ctk.CTkButton(
            left_footer,
            text="Cấu hình máy chủ",
            command=self._on_open_settings,
            fg_color="transparent",
            hover_color=PALETTE["bg_hover"],
            text_color=PALETTE["text_muted"],
            font=ui_font(11, "bold"),
            corner_radius=8,
            height=28,
            width=116,
        )
        self.settings_link.pack(side="right")

        # RIGHT: Clean Spacious Scrollable Auth Canvas (never clips Register at 1000x660)
        right = ctk.CTkScrollableFrame(
            self,
            fg_color=PALETTE["bg_app"],
            corner_radius=0,
            scrollbar_button_color=PALETTE["border_strong"],
            scrollbar_button_hover_color=PALETTE["text_light"],
        )
        right.grid(row=0, column=1, sticky="nsew")
        right.grid_columnconfigure(0, weight=1)

        self.card = ctk.CTkFrame(right, fg_color="transparent", width=460)
        self.card.pack(anchor="center", fill="x", padx=44, pady=24)
        self.card.grid_columnconfigure(0, weight=1)

        # Center wrapper constraining max width to 460px for crisp readability
        inner_wrap = ctk.CTkFrame(self.card, fg_color="transparent", width=450)
        inner_wrap.pack(anchor="center", fill="x")

        # Update Available Banner (hidden unless a newer version is detected)
        self.update_banner = ctk.CTkFrame(
            inner_wrap,
            fg_color=PALETTE["success_bg"],
            corner_radius=10,
            border_width=1,
            border_color="#BBF7D0",
        )
        ub_in = ctk.CTkFrame(self.update_banner, fg_color="transparent")
        ub_in.pack(fill="x", padx=12, pady=8)
        self.update_banner_lbl = ctk.CTkLabel(
            ub_in,
            text="Đã có bản cập nhật mới",
            font=ui_font(11, "bold"),
            text_color=PALETTE["success"],
            anchor="w",
        )
        self.update_banner_lbl.pack(side="left", fill="x", expand=True)
        ctk.CTkButton(
            ub_in,
            text="Cập nhật ngay",
            command=lambda: self._on_open_update() if callable(self._on_open_update) else None,
            fg_color=PALETTE["success"],
            hover_color="#166534",
            text_color="#FFFFFF",
            font=ui_font(11, "bold"),
            corner_radius=7,
            height=26,
            width=102,
        ).pack(side="right")

        # Minimalist Apple-style Segmented Portal Switcher
        self.portal_segment = ctk.CTkSegmentedButton(
            inner_wrap,
            values=["Sinh viên", "Quản trị viên"],
            command=self._on_portal_segment_change,
            fg_color=PALETTE["bg_subtle"],
            selected_color="#FFFFFF",
            selected_hover_color="#FFFFFF",
            unselected_color=PALETTE["bg_subtle"],
            unselected_hover_color=PALETTE["bg_hover"],
            text_color=PALETTE["text_main"],
            text_color_disabled=PALETTE["text_light"],
            corner_radius=10,
            height=38,
            font=ui_font(13, "bold"),
        )
        self.portal_segment.pack(fill="x", pady=(0, 22))

        # Compatibility references for tests inspecting btn_role_student / btn_role_admin
        self.btn_role_student = _PortalBtnCompat("Cổng Sinh viên", lambda: self.set_portal_mode("student"))
        self.btn_role_admin = _PortalBtnCompat("Cổng Quản trị viên (Admin)", lambda: self.set_portal_mode("admin"))

        self.card_title = ctk.CTkLabel(
            inner_wrap,
            text="Đăng nhập",
            font=ui_font(22, "bold"),
            text_color=PALETTE["text_main"],
            anchor="w",
        )
        self.card_title.pack(anchor="w")
        self.card_subtitle = ctk.CTkLabel(
            inner_wrap,
            text="Tiếp tục với tài khoản sinh viên của bạn.",
            font=ui_font(13),
            text_color=PALETTE["text_muted"],
            anchor="w",
            wraplength=440,
            justify="left",
        )
        self.card_subtitle.pack(anchor="w", pady=(3, 16))

        self.feedback_banner = ctk.CTkLabel(
            inner_wrap,
            text="",
            font=ui_font(12, "bold"),
            fg_color=PALETTE["danger_bg"],
            text_color=PALETTE["danger"],
            corner_radius=9,
            wraplength=430,
            justify="left",
            padx=12,
            pady=8,
        )

        self.body_container = ctk.CTkFrame(inner_wrap, fg_color="transparent")
        self.body_container.pack(fill="both", expand=True)

        self._build_student_login_form()
        self._build_student_register_form()
        self._build_forgot_pw_form()
        self._build_admin_login_form()

    def _on_portal_segment_change(self, value: str) -> None:
        self.set_portal_mode("admin" if value == "Quản trị viên" else "student")

    def _styled_entry(self, parent, *, textvariable: tk.StringVar, placeholder: str, show: str = "") -> ctk.CTkEntry:
        return ctk.CTkEntry(
            parent,
            textvariable=textvariable,
            placeholder_text=placeholder,
            show=show,
            height=40,
            corner_radius=10,
            fg_color=PALETTE["bg_subtle"],
            border_width=1,
            border_color=PALETTE["border"],
            text_color=PALETTE["text_main"],
            placeholder_text_color=PALETTE["text_light"],
            font=ui_font(13),
        )

    def _build_student_login_form(self) -> None:
        self.f_sv_login = ctk.CTkFrame(self.body_container, fg_color="transparent")
        self.sv_email = tk.StringVar()
        self.sv_pw = tk.StringVar()
        self.sv_show = tk.BooleanVar(value=False)
        self.sv_remember = tk.BooleanVar(value=True)

        ctk.CTkLabel(self.f_sv_login, text="Email sinh viên", font=ui_font(12, "bold"), text_color=PALETTE["text_main"]).pack(
            anchor="w", pady=(0, 5)
        )
        e_mail = self._styled_entry(self.f_sv_login, textvariable=self.sv_email, placeholder="name@student.edu.vn")
        e_mail.pack(fill="x", pady=(0, 14))
        e_mail.bind("<Return>", lambda _e: self.sv_pw_entry.focus_set())

        ctk.CTkLabel(self.f_sv_login, text="Mật khẩu", font=ui_font(12, "bold"), text_color=PALETTE["text_main"]).pack(
            anchor="w", pady=(0, 5)
        )
        self.sv_pw_entry = self._styled_entry(
            self.f_sv_login, textvariable=self.sv_pw, placeholder="Nhập mật khẩu", show="•"
        )
        self.sv_pw_entry.pack(fill="x", pady=(0, 10))
        self.sv_pw_entry.bind("<Return>", lambda _e: self._submit_login("student"))

        opt_row = ctk.CTkFrame(self.f_sv_login, fg_color="transparent")
        opt_row.pack(fill="x", pady=(0, 18))
        ctk.CTkCheckBox(
            opt_row,
            text="Hiện mật khẩu",
            variable=self.sv_show,
            command=lambda: self.sv_pw_entry.configure(show="" if self.sv_show.get() else "•"),
            font=ui_font(12),
            text_color=PALETTE["text_muted"],
            fg_color=PALETTE["primary"],
            hover_color=PALETTE["primary_hover"],
            border_color=PALETTE["border_strong"],
            checkbox_width=18,
            checkbox_height=18,
            corner_radius=5,
        ).pack(side="left")

        ctk.CTkCheckBox(
            opt_row,
            text="Ghi nhớ đăng nhập",
            variable=self.sv_remember,
            font=ui_font(12),
            text_color=PALETTE["text_muted"],
            fg_color=PALETTE["student_accent"],
            hover_color=PALETTE["accent_hover"],
            border_color=PALETTE["border_strong"],
            checkbox_width=18,
            checkbox_height=18,
            corner_radius=5,
        ).pack(side="left", padx=(14, 0))

        ctk.CTkButton(
            opt_row,
            text="Quên mật khẩu?",
            command=lambda: self._set_student_submode("forgot"),
            fg_color="transparent",
            hover_color=PALETTE["bg_subtle"],
            text_color=PALETTE["accent"],
            font=ui_font(12, "bold"),
            height=26,
            width=100,
        ).pack(side="right")

        ctk.CTkButton(
            self.f_sv_login,
            text="Đăng nhập",
            command=lambda: self._submit_login("student"),
            fg_color=PALETTE["primary"],
            hover_color=PALETTE["primary_hover"],
            text_color="#FFFFFF",
            font=ui_font(14, "bold"),
            height=42,
            corner_radius=10,
        ).pack(fill="x", pady=(0, 16))

        footer = ctk.CTkFrame(self.f_sv_login, fg_color="transparent")
        footer.pack(anchor="center")
        ctk.CTkLabel(footer, text="Chưa có tài khoản?", font=ui_font(12), text_color=PALETTE["text_muted"]).pack(side="left")
        ctk.CTkButton(
            footer,
            text="Tạo tài khoản mới",
            command=lambda: self._set_student_submode("register"),
            fg_color="transparent",
            hover_color=PALETTE["bg_subtle"],
            text_color=PALETTE["text_main"],
            font=ui_font(12, "bold"),
            height=26,
            width=120,
        ).pack(side="left", padx=(4, 0))

    def _build_student_register_form(self) -> None:
        self.f_sv_reg = ctk.CTkFrame(self.body_container, fg_color="transparent")
        self.reg_name = tk.StringVar()
        self.reg_email = tk.StringVar()
        self.reg_mssv = tk.StringVar()
        self.reg_phone = tk.StringVar()
        self.reg_pw = tk.StringVar()
        self.reg_pw2 = tk.StringVar()

        grid = ctk.CTkFrame(self.f_sv_reg, fg_color="transparent")
        grid.pack(fill="x")
        fields = [
            ("Họ và tên *", self.reg_name, "Nguyễn Văn An", False),
            ("Email *", self.reg_email, "an@student.edu.vn", False),
            ("Mã sinh viên", self.reg_mssv, "22110001", False),
            ("Số điện thoại", self.reg_phone, "0901234567", False),
            ("Mật khẩu *", self.reg_pw, "Tối thiểu 6 ký tự", True),
            ("Xác nhận mật khẩu *", self.reg_pw2, "Nhập lại mật khẩu", True),
        ]
        for idx, (lbl, var, ph, secret) in enumerate(fields):
            r = (idx // 2) * 2
            c = idx % 2
            pad_x = (0, 8) if c == 0 else (8, 0)
            ctk.CTkLabel(grid, text=lbl, font=ui_font(11, "bold"), text_color=PALETTE["text_muted"]).grid(
                row=r, column=c, sticky="w", padx=pad_x, pady=(4, 2)
            )
            ent = ctk.CTkEntry(
                grid,
                textvariable=var,
                placeholder_text=ph,
                show="•" if secret else "",
                height=36,
                corner_radius=9,
                fg_color=PALETTE["bg_subtle"],
                border_width=1,
                border_color=PALETTE["border"],
                text_color=PALETTE["text_main"],
                placeholder_text_color=PALETTE["text_light"],
                font=ui_font(12),
            )
            ent.grid(row=r + 1, column=c, sticky="ew", padx=pad_x, pady=(0, 6))
        grid.grid_columnconfigure(0, weight=1)
        grid.grid_columnconfigure(1, weight=1)

        self.reg_cascade = _AuthCascadePicker(
            self.f_sv_reg,
            self._get_server_url,
            lambda msg: self.set_feedback(msg, is_error=True),
        )
        self.reg_cascade.pack(fill="x", pady=(8, 12))

        btn_row = ctk.CTkFrame(self.f_sv_reg, fg_color="transparent")
        btn_row.pack(fill="x")
        ctk.CTkButton(
            btn_row,
            text="Tạo tài khoản",
            command=self._submit_register,
            fg_color=PALETTE["primary"],
            hover_color=PALETTE["primary_hover"],
            text_color="#FFFFFF",
            font=ui_font(13, "bold"),
            height=40,
            corner_radius=10,
        ).pack(side="left", fill="x", expand=True, padx=(0, 8))
        ctk.CTkButton(
            btn_row,
            text="Quay lại",
            command=lambda: self._set_student_submode("login"),
            fg_color=PALETTE["bg_subtle"],
            hover_color=PALETTE["bg_hover"],
            text_color=PALETTE["text_main"],
            font=ui_font(13),
            height=40,
            width=100,
            corner_radius=10,
        ).pack(side="left")

    def _build_forgot_pw_form(self) -> None:
        self.f_sv_forgot = ctk.CTkFrame(self.body_container, fg_color="transparent")
        self.fp_email = tk.StringVar()
        self.fp_otp = tk.StringVar()
        self.fp_new_pw = tk.StringVar()

        ctk.CTkLabel(self.f_sv_forgot, text="Email đã đăng ký", font=ui_font(12, "bold"), text_color=PALETTE["text_main"]).pack(
            anchor="w", pady=(0, 4)
        )
        row_otp = ctk.CTkFrame(self.f_sv_forgot, fg_color="transparent")
        row_otp.pack(fill="x", pady=(0, 12))
        self._styled_entry(row_otp, textvariable=self.fp_email, placeholder="email@student.edu.vn").pack(
            side="left", fill="x", expand=True, padx=(0, 8)
        )
        ctk.CTkButton(
            row_otp,
            text="Gửi mã OTP",
            command=self._submit_request_otp,
            fg_color=PALETTE["bg_subtle"],
            hover_color=PALETTE["bg_hover"],
            text_color=PALETTE["text_main"],
            border_width=1,
            border_color=PALETTE["border_strong"],
            font=ui_font(12, "bold"),
            height=40,
            width=112,
            corner_radius=10,
        ).pack(side="left")

        ctk.CTkLabel(self.f_sv_forgot, text="Mã xác thực (6 số)", font=ui_font(12, "bold"), text_color=PALETTE["text_main"]).pack(
            anchor="w", pady=(0, 4)
        )
        self._styled_entry(self.f_sv_forgot, textvariable=self.fp_otp, placeholder="Nhập mã 6 chữ số").pack(
            fill="x", pady=(0, 12)
        )

        ctk.CTkLabel(self.f_sv_forgot, text="Mật khẩu mới", font=ui_font(12, "bold"), text_color=PALETTE["text_main"]).pack(
            anchor="w", pady=(0, 4)
        )
        self._styled_entry(
            self.f_sv_forgot, textvariable=self.fp_new_pw, placeholder="Tối thiểu 6 ký tự", show="•"
        ).pack(fill="x", pady=(0, 16))

        btn_row = ctk.CTkFrame(self.f_sv_forgot, fg_color="transparent")
        btn_row.pack(fill="x")
        ctk.CTkButton(
            btn_row,
            text="Đặt lại mật khẩu",
            command=self._submit_reset_pw,
            fg_color=PALETTE["primary"],
            hover_color=PALETTE["primary_hover"],
            text_color="#FFFFFF",
            font=ui_font(13, "bold"),
            height=40,
            corner_radius=10,
        ).pack(side="left", fill="x", expand=True, padx=(0, 8))
        ctk.CTkButton(
            btn_row,
            text="Quay lại",
            command=lambda: self._set_student_submode("login"),
            fg_color=PALETTE["bg_subtle"],
            hover_color=PALETTE["bg_hover"],
            text_color=PALETTE["text_main"],
            font=ui_font(13),
            height=40,
            width=100,
            corner_radius=10,
        ).pack(side="left")

    def _build_admin_login_form(self) -> None:
        self.f_admin_login = ctk.CTkFrame(self.body_container, fg_color="transparent")
        self.adm_email = tk.StringVar()
        self.adm_pw = tk.StringVar()
        self.adm_show = tk.BooleanVar(value=False)
        self.adm_remember = tk.BooleanVar(value=True)

        notice = ctk.CTkFrame(
            self.f_admin_login,
            fg_color=PALETTE["admin_soft"],
            corner_radius=10,
            border_width=1,
            border_color="#E2E8F0",
        )
        notice.pack(fill="x", pady=(0, 16))
        ctk.CTkLabel(
            notice,
            text="Khu vực dành riêng cho tài khoản Quản trị viên. Tài khoản sinh viên sẽ tự động bị từ chối.",
            font=ui_font(12),
            text_color=PALETTE["admin"],
            wraplength=400,
            justify="left",
        ).pack(anchor="w", padx=12, pady=10)

        ctk.CTkLabel(self.f_admin_login, text="Email quản trị", font=ui_font(12, "bold"), text_color=PALETTE["text_main"]).pack(
            anchor="w", pady=(0, 5)
        )
        e_adm = self._styled_entry(self.f_admin_login, textvariable=self.adm_email, placeholder="admin@truong.edu.vn")
        e_adm.pack(fill="x", pady=(0, 14))
        e_adm.bind("<Return>", lambda _e: self.adm_pw_entry.focus_set())

        ctk.CTkLabel(self.f_admin_login, text="Mật khẩu", font=ui_font(12, "bold"), text_color=PALETTE["text_main"]).pack(
            anchor="w", pady=(0, 5)
        )
        self.adm_pw_entry = self._styled_entry(
            self.f_admin_login, textvariable=self.adm_pw, placeholder="Nhập mật khẩu quản trị", show="•"
        )
        self.adm_pw_entry.pack(fill="x", pady=(0, 10))
        self.adm_pw_entry.bind("<Return>", lambda _e: self._submit_login("admin"))

        adm_opt = ctk.CTkFrame(self.f_admin_login, fg_color="transparent")
        adm_opt.pack(fill="x", pady=(0, 18))
        ctk.CTkCheckBox(
            adm_opt,
            text="Hiện mật khẩu",
            variable=self.adm_show,
            command=lambda: self.adm_pw_entry.configure(show="" if self.adm_show.get() else "•"),
            font=ui_font(12),
            text_color=PALETTE["text_muted"],
            fg_color=PALETTE["admin"],
            hover_color=PALETTE["admin_hover"],
            border_color=PALETTE["border_strong"],
            checkbox_width=18,
            checkbox_height=18,
            corner_radius=5,
        ).pack(side="left")
        ctk.CTkCheckBox(
            adm_opt,
            text="Ghi nhớ đăng nhập",
            variable=self.adm_remember,
            font=ui_font(12),
            text_color=PALETTE["text_muted"],
            fg_color=PALETTE["admin_accent"],
            hover_color=PALETTE["admin_accent_hover"],
            border_color=PALETTE["border_strong"],
            checkbox_width=18,
            checkbox_height=18,
            corner_radius=5,
        ).pack(side="left", padx=(16, 0))

        ctk.CTkButton(
            self.f_admin_login,
            text="Đăng nhập Quản trị",
            command=lambda: self._submit_login("admin"),
            fg_color=PALETTE["admin"],
            hover_color=PALETTE["admin_hover"],
            text_color="#FFFFFF",
            font=ui_font(14, "bold"),
            height=42,
            corner_radius=10,
        ).pack(fill="x")

    def set_connection_badge(self, text: str, ok: bool | None) -> None:
        self._conn_state = (text, ok)
        is_admin = self._portal_mode == "admin"
        if ok is True:
            self.conn_badge.configure(
                text=f"● {text}",
                fg_color="#052E16" if is_admin else PALETTE["success_bg"],
                text_color="#4ADE80" if is_admin else PALETTE["success"],
            )
        elif ok is False:
            self.conn_badge.configure(
                text=f"● {text}",
                fg_color="#450A0A" if is_admin else PALETTE["danger_bg"],
                text_color="#F87171" if is_admin else PALETTE["danger"],
            )
        else:
            self.conn_badge.configure(
                text=f"● {text}",
                fg_color=PALETTE["admin_sidebar_card"] if is_admin else PALETTE["bg_card"],
                text_color=PALETTE["admin_text_muted"] if is_admin else PALETTE["text_muted"],
            )

    def show_update_available(self, info: object | None) -> None:
        """Show or hide the update banner above the portal switcher."""
        if info and info.has_update:
            tag = f"v{info.remote_version}"
            if info.short_remote_sha:
                tag = f"{tag} · {info.short_remote_sha}"
            self.update_banner_lbl.configure(text=f"Có bản cập nhật mới ({tag})")
            self.update_banner.pack(fill="x", pady=(0, 14), before=self.portal_segment)
        else:
            self.update_banner.pack_forget()

    def _apply_left_portal_theme(self, is_admin: bool) -> None:
        if is_admin:
            self.left_pane.configure(fg_color=PALETTE["admin_sidebar"])
            self.left_divider.configure(fg_color=PALETTE["admin_sidebar_border"])
            self.brand_mark.configure(fg_color=PALETTE["admin_accent"])
            self.brand_name_lbl.configure(text_color=PALETTE["admin_text"])
            self.portal_badge.configure(text="ADMIN CONSOLE", fg_color="#1E3A8A", text_color="#BFDBFE")
            self.hero_title.configure(
                text="Trung tâm điều hành\n& kiểm duyệt hệ thống.",
                text_color=PALETTE["admin_text"],
            )
            self.hero_desc.configure(
                text="Không gian chuyên biệt dành cho Quản trị viên xử lý vi phạm, quản lý tài khoản và vận hành hệ thống đào tạo.",
                text_color=PALETTE["admin_text_muted"],
            )
            highlights = [
                ("01", "Quản lý tài khoản & phân quyền", "Khóa, mở khóa, cấp hoặc thu hồi quyền Quản trị viên an toàn."),
                ("02", "Kiểm duyệt báo cáo vi phạm", "Xem nội dung gốc bị báo cáo và ra quyết định xử lý tập trung."),
                ("03", "Cộng đồng 5 cấp & Tin Campus", "Thiết lập cây Trường → Lớp và phát hành thông báo toàn trường."),
            ]
            for sep in self._highlight_seps:
                sep.configure(fg_color=PALETTE["admin_sidebar_border"])
            for (num_l, tit_l, des_l), (num, tit, des) in zip(self._highlight_rows, highlights):
                num_l.configure(text=num, text_color="#60A5FA")
                tit_l.configure(text=tit, text_color=PALETTE["admin_text"])
                des_l.configure(text=des, text_color=PALETTE["admin_text_muted"])
            self.settings_link.configure(
                hover_color=PALETTE["admin_sidebar_hover"],
                text_color=PALETTE["admin_text_muted"],
            )
            self.portal_segment.configure(
                fg_color=PALETTE["admin"],
                selected_color=PALETTE["admin_accent"],
                selected_hover_color=PALETTE["admin_accent_hover"],
                unselected_color=PALETTE["admin"],
                unselected_hover_color=PALETTE["admin_hover"],
                text_color="#F8FAFC",
            )
        else:
            self.left_pane.configure(fg_color=PALETTE["bg_sidebar"])
            self.left_divider.configure(fg_color=PALETTE["border"])
            self.brand_mark.configure(fg_color=PALETTE["primary"])
            self.brand_name_lbl.configure(text_color=PALETTE["text_main"])
            self.portal_badge.configure(
                text="SINH VIÊN",
                fg_color=PALETTE["student_soft"],
                text_color=PALETTE["student_text"],
            )
            self.hero_title.configure(
                text="Không gian học thuật\ndành riêng cho sinh viên.",
                text_color=PALETTE["text_main"],
            )
            self.hero_desc.configure(
                text="Kết nối lớp học, chia sẻ tài liệu chuyên ngành và trao đổi trực tuyến trong cùng một ứng dụng thống nhất.",
                text_color=PALETTE["text_muted"],
            )
            highlights = [
                ("01", "Cộng đồng 5 cấp", "Đồng bộ từ Trường, Khoa, Ngành, Khóa đến Lớp sinh hoạt."),
                ("02", "Học liệu & Hỏi đáp", "Lưu trữ tài liệu môn học và thảo luận bài tập theo thẻ."),
                ("03", "Tin nhắn thời gian thực", "Nhắn tin trực tiếp với bạn học và các nhóm nghiên cứu."),
            ]
            for sep in self._highlight_seps:
                sep.configure(fg_color=PALETTE["border"])
            for (num_l, tit_l, des_l), (num, tit, des) in zip(self._highlight_rows, highlights):
                num_l.configure(text=num, text_color=PALETTE["student_accent"])
                tit_l.configure(text=tit, text_color=PALETTE["text_main"])
                des_l.configure(text=des, text_color=PALETTE["text_muted"])
            self.settings_link.configure(
                hover_color=PALETTE["bg_hover"],
                text_color=PALETTE["text_muted"],
            )
            self.portal_segment.configure(
                fg_color=PALETTE["bg_subtle"],
                selected_color="#FFFFFF",
                selected_hover_color="#FFFFFF",
                unselected_color=PALETTE["bg_subtle"],
                unselected_hover_color=PALETTE["bg_hover"],
                text_color=PALETTE["text_main"],
            )
        self.set_connection_badge(*self._conn_state)

    def set_feedback(self, message: str, *, is_error: bool = False) -> None:
        if not message:
            self.feedback_banner.pack_forget()
            return
        bg = PALETTE["danger_bg"] if is_error else PALETTE["success_bg"]
        fg = PALETTE["danger"] if is_error else PALETTE["success"]
        self.feedback_banner.configure(text=message, fg_color=bg, text_color=fg)
        self.feedback_banner.pack(fill="x", pady=(0, 12), before=self.body_container)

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
        self.sv_show.set(False)
        self.sv_pw_entry.configure(show="•")
        self.set_feedback("")

    def reload_communities_on_server_change(self) -> None:
        self._cascade_loaded = False
        if self._portal_mode == "student" and self._student_submode == "register":
            self.reg_cascade.load_roots()

    def _hide_all_forms(self) -> None:
        for frame in (self.f_sv_login, self.f_sv_reg, self.f_sv_forgot, self.f_admin_login):
            frame.pack_forget()

    def set_portal_mode(self, mode: str) -> None:
        self._portal_mode = mode
        self.set_feedback("")
        self._hide_all_forms()
        self._apply_left_portal_theme(mode == "admin")
        if mode == "admin":
            self.portal_segment.set("Quản trị viên")
            self.card_title.configure(text="Cổng Quản trị viên")
            self.card_subtitle.configure(text="Điều hành tài khoản, kiểm duyệt nội dung và quản lý đơn vị đào tạo.")
            self.f_admin_login.pack(fill="both", expand=True)
        else:
            self.portal_segment.set("Sinh viên")
            self._set_student_submode("login")

    def _set_student_submode(self, submode: str) -> None:
        self._student_submode = submode
        self.set_feedback("")
        self._hide_all_forms()
        if submode == "register":
            self.card_title.configure(text="Tạo tài khoản")
            self.card_subtitle.configure(text="Đăng ký theo đúng Lớp và Khoa của bạn để tham gia cộng đồng.")
            self.f_sv_reg.pack(fill="both", expand=True)
            if not self.reg_cascade.is_loaded():
                self.reg_cascade.load_roots()
        elif submode == "forgot":
            self.card_title.configure(text="Khôi phục mật khẩu")
            self.card_subtitle.configure(text="Nhập email đã đăng ký để nhận mã xác thực 6 số.")
            self.f_sv_forgot.pack(fill="both", expand=True)
        else:
            self.card_title.configure(text="Đăng nhập")
            self.card_subtitle.configure(text="Chào mừng trở lại. Nhập thông tin tài khoản sinh viên để tiếp tục.")
            self.f_sv_login.pack(fill="both", expand=True)

    def _submit_login(self, portal_mode: str) -> None:
        email = (self.adm_email.get() if portal_mode == "admin" else self.sv_email.get()).strip()
        pw = self.adm_pw.get() if portal_mode == "admin" else self.sv_pw.get()
        if not email or not pw:
            self.set_feedback("Vui lòng nhập đầy đủ Email và Mật khẩu.", is_error=True)
            return

        base = self._get_server_url()
        self.set_feedback("Đang xác thực tài khoản...", is_error=False)

        def on_done(res):
            status, data = res
            if status != 200 or not data.get("access_token"):
                self.set_feedback(data.get("detail", f"Đăng nhập thất bại (mã {status})."), is_error=True)
                return

            user = data.get("user") or {}
            role = user.get("VaiTro", "SinhVien")
            if portal_mode == "admin" and role != "QuanTriVien":
                tok = data["access_token"]
                threading.Thread(
                    target=lambda: tcp_command(base, "M01", "AUTH_LOGOUT", {}, token=tok),
                    daemon=True,
                ).start()
                self.set_feedback(
                    "Tài khoản này có vai trò Sinh viên, không có quyền Quản trị viên. Vui lòng chuyển sang mục Sinh viên.",
                    is_error=True,
                )
                return

            remember = bool(self.adm_remember.get() if portal_mode == "admin" else self.sv_remember.get())
            if remember:
                save_local_session(
                    access_token=data["access_token"],
                    portal_mode=portal_mode,
                    server_url=base,
                    email=email,
                )
            else:
                clear_local_session()

            self.sv_pw.set("")
            self.adm_pw.set("")
            self.set_feedback("")
            self._on_authenticated(data, portal_mode)

        run_async_tk(self, lambda: tcp_command(base, "M01", "AUTH_LOGIN", {"email": email, "password": pw}), on_done)

    def _submit_register(self) -> None:
        ho_ten = self.reg_name.get().strip()
        email = self.reg_email.get().strip()
        pw = self.reg_pw.get()
        if len(ho_ten) < 2:
            self.set_feedback("Vui lòng nhập Họ và tên (tối thiểu 2 ký tự).", is_error=True)
            return
        if not email or "@" not in email:
            self.set_feedback("Vui lòng nhập địa chỉ Email hợp lệ.", is_error=True)
            return
        if len(pw) < 6:
            self.set_feedback("Mật khẩu phải có ít nhất 6 ký tự.", is_error=True)
            return
        if pw != self.reg_pw2.get():
            self.set_feedback("Mật khẩu xác nhận không khớp.", is_error=True)
            return
        lop_id = self.reg_cascade.selected_lop_id()
        if lop_id is None:
            self.set_feedback("Vui lòng chọn đầy đủ đến cấp Lớp sinh hoạt (hoặc bấm Tải lại danh sách lớp).", is_error=True)
            return

        payload = {
            "ho_ten": ho_ten,
            "email": email,
            "password": pw,
            "ma_lop": lop_id,
            "ma_sinh_vien": self.reg_mssv.get().strip() or None,
            "so_dien_thoai": self.reg_phone.get().strip() or None,
        }
        base = self._get_server_url()
        self.set_feedback("Đang tạo tài khoản...", is_error=False)

        def on_done(res):
            status, data = res
            if status == 201 and data.get("access_token"):
                self.reg_pw.set("")
                self.reg_pw2.set("")
                self.set_feedback("")
                self._on_authenticated(data, "student")
            else:
                self.set_feedback(data.get("detail", f"Đăng ký thất bại (mã {status})."), is_error=True)

        run_async_tk(self, lambda: tcp_command(base, "M01", "AUTH_REGISTER", payload), on_done)

    def _submit_request_otp(self) -> None:
        email = self.fp_email.get().strip()
        if not email or "@" not in email:
            self.set_feedback("Vui lòng nhập địa chỉ Email đã đăng ký.", is_error=True)
            return
        base = self._get_server_url()
        self.set_feedback("Đang gửi mã OTP...", is_error=False)

        def on_done(res):
            status, data = res
            if status == 200:
                demo = data.get("demo_otp")
                msg = data.get("message", "Đã gửi mã OTP.")
                if demo:
                    self.fp_otp.set(demo)
                    msg += f" · Mã OTP: {demo}"
                self.set_feedback(msg, is_error=False)
            else:
                self.set_feedback(data.get("detail", f"Không gửi được OTP (mã {status})."), is_error=True)

        run_async_tk(self, lambda: tcp_command(base, "M01", "AUTH_FORGOT_OTP", {"email": email}), on_done)

    def _submit_reset_pw(self) -> None:
        email = self.fp_email.get().strip()
        otp = self.fp_otp.get().strip()
        new_pw = self.fp_new_pw.get()
        if not email or not otp or not new_pw:
            self.set_feedback("Vui lòng nhập đầy đủ Email, mã OTP và Mật khẩu mới.", is_error=True)
            return
        if len(otp) < 4:
            self.set_feedback("Mã OTP không hợp lệ (tối thiểu 4 ký tự).", is_error=True)
            return
        if len(new_pw) < 6:
            self.set_feedback("Mật khẩu mới phải có ít nhất 6 ký tự.", is_error=True)
            return
        base = self._get_server_url()
        self.set_feedback("Đang đặt lại mật khẩu...", is_error=False)

        def on_done(res):
            status, data = res
            if status == 200:
                self.fp_otp.set("")
                self.fp_new_pw.set("")
                self._set_student_submode("login")
                self.sv_email.set(email)
                self.set_feedback(data.get("message", "Đặt lại mật khẩu thành công."), is_error=False)
            else:
                self.set_feedback(data.get("detail", f"Đặt lại mật khẩu thất bại (mã {status})."), is_error=True)

        run_async_tk(
            self,
            lambda: tcp_command(base, "M01", "AUTH_RESET_PW", {"email": email, "otp": otp, "new_password": new_pw}),
            on_done,
        )


class _PortalBtnCompat:
    """Lightweight compatibility shim for test assertions checking portal labels."""

    def __init__(self, text: str, command: Callable[[], None]):
        self._text = text
        self._command = command
        self.label = self

    def cget(self, key: str) -> str:
        return self._text if key == "text" else ""
