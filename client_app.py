"""
App Desktop Client (Python Tkinter — KHÔNG phải trang Web)
Tích hợp đầy đủ 10 Module (M1–M10) kết nối tới Python Server (FastAPI + WebSocket).
"""
import inspect
import json
import os
import threading
import tkinter as tk
from tkinter import ttk
import urllib.request

from dotenv import load_dotenv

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


class MxhDesktopClient(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Mạng Xã Hội Sinh Viên — Python Desktop Client (MVC)")
        self.geometry("1120x740")
        self.minsize(920, 600)

        top = ttk.Frame(self, padding=10)
        top.pack(fill="x")
        ttk.Label(top, text="Server Cloud URL:").pack(side="left")
        self.url_var = tk.StringVar(value=DEFAULT_SERVER)
        ttk.Entry(top, textvariable=self.url_var, width=44).pack(side="left", padx=6)
        ttk.Button(top, text="Kiểm tra kết nối Server", command=self.check_server).pack(side="left")
        self.status_lbl = ttk.Label(top, text="Chưa kiểm tra", foreground="#64748b")
        self.status_lbl.pack(side="left", padx=10)

        self.user_lbl = ttk.Label(top, text="Chưa đăng nhập", foreground="#1d4ed8")
        self.user_lbl.pack(side="right", padx=6)

        ttk.Separator(self, orient="horizontal").pack(fill="x")

        self.content = ttk.Notebook(self)
        self.content.pack(fill="both", expand=True, padx=6, pady=6)

        m01_kwargs: dict[str, object] = {
            "server_url": DEFAULT_SERVER,
            "on_auth_success": self._on_auth_success,
        }
        m01_params = inspect.signature(Module01View.__init__).parameters
        accepts_var_kw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in m01_params.values())
        if accepts_var_kw or "get_server_url" in m01_params:
            m01_kwargs["get_server_url"] = self.get_server_url
        if accepts_var_kw or "on_logout" in m01_params:
            m01_kwargs["on_logout"] = self.on_auth_logout
        self.m01 = Module01View(self.content, **m01_kwargs)
        self.m02 = Module02View(
            self.content,
            server_url=DEFAULT_SERVER,
            get_token=self.get_token,
            get_server_url=self.get_server_url,
        )
        self.m03 = Module03View(
            self.content,
            server_url=DEFAULT_SERVER,
            get_token=self.get_token,
            get_server_url=self.get_server_url,
        )
        self.m04 = Module04View(
            self.content,
            server_url=DEFAULT_SERVER,
            token_provider=self.get_token,
            server_url_provider=self.get_server_url,
        )
        self.m05 = Module05View(
            self.content,
            server_url=DEFAULT_SERVER,
            token_provider=self.get_token,
            server_url_provider=self.get_server_url,
        )
        self.m06 = Module06View(
            self.content,
            server_url=DEFAULT_SERVER,
            get_token=self.get_token,
            get_server_url=self.get_server_url,
        )
        self.m07 = Module07View(
            self.content,
            server_url=DEFAULT_SERVER,
            get_token=self.get_token,
            get_server_url=self.get_server_url,
        )
        self.m08 = Module08View(
            self.content,
            server_url=DEFAULT_SERVER,
            token_provider=self.get_token,
            server_url_provider=self.get_server_url,
        )
        self.m09 = Module09View(
            self.content,
            server_url=DEFAULT_SERVER,
            token_provider=self.get_token,
            server_url_provider=self.get_server_url,
        )
        self.m10 = Module10View(
            self.content,
            server_url=DEFAULT_SERVER,
            get_token=self.get_token,
            get_server_url=self.get_server_url,
        )

        self.content.add(self.m01, text="M1 Tài khoản")
        self.content.add(self.m02, text="M2 Cộng đồng")
        self.content.add(self.m03, text="M3 Bài viết & Bạn bè")
        self.content.add(self.m04, text="M4 Tài liệu")
        self.content.add(self.m05, text="M5 Hỏi đáp")
        self.content.add(self.m06, text="M6 Nhóm học")
        self.content.add(self.m07, text="M7 Campus")
        self.content.add(self.m08, text="M8 Bảng tin")
        self.content.add(self.m09, text="M9 Chat & TB")
        self.content.add(self.m10, text="M10 Quản trị")

        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def get_server_url(self) -> str:
        val = self.url_var.get().strip().rstrip("/")
        return val or DEFAULT_SERVER

    def get_token(self) -> str:
        m01 = getattr(self, "m01", None)
        return m01.get_token() if m01 is not None else ""

    def _notify_session_changed(self) -> None:
        for tab in (
            self.m01,
            self.m02,
            self.m03,
            self.m04,
            self.m05,
            self.m06,
            self.m07,
            self.m08,
            self.m09,
            self.m10,
        ):
            hook = getattr(tab, "on_session_changed", None)
            if callable(hook):
                try:
                    hook()
                except Exception:
                    pass

    def _on_auth_success(self, data: dict) -> None:
        user = data.get("user") if isinstance(data, dict) else None
        if isinstance(user, dict):
            name = user.get("HoTen") or user.get("Email") or "Người dùng"
            role = user.get("VaiTro") or ""
            self.user_lbl.config(text=f"Đã đăng nhập: {name} ({role})", foreground="#15803d")
            self._notify_session_changed()
        else:
            self.on_auth_logout()

    def on_auth_logout(self) -> None:
        try:
            if self.winfo_exists():
                self.user_lbl.config(text="Chưa đăng nhập", foreground="#1d4ed8")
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

    def check_server(self):
        url = self.get_server_url() + "/health"
        self.status_lbl.config(text="Đang kiểm tra kết nối Server...", foreground="#64748b")

        def worker() -> None:
            try:
                with urllib.request.urlopen(url, timeout=15) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                text = f"Kết nối OK ({data.get('database')})"
                color = "#15803d"
            except Exception as exc:
                text = f"Lỗi: {exc}"
                color = "#dc2626"

            def apply() -> None:
                try:
                    if self.winfo_exists():
                        self.status_lbl.config(text=text, foreground=color)
                except tk.TclError:
                    pass

            try:
                self.after(0, apply)
            except tk.TclError:
                pass

        threading.Thread(target=worker, daemon=True).start()


if __name__ == "__main__":
    app = MxhDesktopClient()
    app.mainloop()
