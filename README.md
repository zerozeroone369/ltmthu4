# StudentLife — Mạng Xã Hội Phục Vụ Đời Sống Sinh Viên (DAU)

**StudentLife** là ứng dụng mạng xã hội học thuật và đời sống sinh viên dành cho sinh viên **Trường Đại học Kiến trúc Đà Nẵng (DAU)**, được xây dựng theo **mô hình Client-Server thuần túy** (Python Desktop Application giao tiếp qua mạng với Backend Server, **không** dùng Web App chạy trình duyệt) và tuân thủ nghiêm ngặt **kiến trúc MVC (Model – View – Controller)**.

---

## 1. Tổng Quan Kiến Trúc & Công Nghệ

### Kiến trúc Client-Server & MVC
- **Backend Server (`server/`)**:
  - **Model (`server/app/models/`)**: 24 bảng **PostgreSQL** ánh xạ bằng SQLAlchemy 2.0 ORM, chia thành 6 nhóm tệp (`academic_model.py`, `user_model.py`, `post_model.py`, `doc_qa_model.py`, `group_campus.py`, `feed_notif.py`).
  - **Controller (`server/app/controllers/`)**: Xử lý nghiệp vụ M1–M10, xác thực JWT, kiểm soát phân quyền 5 cấp cộng đồng (`Trường → Khoa → Ngành → Khóa → Lớp`), kiểm duyệt tải tệp `<= 20 MB`, khóa bi quan `FOR UPDATE` khi duyệt thành viên nhóm học, và cơ chế **Socket.IO Realtime**.
  - **View (`server/app/views/`)**: Định tuyến REST API trả về JSON Response bằng **FastAPI**, gộp chung cổng với **Socket.IO ASGIApp**.
- **Desktop Client (`client/`)**:
  - **Model (`client/models/`)**: `session_state.py` quản lý JWT token, thông tin người dùng hiện tại và địa chỉ Server (Local hoặc Cloud).
  - **Controller (`client/controllers/`)**: `api_client.py` (wrapper `requests` tự động gắn `Authorization: Bearer <token>`, bắt lỗi mất mạng / Timeout / HTTP 401/403/400/500 không crash ứng dụng) và `socket_client.py` (luồng nền `threading` nhận sự kiện `new_notification` và đẩy về giao diện an toàn qua `after()`).
  - **View (`client/views/`)**: Giao diện Desktop **CustomTkinter** hiện đại gồm màn hình Đăng nhập/Đăng ký 5 cấp nối tiếp (`login_view.py`), cửa sổ chính có Sidebar điều hướng, Chuông thông báo + Popup Toast realtime (`main_window.py`) và đầy đủ các màn hình nghiệp vụ (`feed_view.py`, `post_view.py`, `doc_qa_view.py`, `group_campus_view.py`, `profile_view.py`, `admin_view.py`).

### 10 Phân Hệ Chức Năng (M1 – M10)
| Mã | Phân hệ | Mô tả chính |
|---|---|---|
| **M1** | Xác thực & Hồ sơ | Đăng ký 5 cấp, Đăng nhập JWT, kiểm tra trạng thái `Locked`, cập nhật hồ sơ, đổi mật khẩu |
| **M2** | Cộng đồng 5 cấp | Truy ngược `class_id` lấy đúng 5 cấp `Trường → Khoa → Ngành → Khóa → Lớp`, danh sách môn học |
| **M3** | Bài viết & Tương tác | Đăng/sửa/xóa bài theo phạm vi, bình luận, reaction (ràng buộc `UNIQUE`), báo cáo vi phạm |
| **M4** | Kho Tài liệu | Upload PDF/DOCX `<= 20 MB` (`multipart/form-data`), tìm kiếm, tải về đếm lượt, đánh giá 1–5 sao |
| **M5** | Hỏi đáp Học thuật | Đặt câu hỏi theo môn, trả lời, upvote (chống trùng `UNIQUE`), chủ câu hỏi/Admin chốt đáp án đúng |
| **M6** | Nhóm học tập | Tạo nhóm, gửi đơn xin tham gia (`Pending`), Leader duyệt đơn kiểm tra sĩ số tối đa, rời/xóa thành viên |
| **M7** | Tin tức Campus | Xem sự kiện/học bổng/việc làm/CLB; Admin đăng/sửa/xóa tin và phát thông báo hàng loạt |
| **M8** | Bảng tin thông minh | Tổng hợp 4 nguồn nội dung, lọc 4 nhóm sở thích, xếp hạng ưu tiên `Lớp (4) > Khóa (3) > Ngành (2.5) > Khoa (2) > Trường (1)` |
| **M9** | Thông báo Realtime | Handshake Socket.IO kèm JWT, ánh xạ `user_id ↔ socket_ids`, lưu DB trước khi push `new_notification` |
| **M10** | Quản trị hệ thống | Dashboard thống kê, Khóa/Mở khóa user, Xử lý báo cáo (Keep/Hide/Delete), CRUD Danh mục đào tạo, Nhật ký `AdminLogs` |

---

## 2. Cấu Trúc Thư Mục Dự Án

