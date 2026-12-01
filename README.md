# Mạng Xã Hội Sinh Viên — Ứng Dụng Python Client–Server (MVC)

Hệ thống mạng xã hội học thuật và đời sống sinh viên cho môn **Lập trình mạng**, xây dựng theo **kiến trúc Client–Server thuần túy** bằng Python và tổ chức theo mô hình **Modular MVC (Model – View – Controller)** với **10 phân hệ (`M01`–`M10`)**.

> **Lưu ý kiến trúc quan trọng:** **Đây KHÔNG phải là Web App** chạy trên trình duyệt cho người dùng cuối.
> - **Phía người dùng (Client):** Là **ứng dụng Desktop Python (`Tkinter / ttk`)** chạy trực tiếp trên máy tính cá nhân thông qua `client_app.py` (hoặc `Chay_App_Client.bat` trên Windows).
> - **Phía máy chủ (Server):** Là **Python Network Server (`FastAPI + WebSocket`)** chạy tại `server.py`, được triển khai trên **Render** (`https://ltmthu4.onrender.com`). Render chỉ đóng vai trò **máy chủ mạng từ xa** tiếp nhận HTTP REST API (`/api/m01`..`/api/m10`) và kết nối WebSocket (`/ws`) từ Desktop Client, kết nối xuống **PostgreSQL (18 bảng, 37 khóa ngoại)**. Trang `/` trên Render chỉ là **Server Monitor** phục vụ kiểm tra trạng thái server.

---

## 1. Tổng Quan Kiến Trúc Client–Server

```text
┌─────────────────────────────────────────────┐
│        Python Desktop Client (Tkinter)      │
│     client_app.py  /  Chay_App_Client.bat   │
│   10 Tab MVC: Module01View .. Module10View  │
└──────────────────────┬──────────────────────┘
                       │  HTTPS REST (/api/m01..m10)
                       │  WSS WebSocket (/ws)
                       ▼
┌─────────────────────────────────────────────┐
│     Python Network Server (FastAPI + WS)    │
│    server.py (Render: ltmthu4.onrender.com) │
│   Controllers M01..M10 • Auth • Realtime    │
│   Monitor: /  |  Health: /health  | /docs   │
└──────────────────────┬──────────────────────┘
                       │  psycopg (psycopg3)
                       ▼
┌─────────────────────────────────────────────┐
│        PostgreSQL 15/16 (Chuẩn 3NF)         │
│       18 Bảng cốt lõi  •  37 Khóa ngoại     │
│    database/01_schema_18_tables_postgres.sql│
│    database/02_seed_5_cap_truong.sql        │
└─────────────────────────────────────────────┘
```

### Công nghệ sử dụng
- **Ngôn ngữ:** Python 3.11+ (`PYTHON_VERSION: 3.11.9` trên Render).
- **Desktop Client:** `tkinter` / `ttk` + `customtkinter>=5.2.2`, `src/Shared/client_api.py`, `websockets>=13.1`, `python-dotenv>=1.0.1`.
- **Network Server:** `fastapi>=0.115.0`, `uvicorn[standard]>=0.32.0`, `python-multipart>=0.0.12`, `PyJWT>=2.9.0`, `passlib[bcrypt]>=1.7.4`, `websockets>=13.1`.
- **Cơ sở dữ liệu:** PostgreSQL (`psycopg[binary]>=3.2.0`) với **18 bảng** và **37 khóa ngoại (FK)**.
- **Cloud Hosting:** Render (`render.yaml`) tại `https://ltmthu4.onrender.com`.

---

## 2. Phân Chia 10 Module MVC (M01 – M10) & Cơ Sở Dữ Liệu

