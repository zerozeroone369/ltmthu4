"""Tkinter Desktop View cho M4: Tài liệu Học tập & Truyền tệp (Huy).
Giao diện người dùng Desktop (Tkinter / ttk):
- Tìm kiếm & lọc tài liệu theo môn học, từ khóa.
- Bảng danh sách tài liệu trực quan (Treeview) hiển thị lượt tải, điểm sao TB.
- Tải tệp lên máy chủ với hộp thoại chọn file (hỗ trợ PDF/DOCX <= 20MB).
- Tải tệp về máy tính người dùng và cập nhật lượt tải theo thời gian thực.
- Đánh giá chất lượng tài liệu 1–5 sao và viết nhận xét.
"""
from __future__ import annotations

import json
import os
import queue
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import Callable
import urllib.error
import urllib.request
import uuid

from client_ui import ReportViolationDialog, release_tk_variables
from src.Shared.client_api import ApiError, query_path, request_json


class Module04View(ttk.Frame):
    """Màn hình Desktop Kho Tài Liệu Học Tập (Huy - M4)."""

    def __init__(
        self,
        parent,
        server_url: str = "",
        token_provider: Callable[[], str] | None = None,
        server_url_provider: Callable[[], str] | None = None,
        embedded_shell: bool = False,
    ):
        super().__init__(parent, padding=12)
        self.server_url = server_url or "http://127.0.0.1:8000"
        self.token_provider = token_provider or (lambda: "")
        self.server_url_provider = server_url_provider or (lambda: self.server_url)
        self._embedded_shell = embedded_shell

        self._events: queue.Queue = queue.Queue()
        self._subjects: list[dict] = []
        self._communities: list[dict] = []
        self._docs_data: list[dict] = []
        self._drain_after_id: str | None = None
        self._init_after_id: str | None = None

        self._build_ui()
        self.bind("<Destroy>", self._on_destroy_event)
        self._drain_after_id = self.after(100, self._drain_events)
        if not self._embedded_shell:
            self._init_after_id = self.after(150, self._load_initial)

    def _on_destroy_event(self, event) -> None:
        if event.widget is self:
            self._cleanup_resources()

    def _cleanup_resources(self) -> None:
        for aid in (self._drain_after_id, self._init_after_id):
            if aid:
                try:
                    self.after_cancel(aid)
                except tk.TclError:
                    pass
        self._drain_after_id = None
        self._init_after_id = None
        while not self._events.empty():
            try:
                self._events.get_nowait()
            except queue.Empty:
                break
        release_tk_variables(self)

    def _load_initial(self) -> None:
        self._init_after_id = None
        if not self.winfo_exists():
            return
        self.load_subjects()
        self.load_communities()
        self.refresh_documents()

    def destroy(self) -> None:
        self._cleanup_resources()
        super().destroy()

    def on_session_changed(self) -> None:
        if not self.token_provider().strip():
            self._docs_data = []
            for item in self.tree.get_children():
                self.tree.delete(item)
            self.status_var.set("Đã đăng xuất.")
            return
        self.load_subjects()
        self.load_communities()
        self.refresh_documents()

    def _drain_events(self) -> None:
        """Xử lý các sự kiện từ luồng nền trên luồng chính Tkinter."""
        while not self._events.empty():
            try:
                fn, args = self._events.get_nowait()
                fn(*args)
            except Exception:
                pass
        if self.winfo_exists():
            self._drain_after_id = self.after(100, self._drain_events)

    def _post_event(self, fn: Callable, *args) -> None:
        self._events.put((fn, args))

    def _get_server_url(self) -> str:
        return self.server_url_provider().rstrip("/")

    def _build_ui(self) -> None:
        # Tiêu đề Header
        header = ttk.Frame(self)
        header.pack(fill="x", pady=(0, 8))

        if not self._embedded_shell:
            ttk.Label(
                header,
                text="M4 · Kho Tài Liệu Học Tập & Truyền Tệp",
                font=("Segoe UI", 13, "bold"),
            ).pack(side="left")

            ttk.Label(
                header,
                text="Phụ trách: Huy (Full-stack)",
                foreground="#2563eb",
                font=("Segoe UI", 10, "italic"),
            ).pack(side="left", padx=12)

        self.status_var = tk.StringVar(value="Sẵn sàng")
        ttk.Label(header, textvariable=self.status_var, foreground="#64748b").pack(
            side="left" if self._embedded_shell else "right"
        )

        # Thanh tìm kiếm & lọc
        filter_bar = ttk.LabelFrame(self, text="Tìm kiếm & Bộ lọc tài liệu", padding=8)
        filter_bar.pack(fill="x", pady=(0, 8))

        ttk.Label(filter_bar, text="Môn học:").pack(side="left", padx=(0, 4))
        self.subject_var = tk.StringVar(value="Tất cả")
        self.subject_cb = ttk.Combobox(
            filter_bar,
            textvariable=self.subject_var,
            state="readonly",
            width=22,
        )
        self.subject_cb.pack(side="left", padx=(0, 10))
        self.subject_cb.bind("<<ComboboxSelected>>", lambda _e: self.refresh_documents())

        ttk.Label(filter_bar, text="Từ khóa:").pack(side="left", padx=(0, 4))
        self.search_entry = ttk.Entry(filter_bar, width=28)
        self.search_entry.pack(side="left", padx=(0, 10))
        self.search_entry.bind("<Return>", lambda e: self.refresh_documents())

        ttk.Button(filter_bar, text="Tìm kiếm", command=self.refresh_documents).pack(side="left", padx=(0, 6))
        ttk.Button(filter_bar, text="Làm mới", command=self.refresh_documents).pack(side="left", padx=(0, 6))
        ttk.Button(
            filter_bar,
            text="+ Tải lên tài liệu mới",
            command=self.open_upload_dialog,
        ).pack(side="right")

        # Bảng danh sách tài liệu (Treeview)
        tree_frame = ttk.Frame(self)
        tree_frame.pack(fill="both", expand=True, pady=(0, 8))

        cols = ("id", "title", "subject", "size", "downloads", "rating", "uploader", "created")
        self.tree = ttk.Treeview(tree_frame, columns=cols, show="headings", selectmode="browse")

        self.tree.heading("id", text="Mã")
        self.tree.heading("title", text="Tiêu đề tài liệu")
        self.tree.heading("subject", text="Môn học")
        self.tree.heading("size", text="Dung lượng")
        self.tree.heading("downloads", text="Lượt tải")
        self.tree.heading("rating", text="Đánh giá TB")
        self.tree.heading("uploader", text="Người đăng")
        self.tree.heading("created", text="Ngày tải lên")

        self.tree.column("id", width=45, anchor="center")
        self.tree.column("title", width=240, anchor="w")
        self.tree.column("subject", width=140, anchor="w")
        self.tree.column("size", width=80, anchor="center")
        self.tree.column("downloads", width=70, anchor="center")
        self.tree.column("rating", width=90, anchor="center")
        self.tree.column("uploader", width=120, anchor="w")
        self.tree.column("created", width=110, anchor="center")

        tree_scroll = ttk.Scrollbar(tree_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=tree_scroll.set)

        self.tree.pack(side="left", fill="both", expand=True)
        tree_scroll.pack(side="right", fill="y")
        self.tree.bind("<Double-1>", lambda _e: self.show_document_detail())

        # Thanh thao tác bên dưới
        actions = ttk.Frame(self)
        actions.pack(fill="x")

        ttk.Button(actions, text="Xem chi tiết", command=self.show_document_detail).pack(side="left", padx=(0, 6))
        ttk.Button(actions, text="⬇ Tải tệp về máy", command=self.download_selected).pack(side="left", padx=(0, 6))
        ttk.Button(actions, text="★ Đánh giá sao (1-5★)", command=self.open_rate_dialog).pack(side="left", padx=(0, 6))
        ttk.Button(actions, text="🚩 Báo cáo vi phạm", command=self.report_selected_doc).pack(side="right")

    # =========================================================================
    # TẢI DỮ LIỆU
    # =========================================================================

    def load_subjects(self) -> None:
        """Tải danh sách môn học từ máy chủ trong luồng nền."""
        def worker():
            try:
                url = self._get_server_url()
                data = request_json(url, "GET", "/api/m04/subjects")
                items = data.get("items", [])
                names = ["Tất cả"] + [f"{s.get('KyHieuMonHoc', '')} - {s.get('TenMonHoc', '')}" for s in items]
                self._post_event(self._apply_subjects, items, names)
            except Exception as e:
                self._post_event(self.status_var.set, f"Lỗi tải môn học: {e}")

        threading.Thread(target=worker, daemon=True).start()

    def load_communities(self) -> None:
        def worker():
            try:
                url = self._get_server_url()
                data = request_json(url, "GET", "/api/m02/communities/tree")
                items = data.get("items", [])
                self._post_event(self._apply_communities, items)
            except Exception:
                pass

        threading.Thread(target=worker, daemon=True).start()

    def _apply_communities(self, items: list[dict]) -> None:
        self._communities = items

    def _apply_subjects(self, items: list[dict], names: list[str]) -> None:
        self._subjects = items
        self.subject_cb["values"] = names
        if names:
            self.subject_cb.current(0)

    def refresh_documents(self) -> None:
        """Lấy danh sách tài liệu theo bộ lọc."""
        if not self._subjects:
            self.load_subjects()
        if not self._communities:
            self.load_communities()
        self.status_var.set("Đang tìm kiếm tài liệu...")
        kw = self.search_entry.get().strip()

        # Xác định ID môn học nếu có chọn
        sub_id = None
        idx = self.subject_cb.current()
        if idx > 0 and idx - 1 < len(self._subjects):
            sub_id = self._subjects[idx - 1]["MaMonHoc"]

        def worker():
            try:
                url = self._get_server_url()
                path = query_path("/api/m04/documents/search", keyword=kw, ma_mon_hoc=sub_id, limit=50)
                data = request_json(url, "GET", path)
                items = data.get("items", [])
                self._post_event(self._apply_documents, items)
            except Exception as e:
                self._post_event(self.status_var.set, f"Lỗi: {e}")

        threading.Thread(target=worker, daemon=True).start()

    def _apply_documents(self, docs: list[dict]) -> None:
        self._docs_data = docs
        for item in self.tree.get_children():
            self.tree.delete(item)

        for d in docs:
            size_kb = d.get("KichThuocByte", 0) / 1024
            size_str = f"{size_kb:.1f} KB" if size_kb < 1024 else f"{size_kb/1024:.1f} MB"
            rating = d.get("DiemDanhGiaTB", 0.0)
            star_str = f"★ {rating:.1f}" if rating else "Chưa có"
            created = str(d.get("NgayTao", ""))[:10]

            self.tree.insert(
                "",
                "end",
                iid=str(d.get("MaTaiLieu")),
                values=(
                    d.get("MaTaiLieu"),
                    d.get("TieuDe"),
                    d.get("TenMonHoc", ""),
                    size_str,
                    d.get("SoLuotTai", 0),
                    star_str,
                    d.get("TenNguoiDang", "Sinh viên"),
                    created,
                ),
            )
        self.status_var.set(f"Đã tải {len(docs)} tài liệu.")

    def _get_selected_doc(self) -> dict | None:
        sel = self.tree.selection()
        if not sel:
            messagebox.showinfo("Thông báo", "Vui lòng chọn một tài liệu trong bảng.")
            return None
        doc_id = int(sel[0])
        for d in self._docs_data:
            if d.get("MaTaiLieu") == doc_id:
                return d
        return None

    # =========================================================================
    # TẢI XUỐNG TỆP (DOWNLOAD)
    # =========================================================================

    def download_selected(self) -> None:
        """Tải tệp tin tài liệu đã chọn về máy tính."""
        doc = self._get_selected_doc()
        if not doc:
            return

        doc_id = doc["MaTaiLieu"]
        original_name = doc.get("TenTep", "tailieu.pdf")

        save_path = filedialog.asksaveasfilename(
            initialfile=original_name,
            title="Lưu tài liệu về máy",
        )
        if not save_path:
            return

        self.status_var.set("Đang tải tệp về máy...")

        def worker():
            try:
                base_url = self._get_server_url()
                url = f"{base_url}/api/m04/documents/{doc_id}/download"
                tok = self.token_provider().strip()
                headers = {"Authorization": f"Bearer {tok}"} if tok else {}
                req = urllib.request.Request(url, headers=headers)
                with urllib.request.urlopen(req, timeout=60) as resp, open(save_path, "wb") as fh:
                    while True:
                        chunk = resp.read(65536)
                        if not chunk:
                            break
                        fh.write(chunk)
                self._post_event(self._on_download_complete, save_path)
            except Exception as e:
                self._post_event(messagebox.showerror, "Lỗi tải về", str(e))
                self._post_event(self.status_var.set, f"Lỗi tải về: {e}")

        threading.Thread(target=worker, daemon=True).start()

    def report_selected_doc(self) -> None:
        doc = self._get_selected_doc()
        if not doc:
            return
        ReportViolationDialog(
            self,
            get_server_url=self._get_server_url,
            get_token=self.token_provider,
            loai_noi_dung="TaiLieu",
            id_noi_dung=int(doc["MaTaiLieu"]),
            target_label=f"Tài liệu #{doc['MaTaiLieu']}: {doc.get('TieuDe', '')}",
            on_submitted=lambda msg: self.status_var.set(msg),
        )

    def _on_download_complete(self, path: str) -> None:
        self.status_var.set(f"Đã tải tệp về: {Path(path).name}")
        messagebox.showinfo("Thành công", f"Đã lưu tệp thành công tại:\n{path}")
        self.refresh_documents()

    # =========================================================================
    # XEM CHI TIẾT
    # =========================================================================

    def show_document_detail(self) -> None:
        """Mở cửa sổ chi tiết tài liệu kèm mô tả và các đánh giá."""
        doc = self._get_selected_doc()
        if not doc:
            return

        doc_id = doc["MaTaiLieu"]

        def worker():
            try:
                url = self._get_server_url()
                tok = self.token_provider().strip()
                data = request_json(url, "GET", f"/api/m04/documents/{doc_id}", token=tok)
                self._post_event(self._display_detail_dialog, data)
            except Exception as e:
                self._post_event(messagebox.showerror, "Lỗi", str(e))

        threading.Thread(target=worker, daemon=True).start()

    def _display_detail_dialog(self, data: dict) -> None:
        doc = data.get("document", {})
        ratings = data.get("ratings", [])

        top = tk.Toplevel(self)
        top.title(f"Chi tiết: {doc.get('TieuDe')}")
        top.geometry("560x480")
        top.grab_set()

        content = ttk.Frame(top, padding=14)
        content.pack(fill="both", expand=True)

        ttk.Label(content, text=doc.get("TieuDe"), font=("Segoe UI", 12, "bold"), wraplength=520).pack(anchor="w", pady=(0, 6))

        avg_score = float(doc.get("DiemDanhGiaTB") or 0.0)
        info_text = (
            f"Môn học: {doc.get('TenMonHoc', '')} ({doc.get('KyHieuMonHoc', '')})\n"
            f"Người đăng: {doc.get('TenNguoiDang', '')}\n"
            f"Cộng đồng: {doc.get('TenCongDong', '')}\n"
            f"Tên tệp gốc: {doc.get('TenTep', '')} · Dung lượng: {float(doc.get('KichThuocByte') or 0)/1024:.1f} KB\n"
            f"Lượt tải: {doc.get('SoLuotTai', 0)} · Đánh giá trung bình: ★ {avg_score:.2f}/5"
        )
        ttk.Label(content, text=info_text, justify="left", foreground="#334155").pack(anchor="w", pady=(0, 8))

        ttk.Label(content, text="Mô tả nội dung:", font=("Segoe UI", 10, "bold")).pack(anchor="w")
        desc_lbl = ttk.Label(content, text=doc.get("MoTa") or "(Không có mô tả)", wraplength=520, justify="left")
        desc_lbl.pack(anchor="w", pady=(2, 10))

        ttk.Separator(content, orient="horizontal").pack(fill="x", pady=6)

        ttk.Label(content, text=f"Nhận xét & Đánh giá ({len(ratings)} lượt):", font=("Segoe UI", 10, "bold")).pack(anchor="w")

        r_body = ttk.Frame(content)
        r_body.pack(fill="both", expand=True, pady=(4, 0))

        r_text = tk.Text(r_body, height=8, wrap="word", relief="solid", borderwidth=1)
        r_scroll = ttk.Scrollbar(r_body, orient="vertical", command=r_text.yview)
        r_text.configure(yscrollcommand=r_scroll.set)

        r_text.pack(side="left", fill="both", expand=True)
        r_scroll.pack(side="right", fill="y")

        if not ratings:
            r_text.insert("end", "Chưa có nhận xét nào cho tài liệu này.")
        else:
            for r in ratings:
                stars = "★" * r.get("Diem", 5) + "☆" * (5 - r.get("Diem", 5))
                author = r.get("TenNguoiDanhGia", "Sinh viên")
                date = str(r.get("NgayDanhGia", ""))[:16]
                comment = r.get("NhanXet") or "(Không kèm nhận xét)"
                r_text.insert("end", f"{author} · {stars} ({date})\n  {comment}\n\n")

        r_text.config(state="disabled")

        d_btns = ttk.Frame(content)
        d_btns.pack(fill="x", pady=(10, 0))
        ttk.Button(d_btns, text="⬇ Tải về máy", command=lambda: (top.destroy(), self.download_selected())).pack(side="left")
        ttk.Button(d_btns, text="★ Đánh giá", command=lambda: (top.destroy(), self.open_rate_dialog())).pack(side="left", padx=6)
        ttk.Button(d_btns, text="Đóng", command=top.destroy).pack(side="right")

    # =========================================================================
    # TẢI LÊN TÀI LIỆU MỚI (UPLOAD)
    # =========================================================================

    def open_upload_dialog(self) -> None:
        """Mở hộp thoại tải lên tài liệu mới."""
        token = self.token_provider()
        if not token:
            messagebox.showwarning("Cần đăng nhập", "Vui lòng đăng nhập tài khoản trước khi tải lên tài liệu.")
            return

        top = tk.Toplevel(self)
        top.title("Tải lên tài liệu học tập mới (<20MB)")
        top.geometry("520x420")
        top.grab_set()

        frm = ttk.Frame(top, padding=16)
        frm.pack(fill="both", expand=True)

        ttk.Label(frm, text="Tải Lên Tài Liệu", font=("Segoe UI", 12, "bold")).pack(anchor="w", pady=(0, 10))

        # Chọn tệp
        file_box = ttk.Frame(frm)
        file_box.pack(fill="x", pady=4)
        ttk.Label(file_box, text="Tệp tin (*):").pack(side="left")
        file_path_var = tk.StringVar()
        file_entry = ttk.Entry(file_box, textvariable=file_path_var, width=34)
        file_entry.pack(side="left", padx=6)

        def browse_file():
            p = filedialog.askopenfilename(
                title="Chọn tệp tài liệu (< 20 MB)",
                filetypes=[
                    ("Tài liệu & Hình ảnh", "*.pdf;*.docx;*.doc;*.pptx;*.ppt;*.xlsx;*.xls;*.zip;*.rar;*.txt;*.png;*.jpg;*.jpeg"),
                    ("Tất cả tệp", "*.*"),
                ],
            )
            if p:
                file_path_var.set(p)

        ttk.Button(file_box, text="Duyệt...", command=browse_file).pack(side="left")

        # Tiêu đề
        ttk.Label(frm, text="Tiêu đề tài liệu (*, tối thiểu 2 ký tự):").pack(anchor="w", pady=(6, 2))
        title_entry = ttk.Entry(frm, width=54)
        title_entry.pack(fill="x", pady=2)

        # Môn học
        ttk.Label(frm, text="Môn học (*):").pack(anchor="w", pady=(6, 2))
        subj_var = tk.StringVar()
        subj_cb = ttk.Combobox(frm, textvariable=subj_var, state="readonly")
        sub_items = [f"{s.get('KyHieuMonHoc', '')} - {s.get('TenMonHoc', '')}" for s in self._subjects]
        subj_cb["values"] = sub_items
        if sub_items:
            subj_cb.current(0)
        subj_cb.pack(fill="x", pady=2)

        # Cộng đồng
        ttk.Label(frm, text="Phạm vi Cộng đồng (*):").pack(anchor="w", pady=(6, 2))
        comm_var = tk.StringVar()
        comm_cb = ttk.Combobox(frm, textvariable=comm_var, state="readonly")
        comm_items = [f"{c.get('TenCongDong', '')} ({c.get('CapDo', '')})" for c in self._communities]
        comm_cb["values"] = comm_items or ["1 - Mặc định"]
        comm_cb.current(0)
        comm_cb.pack(fill="x", pady=2)

        # Mô tả
        ttk.Label(frm, text="Mô tả nội dung:").pack(anchor="w", pady=(6, 2))
        desc_txt = tk.Text(frm, height=4, wrap="word", relief="solid", borderwidth=1)
        desc_txt.pack(fill="x", pady=2)

        upload_btn_ref: dict[str, ttk.Button] = {}

        def do_upload():
            f_path = file_path_var.get().strip()
            title = title_entry.get().strip()
            desc = desc_txt.get("1.0", "end").strip()

            if not f_path or not os.path.exists(f_path):
                messagebox.showerror("Lỗi", "Vui lòng chọn tệp tin hợp lệ tồn tại trên máy.", parent=top)
                return

            if len(title) < 2:
                messagebox.showerror("Lỗi", "Tiêu đề tài liệu phải có ít nhất 2 ký tự.", parent=top)
                return

            idx = subj_cb.current()
            if idx < 0 or idx >= len(self._subjects):
                messagebox.showerror("Lỗi", "Vui lòng chọn một môn học.", parent=top)
                return
            sub_id = self._subjects[idx]["MaMonHoc"]

            c_idx = comm_cb.current()
            comm_id = int(self._communities[c_idx]["MaCongDong"]) if (0 <= c_idx < len(self._communities)) else 1

            # Kiểm tra kích thước <= 20MB
            size_mb = os.path.getsize(f_path) / (1024 * 1024)
            if size_mb > 20:
                messagebox.showerror("Lỗi kích thước", f"Tệp tin vượt quá 20 MB ({size_mb:.2f} MB). Máy chủ từ chối.", parent=top)
                return

            if "btn" in upload_btn_ref:
                upload_btn_ref["btn"].configure(state="disabled")
            self.status_var.set("Đang tải tệp lên máy chủ...")

            def on_upload_ok():
                if top.winfo_exists():
                    top.destroy()
                messagebox.showinfo("Thành công", "Đã tải lên tài liệu thành công!")
                self.refresh_documents()

            def on_upload_err(msg: str):
                if top.winfo_exists() and "btn" in upload_btn_ref:
                    upload_btn_ref["btn"].configure(state="normal")
                messagebox.showerror("Lỗi tải lên", msg, parent=top if top.winfo_exists() else self)
                self.status_var.set(f"Lỗi tải lên: {msg}")

            def upload_worker():
                try:
                    import urllib.request
                    boundary = uuid.uuid4().hex
                    body = bytearray()

                    def add_field(name, value):
                        body.extend(f"--{boundary}\r\n".encode("utf-8"))
                        body.extend(f'Content-Disposition: form-data; name="{name}"\r\n\r\n'.encode("utf-8"))
                        body.extend(f"{value}\r\n".encode("utf-8"))

                    add_field("tieu_de", title)
                    add_field("ma_mon_hoc", str(sub_id))
                    add_field("ma_cong_dong", str(comm_id))
                    add_field("mo_ta", desc)

                    # Add file
                    filename = Path(f_path).name.replace('"', "_")
                    body.extend(f"--{boundary}\r\n".encode("utf-8"))
                    body.extend(f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'.encode("utf-8"))
                    body.extend(b"Content-Type: application/octet-stream\r\n\r\n")
                    with open(f_path, "rb") as f:
                        body.extend(f.read())
                    body.extend(b"\r\n")
                    body.extend(f"--{boundary}--\r\n".encode("utf-8"))

                    url = f"{self._get_server_url()}/api/m04/documents/upload"
                    req = urllib.request.Request(
                        url,
                        data=bytes(body),
                        headers={
                            "Content-Type": f"multipart/form-data; boundary={boundary}",
                            "Authorization": f"Bearer {token}",
                        },
                        method="POST",
                    )
                    with urllib.request.urlopen(req, timeout=60) as resp:
                        json.loads(resp.read().decode("utf-8"))
                        self._post_event(on_upload_ok)
                except urllib.error.HTTPError as err:
                    raw = err.read().decode("utf-8", errors="replace")
                    msg = raw or str(err)
                    try:
                        parsed = json.loads(raw) if raw else {}
                        if isinstance(parsed, dict) and parsed.get("detail"):
                            msg = str(parsed["detail"])
                    except json.JSONDecodeError:
                        pass
                    self._post_event(on_upload_err, msg)
                except Exception as e:
                    self._post_event(on_upload_err, str(e))

            threading.Thread(target=upload_worker, daemon=True).start()

        btn_box = ttk.Frame(frm)
        btn_box.pack(fill="x", pady=(12, 0))
        up_btn = ttk.Button(btn_box, text="Tải lên ngay", command=do_upload)
        up_btn.pack(side="right")
        upload_btn_ref["btn"] = up_btn
        ttk.Button(btn_box, text="Hủy", command=top.destroy).pack(side="right", padx=8)

    # =========================================================================
    # ĐÁNH GIÁ TÀI LIỆU (RATE 1-5 SAO)
    # =========================================================================

    def open_rate_dialog(self) -> None:
        """Mở hộp thoại đánh giá sao 1-5 cho tài liệu được chọn."""
        token = self.token_provider()
        if not token:
            messagebox.showwarning("Cần đăng nhập", "Vui lòng đăng nhập tài khoản để đánh giá tài liệu.")
            return

        doc = self._get_selected_doc()
        if not doc:
            return

        doc_id = doc["MaTaiLieu"]

        top = tk.Toplevel(self)
        top.title("Đánh giá chất lượng tài liệu")
        top.geometry("420x300")
        top.grab_set()

        frm = ttk.Frame(top, padding=16)
        frm.pack(fill="both", expand=True)

        ttk.Label(frm, text="Đánh Giá Tài Liệu", font=("Segoe UI", 12, "bold")).pack(anchor="w", pady=(0, 6))
        ttk.Label(frm, text=doc.get("TieuDe"), wraplength=380, foreground="#2563eb").pack(anchor="w", pady=(0, 10))

        ttk.Label(frm, text="Chọn số sao (1 đến 5 sao):", font=("Segoe UI", 10, "bold")).pack(anchor="w")
        score_var = tk.IntVar(value=5)
        score_box = ttk.Frame(frm)
        score_box.pack(fill="x", pady=6)

        for s in range(1, 6):
            ttk.Radiobutton(score_box, text=f"{s} ★", variable=score_var, value=s).pack(side="left", padx=8)

        ttk.Label(frm, text="Nhận xét của bạn:").pack(anchor="w", pady=(6, 2))
        cmt_entry = ttk.Entry(frm, width=42)
        cmt_entry.pack(fill="x", pady=2)

        def do_rate():
            score = score_var.get()
            comment = cmt_entry.get().strip()
            top.destroy()
            self.status_var.set("Đang gửi đánh giá...")

            def worker():
                try:
                    url = self._get_server_url()
                    res = request_json(
                        url,
                        "POST",
                        f"/api/m04/documents/{doc_id}/rate",
                        token=token,
                        payload={"diem": score, "nhan_xet": comment},
                    )
                    new_avg = res.get("new_average_score", score)
                    self._post_event(
                        messagebox.showinfo,
                        "Đã đánh giá",
                        f"Cảm ơn bạn đã đánh giá {score}★!\nĐiểm trung bình hiện tại: {new_avg:.2f}/5",
                    )
                    self._post_event(self.refresh_documents)
                except ApiError as ae:
                    self._post_event(messagebox.showwarning, "Đánh giá thất bại", str(ae))
                    self._post_event(self.status_var.set, f"Lỗi: {ae}")
                except Exception as e:
                    self._post_event(messagebox.showerror, "Lỗi", str(e))
                    self._post_event(self.status_var.set, f"Lỗi: {e}")

            threading.Thread(target=worker, daemon=True).start()

        btn_box = ttk.Frame(frm)
        btn_box.pack(fill="x", pady=(16, 0))
        ttk.Button(btn_box, text="Gửi đánh giá", command=do_rate).pack(side="right")
        ttk.Button(btn_box, text="Đóng", command=top.destroy).pack(side="right", padx=8)
