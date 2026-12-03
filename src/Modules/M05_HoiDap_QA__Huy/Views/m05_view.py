"""Tkinter Desktop View cho M5: Hỏi đáp Học thuật (Q&A & Upvote) (Huy).
Giao diện người dùng Desktop (Tkinter / ttk):
- Tìm kiếm & lọc câu hỏi theo môn học, từ khóa, thẻ hashtags (#Socket, #SQL, #Python).
- Hiển thị danh sách câu hỏi kèm trạng thái giải quyết và số lượng câu trả lời.
- Xem chi tiết câu hỏi và danh sách câu trả lời sắp xếp thông minh (Đáp án đúng & Upvote cao lên đầu).
- Đặt câu hỏi mới theo môn học.
- Gửi câu trả lời giải đáp thắc mắc.
- Bấm Upvote cho câu trả lời hữu ích (1 lần/người).
- Chủ câu hỏi / Admin chốt Đáp án đúng (Ghim nổi bật).
"""
from __future__ import annotations

import json
import queue
import threading
import tkinter as tk
from tkinter import messagebox, ttk
from typing import Callable

from client_ui import ReportViolationDialog, release_tk_variables
from src.Shared.tcp_view_client import TCPClientError, tcp_request


class Module05View(ttk.Frame):
    """Màn hình Desktop Diễn Đàn Hỏi Đáp Học Thuật Q&A (Huy - M5)."""

    def __init__(
        self,
        parent,
        server_url: str = "",
        token_provider: Callable[[], str] | None = None,
        server_url_provider: Callable[[], str] | None = None,
        get_current_user: Callable[[], dict | None] | None = None,
        embedded_shell: bool = False,
    ):
        super().__init__(parent, padding=12)
        self.server_url = server_url or "127.0.0.1:9000"
        self.token_provider = token_provider or (lambda: "")
        self.server_url_provider = server_url_provider or (lambda: self.server_url)
        self._get_current_user = get_current_user or (lambda: None)
        self._embedded_shell = embedded_shell

        self._events: queue.Queue = queue.Queue()
        self._subjects: list[dict] = []
        self._communities: list[dict] = []
        self._questions_data: list[dict] = []
        self._current_answers: list[dict] = []
        self._selected_question: dict | None = None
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
        self.refresh_questions()

    def destroy(self) -> None:
        self._cleanup_resources()
        super().destroy()

    def on_session_changed(self) -> None:
        if not self.token_provider().strip():
            self._questions_data = []
            self._current_answers = []
            self._selected_question = None
            for item in self.tree.get_children():
                self.tree.delete(item)
            for item in self.ans_tree.get_children():
                self.ans_tree.delete(item)
            self.q_title_lbl.config(text="Chọn một câu hỏi để xem câu trả lời")
            self.q_meta_lbl.config(text="")
            for txt in (self.q_content_txt, self.ans_detail_txt):
                txt.config(state="normal")
                txt.delete("1.0", "end")
                txt.config(state="disabled")
            self.status_var.set("Đã đăng xuất.")
            return
        self.load_subjects()
        self.load_communities()
        self.refresh_questions()

    def _drain_events(self) -> None:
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
        # Header
        header = ttk.Frame(self)
        header.pack(fill="x", pady=(0, 8))

        if not self._embedded_shell:
            ttk.Label(
                header,
                text="M5 · Diễn Đàn Hỏi Đáp Học Thuật (Q&A & Upvote)",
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
        filter_bar = ttk.LabelFrame(self, text="Tìm kiếm & Lọc câu hỏi", padding=8)
        filter_bar.pack(fill="x", pady=(0, 8))

        ttk.Label(filter_bar, text="Môn học:").pack(side="left", padx=(0, 4))
        self.subject_var = tk.StringVar(value="Tất cả")
        self.subject_cb = ttk.Combobox(filter_bar, textvariable=self.subject_var, state="readonly", width=18)
        self.subject_cb.pack(side="left", padx=(0, 8))
        self.subject_cb.bind("<<ComboboxSelected>>", lambda _e: self.refresh_questions())

        ttk.Label(filter_bar, text="Từ khóa / #Thẻ:").pack(side="left", padx=(0, 4))
        self.search_entry = ttk.Entry(filter_bar, width=22)
        self.search_entry.pack(side="left", padx=(0, 8))
        self.search_entry.bind("<Return>", lambda e: self.refresh_questions())

        ttk.Label(filter_bar, text="Trạng thái:").pack(side="left", padx=(0, 4))
        self.status_filter_var = tk.StringVar(value="Tất cả")
        self.status_filter_cb = ttk.Combobox(
            filter_bar,
            textvariable=self.status_filter_var,
            values=("Tất cả", "Chưa giải quyết", "Đã giải quyết"),
            state="readonly",
            width=15,
        )
        self.status_filter_cb.pack(side="left", padx=(0, 8))
        self.status_filter_cb.bind("<<ComboboxSelected>>", lambda _e: self.refresh_questions())

        ttk.Button(filter_bar, text="Tìm kiếm", command=self.refresh_questions).pack(side="left", padx=(0, 6))
        ttk.Button(filter_bar, text="Làm mới", command=self.refresh_questions).pack(side="left", padx=(0, 6))
        ttk.Button(filter_bar, text="+ Đặt câu hỏi mới", command=self.open_ask_dialog).pack(side="right")

        # Phân chia 2 vùng: Danh sách câu hỏi (Trên) & Chi tiết + Câu trả lời (Dưới)
        paned = ttk.PanedWindow(self, orient="vertical")
        paned.pack(fill="both", expand=True)

        # Khung danh sách câu hỏi
        top_frame = ttk.Frame(paned)
        paned.add(top_frame, weight=1)

        cols = ("id", "title", "subject", "tags", "answers", "status", "author", "created")
        self.tree = ttk.Treeview(top_frame, columns=cols, show="headings", selectmode="browse")

        self.tree.heading("id", text="Mã")
        self.tree.heading("title", text="Tiêu đề câu hỏi")
        self.tree.heading("subject", text="Môn học")
        self.tree.heading("tags", text="Thẻ từ khóa")
        self.tree.heading("answers", text="Câu trả lời")
        self.tree.heading("status", text="Trạng thái")
        self.tree.heading("author", text="Người hỏi")
        self.tree.heading("created", text="Thời gian")

        self.tree.column("id", width=45, anchor="center")
        self.tree.column("title", width=250, anchor="w")
        self.tree.column("subject", width=120, anchor="w")
        self.tree.column("tags", width=110, anchor="w")
        self.tree.column("answers", width=80, anchor="center")
        self.tree.column("status", width=110, anchor="center")
        self.tree.column("author", width=120, anchor="w")
        self.tree.column("created", width=100, anchor="center")

        tree_scroll = ttk.Scrollbar(top_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=tree_scroll.set)

        self.tree.pack(side="left", fill="both", expand=True)
        tree_scroll.pack(side="right", fill="y")
        self.tree.bind("<<TreeviewSelect>>", self._on_question_selected)

        # Khung chi tiết câu hỏi & thảo luận (Dưới)
        bottom_frame = ttk.LabelFrame(paned, text="Nội dung thảo luận & Các câu trả lời", padding=8)
        paned.add(bottom_frame, weight=2)

        # Tiêu đề & nội dung câu hỏi được chọn
        self.q_title_lbl = ttk.Label(bottom_frame, text="Chọn một câu hỏi để xem câu trả lời", font=("Segoe UI", 11, "bold"))
        self.q_title_lbl.pack(anchor="w", pady=(0, 2))

        self.q_meta_lbl = ttk.Label(bottom_frame, text="", foreground="#64748b")
        self.q_meta_lbl.pack(anchor="w", pady=(0, 4))

        q_txt_wrap = ttk.Frame(bottom_frame)
        q_txt_wrap.pack(fill="x", pady=(0, 6))
        self.q_content_txt = tk.Text(
            q_txt_wrap,
            height=3,
            wrap="word",
            bg="#F8FAFC",
            fg="#0F172A",
            relief="flat",
            highlightthickness=1,
            highlightbackground="#E2E8F0",
            padx=10,
            pady=6,
            state="disabled",
        )
        q_sb = ttk.Scrollbar(q_txt_wrap, orient="vertical", command=self.q_content_txt.yview)
        self.q_content_txt.configure(yscrollcommand=q_sb.set)
        self.q_content_txt.pack(side="left", fill="x", expand=True)
        q_sb.pack(side="right", fill="y")

        # Danh sách các câu trả lời
        ans_box = ttk.Frame(bottom_frame)
        ans_box.pack(fill="both", expand=True, pady=(0, 4))

        ans_cols = ("id", "correct", "upvotes", "author", "content", "created")
        self.ans_tree = ttk.Treeview(ans_box, columns=ans_cols, show="headings", selectmode="browse", height=4)

        self.ans_tree.heading("id", text="ID")
        self.ans_tree.heading("correct", text="Đáp án đúng")
        self.ans_tree.heading("upvotes", text="Upvotes 👍")
        self.ans_tree.heading("author", text="Người trả lời")
        self.ans_tree.heading("content", text="Tóm tắt giải đáp (chọn để đọc đầy đủ bên dưới)")
        self.ans_tree.heading("created", text="Thời gian")

        self.ans_tree.column("id", width=40, anchor="center")
        self.ans_tree.column("correct", width=105, anchor="center")
        self.ans_tree.column("upvotes", width=80, anchor="center")
        self.ans_tree.column("author", width=120, anchor="w")
        self.ans_tree.column("content", width=380, anchor="w")
        self.ans_tree.column("created", width=100, anchor="center")

        ans_scroll = ttk.Scrollbar(ans_box, orient="vertical", command=self.ans_tree.yview)
        self.ans_tree.configure(yscrollcommand=ans_scroll.set)

        self.ans_tree.pack(side="left", fill="both", expand=True)
        ans_scroll.pack(side="right", fill="y")
        self.ans_tree.bind("<<TreeviewSelect>>", self._on_answer_selected)

        # Khung đọc toàn văn câu trả lời (không bị cắt cụt trên Treeview 1 dòng)
        ans_detail_wrap = ttk.LabelFrame(bottom_frame, text="Nội dung đầy đủ câu trả lời đang chọn", padding=4)
        ans_detail_wrap.pack(fill="x", pady=(0, 6))
        self.ans_detail_txt = tk.Text(
            ans_detail_wrap,
            height=4,
            wrap="word",
            bg="#F8FAFC",
            fg="#0F172A",
            relief="flat",
            highlightthickness=1,
            highlightbackground="#E2E8F0",
            padx=10,
            pady=6,
            state="disabled",
        )
        ans_detail_sb = ttk.Scrollbar(ans_detail_wrap, orient="vertical", command=self.ans_detail_txt.yview)
        self.ans_detail_txt.configure(yscrollcommand=ans_detail_sb.set)
        self.ans_detail_txt.pack(side="left", fill="x", expand=True)
        ans_detail_sb.pack(side="right", fill="y")

        # Thanh nút thao tác câu trả lời
        ans_actions = ttk.Frame(bottom_frame)
        ans_actions.pack(fill="x")

        self.upvote_btn = ttk.Button(ans_actions, text="Upvote", command=self.upvote_selected_answer, state="disabled")
        self.upvote_btn.pack(side="left", padx=(0, 6))
        self.mark_correct_btn = ttk.Button(
            ans_actions, text="Chốt đáp án đúng", command=self.mark_correct_selected_answer, state="disabled"
        )
        self.mark_correct_btn.pack(side="left", padx=(0, 6))
        self.report_q_btn = ttk.Button(
            ans_actions, text="Báo cáo câu hỏi", command=self.report_selected_question, state="disabled"
        )
        self.report_q_btn.pack(side="left", padx=(0, 6))
        self.report_ans_btn = ttk.Button(
            ans_actions, text="Báo cáo câu trả lời", command=self.report_selected_answer, state="disabled"
        )
        self.report_ans_btn.pack(side="left", padx=(0, 6))
        self.answer_btn = ttk.Button(
            ans_actions, text="Trả lời câu hỏi", command=self.open_answer_dialog, state="disabled"
        )
        self.answer_btn.pack(side="right")

    def _current_user_info(self) -> tuple[int | None, str]:
        me = self._get_current_user() if callable(self._get_current_user) else None
        if not isinstance(me, dict):
            return None, ""
        uid = me.get("MaNguoiDung")
        try:
            uid_int = int(uid) if uid is not None else None
        except (TypeError, ValueError):
            uid_int = None
        return uid_int, str(me.get("VaiTro") or "")

    def _update_qa_action_buttons(self) -> None:
        my_id, role = self._current_user_info()
        q = self._selected_question
        has_q = isinstance(q, dict)
        self.answer_btn.configure(state="normal" if has_q else "disabled")
        is_q_owner = has_q and my_id is not None and q.get("MaNguoiDung") is not None and int(q["MaNguoiDung"]) == my_id
        self.report_q_btn.configure(state="normal" if (has_q and not is_q_owner) else "disabled")

        sel = self.ans_tree.selection()
        ans = None
        if sel:
            aid = int(sel[0])
            ans = next((a for a in self._current_answers if a.get("MaCauTraLoi") == aid), None)
        has_ans = isinstance(ans, dict)
        is_ans_owner = (
            has_ans and my_id is not None and ans.get("MaNguoiDung") is not None and int(ans["MaNguoiDung"]) == my_id
        )
        can_upvote = has_ans and not bool(ans.get("da_vote")) and not is_ans_owner
        can_mark = (
            has_q
            and has_ans
            and (is_q_owner or role == "QuanTriVien")
            and not bool(ans.get("LaCauTraLoiDung"))
        )
        self.upvote_btn.configure(state="normal" if can_upvote else "disabled")
        self.mark_correct_btn.configure(state="normal" if can_mark else "disabled")
        self.report_ans_btn.configure(state="normal" if (has_ans and not is_ans_owner) else "disabled")

    # =========================================================================
    # TẢI DỮ LIỆU
    # =========================================================================

    def load_subjects(self) -> None:
        def worker():
            try:
                addr = self._get_server_url()
                data = tcp_request(addr, "M04", "SUBJECT_LIST", retries=2)
                items = data.get("items", [])
                names = ["Tất cả"] + [f"{s.get('KyHieuMonHoc', '')} - {s.get('TenMonHoc', '')}" for s in items]
                self._post_event(self._apply_subjects, items, names)
            except Exception as e:
                self._post_event(self.status_var.set, f"Lỗi tải môn học: {e}")

        threading.Thread(target=worker, daemon=True).start()

    def load_communities(self) -> None:
        def worker():
            try:
                addr = self._get_server_url()
                data = tcp_request(addr, "M02", "COMMUNITIES_TREE", retries=2)
                self._post_event(self._apply_communities, data.get("items", []))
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

    def refresh_questions(self) -> None:
        if not self._subjects:
            self.load_subjects()
        if not self._communities:
            self.load_communities()
        self.status_var.set("Đang tìm kiếm câu hỏi...")
        kw = self.search_entry.get().strip()

        sub_id = None
        idx = self.subject_cb.current()
        if idx > 0 and idx - 1 < len(self._subjects):
            sub_id = self._subjects[idx - 1]["MaMonHoc"]

        status_txt = self.status_filter_var.get()
        da_giai_quyet = None
        if status_txt == "Đã giải quyết":
            da_giai_quyet = True
        elif status_txt == "Chưa giải quyết":
            da_giai_quyet = False

        def worker():
            try:
                addr = self._get_server_url()
                payload: dict[str, object] = {"limit": 50}
                if kw and not kw.startswith("#"):
                    payload["keyword"] = kw
                if kw and kw.startswith("#"):
                    payload["the_tu_khoa"] = kw
                if sub_id is not None:
                    payload["ma_mon_hoc"] = sub_id
                if da_giai_quyet is not None:
                    payload["da_giai_quyet"] = da_giai_quyet
                data = tcp_request(addr, "M05", "QUESTION_LIST", payload=payload, retries=2)
                items = data.get("items", [])
                self._post_event(self._apply_questions, items)
            except Exception as e:
                self._post_event(self.status_var.set, f"Lỗi: {e}")

        threading.Thread(target=worker, daemon=True).start()

    def _apply_questions(self, questions: list[dict]) -> None:
        self._questions_data = questions
        prev_qid = self._selected_question.get("MaCauHoi") if self._selected_question else None
        for item in self.tree.get_children():
            self.tree.delete(item)

        found_prev = False
        for q in questions:
            status = "✔ Đã giải quyết" if q.get("DaGiaiQuyet") else "Đang mở"
            created = str(q.get("NgayTao", ""))[:16]

            self.tree.insert(
                "",
                "end",
                iid=str(q.get("MaCauHoi")),
                values=(
                    q.get("MaCauHoi"),
                    q.get("TieuDe"),
                    q.get("TenMonHoc", ""),
                    q.get("TheTuKhoa", ""),
                    q.get("SoCauTraLoi", 0),
                    status,
                    q.get("TenTacGia", "Sinh viên"),
                    created,
                ),
            )
            if prev_qid is not None and q.get("MaCauHoi") == prev_qid:
                self._selected_question = q
                found_prev = True
                self.tree.selection_set(str(prev_qid))
        if prev_qid is not None and not found_prev:
            self._selected_question = None
            self._current_answers = []
            self.q_title_lbl.config(text="Chọn một câu hỏi để xem câu trả lời")
            self.q_meta_lbl.config(text="")
            for txt_w in (self.q_content_txt, self.ans_detail_txt):
                txt_w.config(state="normal")
                txt_w.delete("1.0", "end")
                txt_w.config(state="disabled")
            for item in self.ans_tree.get_children():
                self.ans_tree.delete(item)
        self._update_qa_action_buttons()
        self.status_var.set(f"Đã tải {len(questions)} câu hỏi.")

    def _on_answer_selected(self, _event=None) -> None:
        sel = self.ans_tree.selection()
        if not sel:
            self._update_qa_action_buttons()
            return
        aid = int(sel[0])
        found = next((a for a in self._current_answers if a.get("MaCauTraLoi") == aid), None)
        self.ans_detail_txt.config(state="normal")
        self.ans_detail_txt.delete("1.0", "end")
        if found:
            header = f"{found.get('TenNguoiTraLoi', 'Sinh viên')} · 👍 {found.get('SoUpvote', 0)}"
            if found.get("LaCauTraLoiDung"):
                header += " · ✔ ĐÁP ÁN ĐÚNG"
            self.ans_detail_txt.insert("end", f"{header}\n\n{found.get('NoiDung', '')}")
        self.ans_detail_txt.config(state="disabled")
        self._update_qa_action_buttons()

    def report_selected_question(self) -> None:
        if not self._selected_question:
            messagebox.showinfo("Thông báo", "Vui lòng chọn một câu hỏi để báo cáo.")
            return
        qid = int(self._selected_question["MaCauHoi"])
        ReportViolationDialog(
            self,
            get_server_url=self._get_server_url,
            get_token=self.token_provider,
            loai_noi_dung="CauHoi",
            id_noi_dung=qid,
            target_label=f"Câu hỏi #{qid}: {self._selected_question.get('TieuDe', '')}",
            on_submitted=lambda msg: self.status_var.set(msg),
        )

    def report_selected_answer(self) -> None:
        sel = self.ans_tree.selection()
        if not sel:
            messagebox.showinfo("Thông báo", "Vui lòng chọn một câu trả lời trong bảng để báo cáo.")
            return
        aid = int(sel[0])
        ans = next((a for a in self._current_answers if a.get("MaCauTraLoi") == aid), None)
        author = ans.get("TenNguoiTraLoi", "thành viên") if ans else "thành viên"
        ReportViolationDialog(
            self,
            get_server_url=self._get_server_url,
            get_token=self.token_provider,
            loai_noi_dung="CauTraLoi",
            id_noi_dung=aid,
            target_label=f"Câu trả lời #{aid} của {author}",
            on_submitted=lambda msg: self.status_var.set(msg),
        )

    def _on_question_selected(self, event=None) -> None:
        sel = self.tree.selection()
        if not sel:
            self._update_qa_action_buttons()
            return
        qid = int(sel[0])

        for q in self._questions_data:
            if q.get("MaCauHoi") == qid:
                self._selected_question = q
                break
        self._update_qa_action_buttons()
        self.load_question_detail(qid)

    def load_question_detail(self, qid: int) -> None:
        def worker():
            try:
                addr = self._get_server_url()
                tok = self.token_provider().strip()
                data = tcp_request(addr, "M05", "QUESTION_DETAIL", token=tok, payload={"question_id": qid}, retries=2)
                self._post_event(self._apply_question_detail, data, qid)
            except Exception as e:
                self._post_event(self.status_var.set, f"Lỗi: {e}")

        threading.Thread(target=worker, daemon=True).start()

    def _apply_question_detail(self, data: dict, expected_qid: int | None = None) -> None:
        q = data.get("question", {})
        if expected_qid is not None and self._selected_question is not None:
            if int(self._selected_question.get("MaCauHoi") or 0) != int(expected_qid):
                return
        if isinstance(q, dict) and q.get("MaCauHoi"):
            self._selected_question = q
        prev_ans_sel = self.ans_tree.selection()
        prev_aid = str(prev_ans_sel[0]) if prev_ans_sel else None

        answers = data.get("answers", [])
        self._current_answers = answers

        # Hiển thị tiêu đề và nội dung câu hỏi
        self.q_title_lbl.config(text=f"[{q.get('TenMonHoc', '')}] {q.get('TieuDe', '')}")
        tags = q.get("TheTuKhoa") or ""
        author = q.get("TenTacGia") or "Sinh viên"
        created = str(q.get("NgayTao", ""))[:16]
        status = "✔ Đã chốt đáp án đúng" if q.get("DaGiaiQuyet") else "Đang tìm câu trả lời"
        self.q_meta_lbl.config(text=f"Người hỏi: {author} · {created} · Thẻ: {tags} · {status}")

        self.q_content_txt.config(state="normal")
        self.q_content_txt.delete("1.0", "end")
        self.q_content_txt.insert("end", q.get("NoiDung", ""))
        self.q_content_txt.config(state="disabled")

        # Cập nhật bảng câu trả lời
        for item in self.ans_tree.get_children():
            self.ans_tree.delete(item)

        for a in answers:
            is_correct = "✔ ĐÁP ÁN ĐÚNG" if a.get("LaCauTraLoiDung") else ""
            upvotes = f"👍 {a.get('SoUpvote', 0)}" + (" ✓" if a.get("da_vote") else "")
            author = a.get("TenNguoiTraLoi", "Sinh viên")
            content = (a.get("NoiDung") or "").replace("\n", " ")
            created = str(a.get("NgayTao", ""))[:16]

            self.ans_tree.insert(
                "",
                "end",
                iid=str(a.get("MaCauTraLoi")),
                values=(
                    a.get("MaCauTraLoi"),
                    is_correct,
                    upvotes,
                    author,
                    content,
                    created,
                ),
            )
        if answers:
            target_iid = prev_aid if (prev_aid and prev_aid in self.ans_tree.get_children()) else str(answers[0].get("MaCauTraLoi"))
            self.ans_tree.selection_set(target_iid)
            self._on_answer_selected()
        else:
            self.ans_detail_txt.config(state="normal")
            self.ans_detail_txt.delete("1.0", "end")
            self.ans_detail_txt.insert("end", "Chưa có câu trả lời nào. Hãy là người đầu tiên giải đáp!")
            self.ans_detail_txt.config(state="disabled")
            self._update_qa_action_buttons()

    # =========================================================================
    # ĐẶT CÂU HỎI MỚI
    # =========================================================================

    def open_ask_dialog(self) -> None:
        token = self.token_provider()
        if not token:
            messagebox.showwarning("Cần đăng nhập", "Vui lòng đăng nhập tài khoản trước khi đặt câu hỏi.")
            return

        top = tk.Toplevel(self)
        top.title("Đặt câu hỏi thảo luận mới")
        top.geometry("560x560")
        top.minsize(520, 500)
        top.transient(self.winfo_toplevel())
        top.grab_set()

        frm = ttk.Frame(top, padding=16)
        frm.pack(fill="both", expand=True)

        ttk.Label(frm, text="Đặt Câu Hỏi Mới", font=("Segoe UI", 13, "bold")).pack(anchor="w", pady=(0, 10))

        ttk.Label(frm, text="Tiêu đề câu hỏi (*):").pack(anchor="w", pady=(4, 2))
        title_entry = ttk.Entry(frm, width=54)
        title_entry.pack(fill="x", pady=2)

        ttk.Label(frm, text="Môn học liên quan (*):").pack(anchor="w", pady=(4, 2))
        subj_var = tk.StringVar()
        subj_cb = ttk.Combobox(frm, textvariable=subj_var, state="readonly")
        sub_items = [f"{s['MaMonHoc']} - {s.get('TenMonHoc')}" for s in self._subjects]
        if sub_items:
            subj_cb["values"] = sub_items
            subj_cb.current(0)
        else:
            subj_cb["values"] = ["Đang tải danh sách môn học..."]
            subj_cb.current(0)
        subj_cb.pack(fill="x", pady=2)

        ttk.Label(frm, text="Cộng đồng (*):").pack(anchor="w", pady=(4, 2))
        comm_var = tk.StringVar()
        comm_cb = ttk.Combobox(
            frm,
            textvariable=comm_var,
            state="readonly" if self._communities else "normal",
        )
        if self._communities:
            comm_cb["values"] = [
                f"{c['MaCongDong']} - [{c.get('CapDo', '')}] {c.get('TenCongDong', '')}"
                for c in self._communities
            ]
            comm_cb.current(0)
        else:
            comm_var.set("1")
        comm_cb.pack(fill="x", pady=2)

        if not self._subjects:
            def _fetch_m05_subjects():
                try:
                    data = tcp_request(self._get_server_url(), "M04", "SUBJECT_LIST", retries=2)
                    items = data.get("items", [])

                    def _apply():
                        filter_names = ["Tất cả"] + [
                            f"{s.get('KyHieuMonHoc', '')} - {s.get('TenMonHoc', '')}" for s in items
                        ]
                        self._apply_subjects(items, filter_names)
                        if top.winfo_exists():
                            vals = [f"{s['MaMonHoc']} - {s.get('TenMonHoc')}" for s in items]
                            subj_cb["values"] = vals or ["Chưa có môn học nào"]
                            if vals:
                                subj_cb.current(0)

                    self._post_event(_apply)
                except Exception:
                    pass

            threading.Thread(target=_fetch_m05_subjects, daemon=True).start()

        ttk.Label(frm, text="Thẻ từ khóa (ví dụ: #Socket #Python #SQL):").pack(anchor="w", pady=(4, 2))
        tag_entry = ttk.Entry(frm, width=54)
        tag_entry.pack(fill="x", pady=2)

        # Pin buttons at the bottom BEFORE expanding content_txt so they are never clipped
        btn_box = ttk.Frame(frm)
        btn_box.pack(side="bottom", fill="x", pady=(10, 0))

        ttk.Label(frm, text="Nội dung câu hỏi chi tiết (*):").pack(anchor="w", pady=(4, 2))
        content_txt = tk.Text(
            frm,
            height=6,
            width=44,
            wrap="word",
            bg="#FFFFFF",
            fg="#0F172A",
            insertbackground="#0F172A",
            relief="flat",
            highlightthickness=1,
            highlightbackground="#CBD5E1",
            padx=8,
            pady=6,
        )
        content_txt.pack(fill="both", expand=True, pady=2)

        ask_btn_ref: dict[str, ttk.Button] = {}

        def do_submit():
            title = title_entry.get().strip()
            content = content_txt.get("1.0", "end").strip()
            tags = tag_entry.get().strip()

            if len(title) < 3:
                messagebox.showerror("Lỗi", "Tiêu đề câu hỏi phải có ít nhất 3 ký tự.", parent=top)
                return
            if len(content) < 5:
                messagebox.showerror("Lỗi", "Nội dung câu hỏi phải có ít nhất 5 ký tự.", parent=top)
                return

            if not self._subjects:
                self.status_var.set("Chưa tải được danh sách môn học, vui lòng bấm Làm mới.")
                messagebox.showerror("Lỗi", "Chưa có dữ liệu môn học từ máy chủ. Vui lòng bấm Làm mới và thử lại.", parent=top)
                return

            idx = subj_cb.current()
            if idx < 0 or idx >= len(self._subjects):
                messagebox.showerror("Lỗi", "Vui lòng chọn một môn học.", parent=top)
                return
            sub_id = self._subjects[idx]["MaMonHoc"]

            if self._communities and 0 <= comm_cb.current() < len(self._communities):
                comm_id = int(self._communities[comm_cb.current()]["MaCongDong"])
            else:
                try:
                    comm_id = int(comm_var.get().split("-")[0].strip() or "1")
                except ValueError:
                    comm_id = 1

            if "btn" in ask_btn_ref:
                ask_btn_ref["btn"].configure(state="disabled")
            self.status_var.set("Đang gửi câu hỏi...")

            def on_ok():
                if top.winfo_exists():
                    top.destroy()
                messagebox.showinfo("Thành công", "Đã đăng câu hỏi mới thành công!")
                self.refresh_questions()

            def on_err(msg: str):
                if top.winfo_exists() and "btn" in ask_btn_ref:
                    ask_btn_ref["btn"].configure(state="normal")
                messagebox.showerror("Lỗi", msg, parent=top if top.winfo_exists() else self)
                self.status_var.set(f"Lỗi: {msg}")

            def worker():
                try:
                    url = self._get_server_url()
                    payload = {
                        "tieu_de": title,
                        "noi_dung": content,
                        "ma_mon_hoc": sub_id,
                        "ma_cong_dong": comm_id,
                        "the_tu_khoa": tags,
                    }
                    tcp_request(url, "M05", "QUESTION_CREATE", token=token, payload=payload)
                    self._post_event(on_ok)
                except Exception as e:
                    self._post_event(on_err, str(e))

            threading.Thread(target=worker, daemon=True).start()

        ask_btn = ttk.Button(btn_box, text="Đăng câu hỏi", command=do_submit)
        ask_btn.pack(side="right")
        ask_btn_ref["btn"] = ask_btn
        ttk.Button(btn_box, text="Hủy", command=top.destroy).pack(side="right", padx=8)

    # =========================================================================
    # TRẢ LỜI CÂU HỎI
    # =========================================================================

    def open_answer_dialog(self) -> None:
        token = self.token_provider()
        if not token:
            messagebox.showwarning("Cần đăng nhập", "Vui lòng đăng nhập tài khoản trước khi trả lời.")
            return

        if not self._selected_question:
            messagebox.showinfo("Thông báo", "Vui lòng chọn một câu hỏi để trả lời.")
            return

        qid = self._selected_question["MaCauHoi"]

        top = tk.Toplevel(self)
        top.title(f"Trả lời câu hỏi #{qid}")
        top.geometry("520x340")
        top.minsize(460, 290)
        top.transient(self.winfo_toplevel())
        top.grab_set()

        frm = ttk.Frame(top, padding=14)
        frm.pack(fill="both", expand=True)

        ttk.Label(frm, text="Nhập câu trả lời giải đáp:", font=("Segoe UI", 11, "bold")).pack(anchor="w", pady=(0, 6))

        btn_box = ttk.Frame(frm)
        btn_box.pack(side="bottom", fill="x", pady=(10, 0))

        ans_txt = tk.Text(
            frm,
            height=6,
            wrap="word",
            bg="#FFFFFF",
            fg="#0F172A",
            insertbackground="#0F172A",
            relief="flat",
            highlightthickness=1,
            highlightbackground="#CBD5E1",
            padx=8,
            pady=6,
        )
        ans_txt.pack(fill="both", expand=True, pady=4)

        ans_btn_ref: dict[str, ttk.Button] = {}

        def do_submit_answer():
            noi_dung = ans_txt.get("1.0", "end").strip()
            if not noi_dung:
                messagebox.showerror("Lỗi", "Vui lòng nhập nội dung trả lời.", parent=top)
                return

            if "btn" in ans_btn_ref:
                ans_btn_ref["btn"].configure(state="disabled")
            self.status_var.set("Đang gửi câu trả lời...")

            def on_ok():
                if top.winfo_exists():
                    top.destroy()
                messagebox.showinfo("Thành công", "Đã gửi câu trả lời thành công!")
                self.load_question_detail(qid)
                self.refresh_questions()

            def on_err(msg: str):
                if top.winfo_exists() and "btn" in ans_btn_ref:
                    ans_btn_ref["btn"].configure(state="normal")
                messagebox.showerror("Lỗi", msg, parent=top if top.winfo_exists() else self)
                self.status_var.set(f"Lỗi: {msg}")

            def worker():
                try:
                    addr = self._get_server_url()
                    tcp_request(
                        addr,
                        "M05",
                        "ANSWER_CREATE",
                        token=token,
                        payload={"question_id": qid, "noi_dung": noi_dung},
                    )
                    self._post_event(on_ok)
                except Exception as e:
                    self._post_event(on_err, str(e))

            threading.Thread(target=worker, daemon=True).start()

        send_ans_btn = ttk.Button(btn_box, text="Gửi câu trả lời", command=do_submit_answer)
        send_ans_btn.pack(side="right")
        ans_btn_ref["btn"] = send_ans_btn
        ttk.Button(btn_box, text="Đóng", command=top.destroy).pack(side="right", padx=6)

    # =========================================================================
    # UPVOTE CÂU TRẢ LỜI (TC-16)
    # =========================================================================

    def upvote_selected_answer(self) -> None:
        token = self.token_provider()
        if not token:
            messagebox.showwarning("Cần đăng nhập", "Vui lòng đăng nhập để upvote câu trả lời.")
            return

        sel = self.ans_tree.selection()
        if not sel:
            messagebox.showinfo("Thông báo", "Vui lòng chọn một câu trả lời trong bảng để Upvote.")
            return

        ans_id = int(sel[0])
        qid = self._selected_question["MaCauHoi"] if self._selected_question else None

        def worker():
            try:
                addr = self._get_server_url()
                res = tcp_request(addr, "M05", "ANSWER_UPVOTE", token=token, payload={"answer_id": ans_id})
                new_votes = res.get("so_upvote", 1)
                self._post_event(messagebox.showinfo, "Thành công", f"Đã Upvote thành công! Tổng số vote: 👍 {new_votes}")
                if qid:
                    self._post_event(self.load_question_detail, qid)
            except TCPClientError as ae:
                self._post_event(messagebox.showwarning, "Không thể Upvote", str(ae))
            except Exception as e:
                self._post_event(messagebox.showerror, "Lỗi", str(e))

        threading.Thread(target=worker, daemon=True).start()

    # =========================================================================
    # CHỐT ĐÁP ÁN ĐÚNG (TC-17)
    # =========================================================================

    def mark_correct_selected_answer(self) -> None:
        token = self.token_provider()
        if not token:
            messagebox.showwarning("Cần đăng nhập", "Vui lòng đăng nhập để chốt đáp án đúng.")
            return

        sel = self.ans_tree.selection()
        if not sel:
            messagebox.showinfo("Thông báo", "Vui lòng chọn câu trả lời muốn chốt làm đáp án đúng.")
            return

        ans_id = int(sel[0])
        qid = self._selected_question["MaCauHoi"] if self._selected_question else 0
        if not messagebox.askyesno(
            "Xác nhận chốt đáp án đúng",
            f"Bạn muốn chốt câu trả lời #{ans_id} làm đáp án đúng cho câu hỏi này?",
            parent=self.winfo_toplevel(),
        ):
            return

        def worker():
            try:
                addr = self._get_server_url()
                tcp_request(addr, "M05", "ANSWER_MARK_CORRECT", token=token, payload={"answer_id": ans_id})
                self._post_event(messagebox.showinfo, "Đã chốt đáp án", "Đã chốt đáp án đúng thành công cho câu hỏi này!")
                if qid:
                    self._post_event(self.load_question_detail, qid)
                    self._post_event(self.refresh_questions)
            except TCPClientError as ae:
                title = "Không có quyền" if ae.status_code == 403 else "Không thể chốt đáp án"
                self._post_event(messagebox.showerror, title, str(ae))
            except Exception as e:
                self._post_event(messagebox.showerror, "Lỗi", str(e))

        threading.Thread(target=worker, daemon=True).start()