### Bảng 10 Module MVC
| Mã | Thư mục Module (`src/Modules/...`) | Chức năng chính | Thành viên phụ trách | Bảng SQL sử dụng | API Prefix |
| :-: | :--- | :--- | :--- | :--- | :--- |
| **M01** | `M01_Auth_TaiKhoan__TuAnh` | Đăng ký, đăng nhập JWT, hồ sơ cá nhân, đổi/quên mật khẩu (OTP) | **Nguyễn Ngô Tú Anh** | `NguoiDung` | `/api/m01` |
| **M02** | `M02_CongDong_5Cap__Duy` | Cây cộng đồng 5 cấp (`Trường → Khoa → Ngành → Khóa → Lớp`) | **Duy** | `CongDong` | `/api/m02` |
| **M03** | `M03_BaiViet_KetBan__Duy` | Bài viết cộng đồng, bình luận, lượt thích, kết bạn & chặn | **Duy** | `BaiViet`, `BinhLuan`, `TuongTac`, `KetBan` | `/api/m03` |
| **M04** | `M04_TaiLieu_TepTin__Huy` | Quản lý môn học, upload/download tài liệu học tập, đánh giá 1–5 sao | **Huy** | `MonHoc`, `TaiLieu`, `DanhGiaTaiLieu` | `/api/m04` |
| **M05** | `M05_HoiDap_QA__Huy` | Diễn đàn hỏi đáp học thuật (Q&A), trả lời, upvote, chốt đáp án đúng | **Huy** | `CauHoi`, `CauTraLoi`, `BinhChonCauTraLoi` | `/api/m05` |
| **M06** | `M06_NhomHoc__Bao` | Nhóm học tập theo môn, xin gia nhập, trưởng nhóm duyệt thành viên | **Bảo** | `NhomHoc`, `ThanhVienNhom` | `/api/m06` |
| **M07** | `M07_Campus__Bao` | Tin tức Campus (sự kiện, học bổng, CLB, thực tập) | **Bảo** | `TinTruong` | `/api/m07` |
| **M08** | `M08_BangTin_RiengTu__Thai` | Khung Tkinter chung, bảng tin tổng hợp & cài đặt quyền riêng tư | **Thái** | `NguoiDung`, `KetBan` *(đọc tổng hợp từ `BaiViet`, `CongDong`, `NhomHoc`, `TinTruong`)* | `/api/m08` |
| **M09** | `M09_Chat_ThongBao_Realtime__Thai` | Nhắn tin 1-1 / nhóm học và thông báo realtime qua WebSocket `/ws` | **Thái** | `TinNhan`, `ThongBao` | `/api/m09`, `/ws` |
| **M10** | `M10_QuanTri_KiemDuyet__TuAnh` | Quản trị hệ thống, khóa/mở tài khoản, xử lý báo cáo vi phạm | **Nguyễn Ngô Tú Anh** | `BaoCaoViPham`, `NguoiDung` | `/api/m10` |

### Lược đồ PostgreSQL (18 Bảng, 37 Khóa Ngoại)
Định nghĩa đầy đủ trong [`database/01_schema_18_tables_postgres.sql`](database/01_schema_18_tables_postgres.sql) gồm **18 bảng** và **37 ràng buộc `FOREIGN KEY`**:
1. `CongDong` — Cây cộng đồng 5 cấp (`Truong`, `Khoa`, `Nganh`, `KhoaHoc`, `Lop`)
2. `NguoiDung` — Tài khoản `SinhVien` / `QuanTriVien`, mã lớp, OTP, cài đặt riêng tư
3. `KetBan` — Quan hệ bạn bè (`ChoDuyet`, kết bạn, chặn)
4. `BaiViet` — Bài đăng trên cộng đồng
5. `BinhLuan` — Bình luận dưới bài viết
6. `TuongTac` — Lượt thích (`UNIQUE` theo bài viết + người dùng)
7. `TinNhan` — Tin nhắn trực tiếp 1-1 hoặc chat nhóm học
8. `MonHoc` — Danh mục môn học theo trường
9. `TaiLieu` — Tài liệu học tập chia sẻ theo môn & cộng đồng
10. `DanhGiaTaiLieu` — Đánh giá 1–5 sao và nhận xét tài liệu
11. `CauHoi` — Câu hỏi học thuật theo môn & cộng đồng
12. `CauTraLoi` — Câu trả lời cho câu hỏi Q&A
13. `BinhChonCauTraLoi` — Lượt upvote câu trả lời (`UNIQUE` chống vote trùng)
14. `NhomHoc` — Nhóm học tập theo môn học & sĩ số tối đa
15. `ThanhVienNhom` — Thành viên và đơn xin vào nhóm học
16. `TinTruong` — Tin tức Campus từ Quản trị viên
17. `ThongBao` — Thông báo tương tác & hệ thống gửi tới người dùng
18. `BaoCaoViPham` — Báo cáo vi phạm và quyết định kiểm duyệt của Admin

Script [`database/02_seed_5_cap_truong.sql`](database/02_seed_5_cap_truong.sql) khởi tạo sẵn cây cộng đồng 5 cấp mẫu (`CNTT-DEMO → CNTT → MMT → K2022 → D22CQCN01`) và 3 môn học (`LTM01`, `CSDL01`, `CTDL01`).

---

## 3. Cấu Trúc Thư Mục Dự Án