```text
L-p-tr-nh-m-ng-/
├── README.md
├── render.yaml                         # Cấu hình Deploy Server lên Render Web Service
├── build_exe.bat                       # Script PyInstaller đóng gói Desktop Client thành StudentLife.exe
├── docs/
│   ├── SLIDE_THUYET_TRINH.md           # Dàn ý 12 Slide bảo vệ đồ án
│   └── CAU_HOI_PHAN_BIEN.md            # Bộ 15 câu hỏi vấn đáp & gợi ý trả lời
├── server/
│   ├── .env.example
│   ├── requirements.txt
│   ├── main.py                         # Khởi chạy FastAPI + Socket.IO ASGIApp
│   ├── seed.py                         # Khởi tạo 24 bảng & dữ liệu mẫu
│   ├── tests/
│   │   └── test_all_cases.py           # Bộ kiểm thử tự động 25 Test Case (TC-01 -> TC-25)
│   └── app/
│       ├── config.py
│       ├── database.py
│       ├── models/                     # 24 bảng PostgreSQL
│       ├── controllers/                # Xử lý nghiệp vụ M1 - M10 & Socket.IO
│       └── views/                      # Định tuyến REST API JSON
└── client/
    ├── requirements.txt
    ├── config_client.py                # Chuyển đổi nhanh Server Local / Render Cloud
    ├── main_client.py                  # Điểm khởi chạy ứng dụng Desktop
    ├── models/
    │   └── session_state.py
    ├── controllers/
    │   ├── api_client.py
    │   ├── socket_client.py
    │   ├── post_client_ctrl.py
    │   ├── doc_qa_client_ctrl.py
    │   ├── group_campus_client_ctrl.py
    │   └── feed_admin_client_ctrl.py
    └── views/
        ├── ui_theme.py
        ├── login_view.py
        ├── main_window.py
        ├── feed_view.py
        ├── post_view.py
        ├── doc_qa_view.py
        ├── group_campus_view.py
        ├── profile_view.py
        └── admin_view.py
```

---

## 3. Hướng Dẫn Cài Đặt & Vận Hành

### Bước 1: Clone mã nguồn và tạo môi trường ảo Python 3.11+
```bash
git clone https://github.com/zerozeroone369/L-p-tr-nh-m-ng-.git
cd L-p-tr-nh-m-ng-
python -m venv .venv
```

Kích hoạt môi trường ảo:
- **Windows (PowerShell)**: `.\.venv\Scripts\Activate.ps1`
- **Windows (CMD)**: `.venv\Scripts\activate.bat`
- **Linux/macOS**: `source .venv/bin/activate`

Cài đặt thư viện cho Server và Client:
```bash
pip install -r server/requirements.txt
pip install -r client/requirements.txt
```

### Bước 2: Cấu hình PostgreSQL & Biến môi trường `.env`
Tạo tệp `server/.env` từ mẫu `server/.env.example`:
```bash
cp server/.env.example server/.env
```
Chỉnh sửa `server/.env` với chuỗi kết nối **PostgreSQL Cloud** (Neon.tech / Render PostgreSQL) hoặc PostgreSQL local:
```env
DATABASE_URL=postgresql://user:password@host:5432/studentlife?sslmode=require
JWT_SECRET=mot-chuoi-bi-mat-manh-it-nhat-32-ky-tu
ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=1440
CORS_ORIGINS=*
```

### Bước 3: Khởi tạo 24 bảng CSDL & Dữ liệu mẫu (`seed.py`)
```bash
cd server
python seed.py
```
Script sẽ tạo toàn bộ 24 bảng trong PostgreSQL và nạp sẵn Trường **Đại học Kiến trúc Đà Nẵng**, Khoa **Công nghệ thông tin**, Ngành **Công nghệ thông tin**, **Khóa 2023**, Lớp **23CT1**, **23CT2**, 3 môn học và các tài khoản mẫu.

### Bước 4: Khởi chạy Server (FastAPI + Socket.IO)
```bash
cd server
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```
Kiểm tra trạng thái Server bằng trình duyệt hoặc `curl http://127.0.0.1:8000/health` (trả về `{"status": "ok", ...}`).

### Bước 5: Chạy bộ kiểm thử tự động 25 Test Case (`pytest`)
Mở terminal mới (đảm bảo `server/.env` đã trỏ tới PostgreSQL hợp lệ):
```bash
pytest server/tests/test_all_cases.py -v -s
```
Script tự động kiểm thử từ `TC-01` đến `TC-25` và in bảng tổng kết `Mã TC | Tên tình huống | Trạng thái Đạt/Lỗi`.

### Bước 6: Chạy ứng dụng Desktop Client (hoặc đóng gói `.exe`)
Chạy trực tiếp bằng Python:
```bash
python client/main_client.py
```
Hoặc trên Windows, chạy `build_exe.bat` để đóng gói thành tệp thực thi độc lập `dist/StudentLife.exe`. Trên màn hình Đăng nhập có sẵn thanh chọn Server (**Local `http://127.0.0.1:8000`** hoặc **Cloud Render**).

---

## 4. Tài Khoản Demo Mặc Định (Sau khi chạy `seed.py`)

| Vai trò | Email đăng nhập | Mật khẩu | Mã SV | Lớp / Phạm vi | Mục đích kiểm thử |
|---|---|---|---|---|---|
| **Admin** | `admin@dau.edu.vn` | `Admin@123` | `ADMIN001` | Quản trị toàn hệ thống | Đăng tin Campus, khóa/mở tài khoản, xử lý báo cáo, CRUD đào tạo |
| **Student 1** | `sv01@dau.edu.vn` | `123456` | `2351220001` | Lớp `23CT1` (Khóa 2023, CNTT) | Đăng bài lớp `23CT1`, tạo nhóm học, upload tài liệu, đặt câu hỏi |
| **Student 2** | `sv02@dau.edu.vn` | `123456` | `2351220002` | Lớp `23CT2` (Khóa 2023, CNTT) | Kiểm thử cô lập phạm vi lớp (không xem/sửa được bài lớp `23CT1`), tương tác chung cấp Khóa/Khoa/Trường |
