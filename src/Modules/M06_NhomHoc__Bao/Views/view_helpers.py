"""Shared Tkinter UI helpers (session discovery, quick auth bar, TCP helper) for M06 & M07."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from src.Shared.tcp_protocol import DEFAULT_SERVER_ADDR
from src.Shared.tcp_view_client import run_async_tk, tcp_command


def resolve_server_url(widget: tk.Misc, fallback: str = DEFAULT_SERVER_ADDR) -> str:
    """Resolve active TCP Server IP:Port by walking up parent/master callbacks or url_var."""
    cur: tk.Misc | None = widget
    while cur is not None:
        for attr in ("_get_server_url_cb", "get_server_url", "_server_url"):
            fn = getattr(cur, attr, None)
            if callable(fn):
                val = str(fn() or "").strip().rstrip("/")
                if val:
                    return val
        url_var = getattr(cur, "url_var", None)
        if url_var is not None:
            val = str(url_var.get() or "").strip().rstrip("/")
            if val:
                return val
        cur = getattr(cur, "master", None)
    return (fallback or DEFAULT_SERVER_ADDR).strip().rstrip("/")


def resolve_auth_token(widget: tk.Misc, local_token: str = "") -> str:
    """Resolve JWT token from explicit local state or ancestor views (M01/M10/app shell)."""
    if local_token:
        return local_token
    cur: tk.Misc | None = widget.master if hasattr(widget, "master") else None
    while cur is not None:
        for attr in ("_get_token_cb", "get_token", "_token"):
            fn = getattr(cur, attr, None)
            if callable(fn):
                tok = str(fn() or "").strip()
                if tok:
                    return tok
        for prop in ("auth_token", "access_token"):
            tok = str(getattr(cur, prop, "") or "").strip()
            if tok:
                return tok
        cur = getattr(cur, "master", None)
    return ""


class QuickAuthBar(ttk.LabelFrame):
    """Compact login bar for standalone Tkinter mode."""

    def __init__(self, parent, get_server_url, on_login=None):
        super().__init__(parent, text="Tài khoản", padding=8)
        self._get_server_url = get_server_url
        self._on_login = on_login
        self.token: str = ""
        self.user: dict | None = None

        self.email_var = tk.StringVar()
        self.pw_var = tk.StringVar()
        self.info_lbl = ttk.Label(self, text="Chưa đăng nhập", foreground="#64748b")

        ttk.Label(self, text="Email:").pack(side="left")
        ttk.Entry(self, textvariable=self.email_var, width=26).pack(side="left", padx=(4, 10))
        ttk.Label(self, text="Mật khẩu:").pack(side="left")
        ttk.Entry(self, textvariable=self.pw_var, width=16, show="*").pack(side="left", padx=(4, 8))
        self.login_btn = ttk.Button(self, text="Đăng nhập", command=self._handle_login)
        self.login_btn.pack(side="left")
        self.info_lbl.pack(side="left", padx=12)

    def _handle_login(self) -> None:
        email = self.email_var.get().strip()
        pw = self.pw_var.get()
        if not email or not pw:
            self.info_lbl.config(text="Nhập Email và Mật khẩu để đăng nhập.", foreground="#dc2626")
            return
        base = self._get_server_url()
        self.login_btn.config(state="disabled")
        self.info_lbl.config(text="Đang đăng nhập...", foreground="#2563eb")

        def on_done(res):
            if not self.winfo_exists():
                return
            self.login_btn.config(state="normal")
            status, data = res
            if status == 200 and data.get("access_token"):
                self.token = data["access_token"]
                self.user = data.get("user") or {}
                name = self.user.get("HoTen", email)
                role = label_from_code(ROLE_LABELS, self.user.get("VaiTro"), "Sinh viên")
                self.info_lbl.config(text=f"Đã đăng nhập: {name} ({role})", foreground="#15803d")
                if callable(self._on_login):
                    self._on_login(self.token, self.user)
            else:
                self.info_lbl.config(
                    text=data.get("detail", f"Đăng nhập thất bại (mã {status})."),
                    foreground="#dc2626",
                )

        run_async_tk(
            self,
            lambda: tcp_command(base, "M01", "AUTH_LOGIN", {"email": email, "password": pw}),
            on_done,
        )


ROLE_LABELS = {
    "TruongNhom": "Trưởng nhóm",
    "ThanhVien": "Thành viên",
    "QuanTriVien": "Quản trị viên",
    "SinhVien": "Sinh viên",
}
MEMBERSHIP_LABELS = {
    "ChoDuyet": "Chờ duyệt",
    "DaThamGia": "Đã tham gia",
    "TuChoi": "Từ chối",
}
GROUP_STATUS_LABELS = {
    "DangTuyen": "Đang tuyển",
    "DaDay": "Đã đầy",
    "DaDong": "Đã đóng",
}
CAMPUS_CATEGORY_LABELS = {
    "SuKien": "Sự kiện",
    "HocBong": "Học bổng",
    "ThucTap": "Thực tập",
    "CLB": "Câu lạc bộ",
    "ThongBao": "Thông báo",
}
CAMPUS_STATUS_LABELS = {
    "CongBo": "Công bố",
    "BanNhap": "Bản nháp",
    "DaAn": "Đã ẩn",
}
COMMUNITY_LEVEL_LABELS = {
    "Truong": "Trường",
    "Khoa": "Khoa",
    "Nganh": "Ngành",
    "KhoaHoc": "Khóa",
    "Lop": "Lớp",
}


def label_from_code(mapping: dict[str, str], code: object, fallback: str = "") -> str:
    if code is None:
        return fallback
    key = str(code).strip()
    return mapping.get(key, key or fallback)


def code_from_label(mapping: dict[str, str], label: object) -> str | None:
    text = str(label or "").strip()
    if not text or text == "Tất cả":
        return None
    for code, vi in mapping.items():
        if text == vi or text == code:
            return code
    return text


def format_community_label(comm: dict) -> str:
    level = label_from_code(COMMUNITY_LEVEL_LABELS, comm.get("CapDo"), "")
    return f"[{level}] {comm.get('TenCongDong', '')}" if level else str(comm.get("TenCongDong", ""))


def format_short_dt(value: object) -> str:
    if not value:
        return ""
    text = str(value)
    return text[:16].replace("T", " ")


def format_tcp_error(status: int, data: dict, server_url: str, fallback: str) -> str:
    """Trả về thông báo lỗi tiếng Việt dễ hiểu khi gói lệnh TCP thất bại."""
    detail = str((data or {}).get("detail") or "").strip()
    if status == 404 and detail in ("Not Found", ""):
        return f"Không tìm thấy lệnh xử lý trên máy chủ TCP {server_url} (mã 404). Hãy kiểm tra máy chủ đang chạy."
    return detail or f"{fallback} (mã {status})."


def run_standalone_view(
    view_cls,
    title: str,
    geometry: str = "1120x690",
    server_url: str = "127.0.0.1:9000",
) -> None:
    """Launch a module Tkinter view standalone, connecting directly without extra server bars."""
    root = tk.Tk()
    root.title(title)
    root.geometry(geometry)

    view = view_cls(root, server_url=server_url)
    view.pack(fill="both", expand=True)
    root.mainloop()