```text
.
├── server.py                              # Entrypoint Python Network Server (FastAPI + WebSocket)
├── client_app.py                          # Entrypoint Python Desktop Client (Tkinter, 10 tab M01–M10)
├── Chay_App_Client.bat                    # Script Windows khởi chạy nhanh Desktop Client
├── render.yaml                            # Cấu hình Render Web Service + PostgreSQL Database
├── requirements.txt                       # Thư viện Python cho Server & Client
├── .env.example                           # Mẫu biến môi trường (.env)
├── README.md                              # Tài liệu dự án
├── THUC_HIEN_DU_AN_MXH_SINH_VIEN.md       # Bản thiết kế & lộ trình thực hiện dự án
├── database/
│   ├── 01_schema_18_tables_postgres.sql   # DDL PostgreSQL: 18 bảng, 37 FK, UNIQUE/CHECK, Indexes
│   └── 02_seed_5_cap_truong.sql           # Seed cây cộng đồng 5 cấp & 3 môn học mẫu
└── src/
    ├── __init__.py
    ├── Shared/                            # Thành phần dùng chung giữa Client & Server
    │   ├── client_api.py                  # HTTP JSON helper cho Desktop Client
    │   ├── config/
    │   │   └── db.py                      # Kết nối PostgreSQL (psycopg) & check_db_health()
    │   └── middlewares/
    │       ├── auth_middleware.py         # Tạo/xác thực JWT & phân quyền VaiTro
    │       └── realtime_helper.py         # ConnectionManager quản lý WebSocket /ws
    └── Modules/                           # 10 Module MVC độc lập theo thành viên
        ├── M01_Auth_TaiKhoan__TuAnh/      # Controllers/, Models/, Services/, Views/, tests/
        ├── M02_CongDong_5Cap__Duy/        # Controllers/, Models/, Services/, Views/, tests/
        ├── M03_BaiViet_KetBan__Duy/       # Controllers/, Models/, Services/, Views/, tests/
        ├── M04_TaiLieu_TepTin__Huy/       # Controllers/, Models/, Services/, Views/, tests/
        ├── M05_HoiDap_QA__Huy/            # Controllers/, Models/, Services/, Views/, tests/
        ├── M06_NhomHoc__Bao/              # Controllers/, Models/, Services/, Views/, tests/
        ├── M07_Campus__Bao/               # Controllers/, Models/, Services/, Views/, tests/
        ├── M08_BangTin_RiengTu__Thai/     # Controllers/, Models/, Views/, tests/
        ├── M09_Chat_ThongBao_Realtime__Thai/ # Controllers/, Models/, Views/, tests/
        └── M10_QuanTri_KiemDuyet__TuAnh/  # Controllers/, Models/, Services/, Views/, tests/
```

---

## 4. Hướng Dẫn Cài Đặt & Chạy Local

### Bước 1: Tạo môi trường ảo Python 3.11+ & cài thư viện
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```
*(Trên Linux/macOS: `source .venv/bin/activate` rồi `pip install -r requirements.txt`.)*

### Bước 2: Cấu hình biến môi trường `.env`
Sao chép `.env.example` thành `.env` và cập nhật thông số phù hợp:
```env
PORT=8000
SERVER_URL=https://ltmthu4.onrender.com
DATABASE_URL=postgresql://postgres:password@localhost:5432/mxh_sinh_vien
JWT_SECRET=doi-chuoi-bi-mat-tai-day
UPLOAD_DIR=./uploads
```
- Khi chạy **Desktop Client nối lên Render Cloud**, giữ `SERVER_URL=https://ltmthu4.onrender.com` (hoặc nhập trực tiếp URL vào thanh `Server Cloud URL` trên giao diện).
- Khi chạy **Server & Client ở máy local**, trỏ `DATABASE_URL` về PostgreSQL local (hoặc PostgreSQL Render) và đổi `SERVER_URL=http://127.0.0.1:8000`.

### Bước 3: Khởi tạo 18 bảng PostgreSQL & Seed dữ liệu 5 cấp
Chạy lần lượt 2 script SQL vào PostgreSQL (local hoặc Render PostgreSQL):
```bash
psql "$DATABASE_URL" -f database/01_schema_18_tables_postgres.sql
psql "$DATABASE_URL" -f database/02_seed_5_cap_truong.sql
```

### Bước 4: Khởi chạy Python Server (Local)
```powershell
.\.venv\Scripts\python.exe -m uvicorn server:app --host 0.0.0.0 --port 8000 --reload
```
Các endpoint kiểm tra nhanh khi Server đang chạy:
- `GET /` — Trang Server Monitor (hiển thị trạng thái DB, số WebSocket online và thẻ 10 module)
- `GET /health` — JSON kiểm tra sức khỏe Server & số bảng PostgreSQL
- `GET /docs` — Swagger UI tài liệu REST API `/api/m01`..`/api/m10`
- `WS /ws` — Kênh WebSocket hai chiều (yêu cầu JWT qua header `Authorization: Bearer <token>` hoặc query `?token=<token>`)

