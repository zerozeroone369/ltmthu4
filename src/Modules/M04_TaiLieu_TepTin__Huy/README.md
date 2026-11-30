# M4 — Tài liệu Học tập & Truyền tệp

- **Thành viên sở hữu (End-to-End):** **Hoàng Gia Huy** (*Full-stack Module*)
- **Thư mục MVC:** `src/Modules/M04_TaiLieu_TepTin__Huy`
- **Ngôn ngữ & Công nghệ:** Python 3 (FastAPI Controller + PostgreSQL `psycopg` Model + Tkinter Desktop View)
- **Bảng PostgreSQL (trong 18 bảng tinh gọn):** `MonHoc`, `TaiLieu`, `DanhGiaTaiLieu` (liên kết `NguoiDung`, `CongDong`)

---

## 1. Danh sách Endpoints REST API

| Phương thức | Đường dẫn | Quyền hạn | Mô tả chức năng |
|---|---|---|---|
| `GET` | `/api/m04/status` | Công khai | Kiểm tra tình trạng kết nối DB & thông tin module M04 |
| `GET` | `/api/m04/subjects` | Công khai | Danh mục các môn học đang mở kèm bộ lọc tìm kiếm |
| `POST` | `/api/m04/subjects` | SinhVien / Admin | Thêm môn học mới phục vụ chia sẻ tài liệu |
| `POST` | `/api/m04/documents/upload` | SinhVien (JWT) | Tải lên tài liệu học tập (`multipart/form-data`, `<= 20 MB`) |
| `GET` | `/api/m04/documents/search` | Công khai | Tìm kiếm & lọc tài liệu theo môn học, cộng đồng, từ khóa |
| `GET` | `/api/m04/documents/{id}` | Công khai | Xem chi tiết tài liệu kèm danh sách nhận xét & điểm trung bình |
| `GET` | `/api/m04/documents/{id}/download` | Công khai | Tải tệp về máy tính và tự động tăng số lượt tải `SoLuotTai` |
| `POST` | `/api/m04/documents/{id}/rate` | SinhVien (JWT) | Đánh giá sao (1–5★), chống đánh giá trùng lặp (`UNIQUE`) |

---

## 2. Đáp ứng Yêu cầu & Test Cases trong Báo cáo Đồ án

- **FR-04 (Tài liệu học tập):** Cho phép sinh viên tìm kiếm theo môn học, tải lên đề thi/slide bài giảng, tải về máy tính và chấm điểm sao kèm nhận xét chất lượng.
- **NFR-05 (Kiểm duyệt định dạng & dung lượng):**
  - **TC-12 (Upload PDF dưới 20 MB):** Hỗ trợ tệp định dạng PDF/DOCX dung lượng nhỏ hơn 20 MB, lưu trữ an toàn và nạp bản ghi vào CSDL.
  - **TC-13 (Upload tệp sai định dạng hoặc quá 20 MB):** Từ chối ngay tại máy chủ (`HTTP 400 Bad Request`), không ghi tệp rác vào ổ đĩa hay CSDL.
- **TC-14 (Đánh giá tài liệu hai lần):** Chặn đánh giá lặp lại dựa trên ràng buộc `PRIMARY KEY (MaTaiLieu, MaNguoiDung)`, tự động tính lại điểm trung bình chuẩn xác `DiemDanhGiaTB`.

---

## 3. Kiến trúc Modular MVC

1. **Model (`Models/m04_model.py`):**
   - Truy vấn trực tiếp PostgreSQL qua `psycopg` chuẩn 3NF.
   - Quản lý 3 bảng: `MonHoc`, `TaiLieu` (lưu `TenTep`, `DuongDanTep`, `KichThuocByte`, `SoLuotTai`, `DiemDanhGiaTB`), `DanhGiaTaiLieu`.
2. **Service (`Services/m04_service.py`):**
   - Xử lý kiểm tra định dạng và kích thước tệp tin trước khi lưu.
   - Quản lý thư mục lưu trữ `uploads/documents/`.
   - Tính toán điểm trung bình đánh giá theo công thức chuẩn.
3. **Controller (`Controllers/m04_controller.py`):**
   - Định tuyến REST API FastAPI trả về JSON Response chuẩn.
   - Xác thực JWT thông qua `verify_token` từ `src/Shared/middlewares/auth_middleware.py`.
   - Truyền tải tệp tin nguyên vẹn bằng `FileResponse`.
4. **View Desktop (`Views/m04_view.py`):**
   - Giao diện Python Desktop thuần túy bằng `Tkinter` / `ttk`.
   - Bảng hiển thị Treeview hỗ trợ sắp xếp và hiển thị sao trực quan.
   - Xử lý mạng bất đồng bộ qua luồng nền `threading.Thread` để tránh treo giật giao diện.