### Bước 5: Khởi chạy Python Desktop Client (Tkinter)
- **Cách 1 (Windows — khuyến nghị):** Nhấp đúp hoặc chạy `Chay_App_Client.bat` để mở Desktop Client (tự ưu tiên `.venv\Scripts\python.exe` và kết nối tới `https://ltmthu4.onrender.com` hoặc `SERVER_URL` trong `.env`).
- **Cách 2 (Dòng lệnh):**
  ```powershell
  .\.venv\Scripts\python.exe client_app.py
  ```
- Trên màn hình đăng nhập, chọn cổng **Sinh viên** hoặc **Quản trị viên** (có thể bấm **Cấu hình máy chủ** để chuyển giữa `https://ltmthu4.onrender.com` và `http://127.0.0.1:8000` hoặc bấm **Kiểm tra cập nhật** để nhận bản mới nhất).

### Tự động cập nhật ngay trong App (In-App Auto-Updater)
- Khi mở `client_app.py`, ứng dụng tự động kiểm tra bản cập nhật mới từ GitHub nhánh `main` (và endpoint `GET /api/version` của Server).
- Khi có bản mới, ứng dụng hiện nút **`Cập nhật ngay`** (ở màn hình đăng nhập) hoặc **`↑ Cập nhật mới`** (trên thanh Topbar):
  - Máy cài qua `git clone`: tự chạy `git pull --ff-only origin main` an toàn (không ghi đè thay đổi cục bộ chưa commit).
  - Máy tải qua **Download ZIP**: tự tải gói mới từ GitHub và cập nhật mã nguồn (giữ nguyên `.env`, `.venv`, `uploads/`).
  - Tự cài bổ sung thư viện khi `requirements.txt` thay đổi và tự khởi động lại app.

### Tài khoản Quản trị viên (Admin) kiểm thử mặc định
Khi khởi chạy `server.py` (trên Render hoặc local có `DATABASE_URL`) hoặc chạy script `database/02_seed_5_cap_truong.sql`, hệ thống tự động đảm bảo tồn tại tài khoản quản trị mặc định (nếu email chưa có trong DB):
- **Email:** `admin@studentlife.edu.vn`
- **Mật khẩu:** `Admin@123`
- **Vai trò:** `QuanTriVien` *(đăng nhập tại cổng **Quản trị viên** trên màn hình đăng nhập)*
- *(Có thể tùy chỉnh bằng các biến môi trường `BOOTSTRAP_ADMIN_EMAIL`, `BOOTSTRAP_ADMIN_PASSWORD`, `BOOTSTRAP_ADMIN_NAME` hoặc tắt tự tạo bằng `BOOTSTRAP_ADMIN_DISABLED=1`.)*

---

## 5. Triển Khai Trên Render (`render.yaml`)

Server được cấu hình triển khai tự động qua Blueprint [`render.yaml`](render.yaml):
- **Web Service:** `mxh-sinh-vien-ltm` (`runtime: python`, `plan: free`, `PYTHON_VERSION: 3.11.9`, `ENV_MODE: production`)
  - **Build Command:** `pip install -r requirements.txt`
  - **Start Command:** `uvicorn server:app --host 0.0.0.0 --port $PORT`
  - **Health Check Path:** `/health`
  - **Biến môi trường tự động:** `JWT_SECRET` (`generateValue: true`), `DATABASE_URL` (liên kết từ database `mxh-sinh-vien-db`).
- **PostgreSQL Database:** `mxh-sinh-vien-db` (`databaseName: mxh_sinh_vien`, `user: mxh_admin`, `plan: free`).
- **URL Server Cloud:** `https://ltmthu4.onrender.com`
  - Monitor: `https://ltmthu4.onrender.com/`
  - Health JSON: `https://ltmthu4.onrender.com/health`
  - API Docs: `https://ltmthu4.onrender.com/docs`

> **Lưu ý khi deploy mới lên Render:** `render.yaml` không tự chạy file SQL khi khởi động. Sau khi database `mxh-sinh-vien-db` được tạo, cần chạy `database/01_schema_18_tables_postgres.sql` và `database/02_seed_5_cap_truong.sql` vào `DATABASE_URL` của Render để tạo đủ 18 bảng và cây cộng đồng 5 cấp.

---

## 6. Kiểm Thử Tự Động (`pytest`)

Các bộ kiểm thử của 10 module nằm trong `src/Modules/M01..M10/tests/`. Chạy toàn bộ test suite bằng lệnh:

```powershell
.\.venv\Scripts\python.exe -m pytest src/Modules
```

*(Đảm bảo môi trường `.venv` đã cài đầy đủ `pytest`, `httpx` và các gói trong `requirements.txt` trước khi chạy.)*
