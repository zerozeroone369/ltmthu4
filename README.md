# Mạng xã hội Phục vụ Đời sống Sinh viên

**Môn học:** Lập trình mạng (Server – Client) · **Kiến trúc:** Modular MVC (End-to-End)

Hệ thống là **ứng dụng mạng Desktop Server – Client** xây dựng hoàn toàn bằng **Python**: sinh viên và quản trị viên thao tác trực tiếp trên **App Desktop Python (`Tkinter / ttk`)**, giao tiếp qua **HTTP JSON** và kênh **WebSocket (`/ws`)** với **Python Server (`FastAPI + WebSocket`)** triển khai trên **Render Cloud** và lưu trữ dữ liệu trên **PostgreSQL (`18` bảng chuẩn 3NF)**.

> **Lưu ý kiến trúc:** Đây là ứng dụng Desktop Client – Server, **không phải Web App**. Đường dẫn `/` trên Server Render đóng vai trò **Server Monitor** hiển thị trạng thái kết nối Database, số client WebSocket đang trực tuyến và trạng thái các module để phục vụ kiểm thử và nghiệm thu.

---

## 1. Công nghệ sử dụng

| Thành phần | Công nghệ / Thư viện | Vai trò trong hệ thống |
| :--- | :--- | :--- |
| **Ngôn ngữ chính** | **Python 3.11+** | Đồng bộ cả phía Desktop Client lẫn Backend Server |
| **Desktop Client** | **Python `Tkinter` (`ttk`)**, `threading`, `urllib`, `websockets` | Giao diện người dùng trên macOS/Windows ([client_app.py](client_app.py)) |
| **Server & Realtime** | **FastAPI**, **`uvicorn`**, **WebSocket (`/ws`)** | Cung cấp REST API (`/api/m01`–`/api/m10`), tài liệu `/docs` và kênh đẩy tin tức thời ([server.py](server.py)) |
| **Cơ sở dữ liệu** | **PostgreSQL 15/16** (`psycopg[binary]`) | Lưu trữ tập trung `18` bảng chuẩn 3NF với `37` khóa ngoại ([database/](database/)) |
| **Bảo mật & Tệp tin** | `PyJWT`, `passlib[bcrypt]`, `python-multipart`, `python-dotenv` | Xác thực JWT Bearer, băm mật khẩu bcrypt, kiểm soát tải tệp `< 20MB` |
| **Triển khai & Kiểm thử** | **Render Cloud** ([render.yaml](render.yaml)), `pytest`, `httpx` | Deploy tự động từ nhánh `main` và kiểm thử unit/tích hợp |

---

## 2. Kiến trúc tổng thể & Vai trò sử dụng

```text
  [ App Desktop Python Tkinter (client_app.py) ]
          │                          ▲
          │ HTTP JSON + Bearer JWT   │ WebSocket /ws (Chat & Thông báo realtime)
          ▼                          ▼
  [ FastAPI + WebSocket Server (server.py — Render Cloud) ]
          │
          │ psycopg (Connection & Transaction)
          ▼
  [ PostgreSQL 15/16 — 18 Bảng 3NF (database/) ]
```

Hệ thống phục vụ **3 vai trò tác nhân** tương tác xuyên suốt **22 luồng nghiệp vụ**:
1. **Sinh viên:** Đăng ký tài khoản theo lớp (trong cây cộng đồng 5 cấp), đăng nhập/đăng xuất, đổi & khôi phục mật khẩu OTP, cập nhật hồ sơ & chuyển lớp, cài đặt quyền riêng tư/chặn liên lạc, tìm bạn & kết bạn hai chiều, đăng/sửa/xóa/thích/bình luận bài viết, nhắn tin 1–1 & chat nhóm học tập, chia sẻ/tải về/đánh giá tài liệu, hỏi đáp Q&A (upvote & chọn đáp án đúng), xin vào nhóm học, xem tin Campus và gửi báo cáo vi phạm.
2. **Trưởng nhóm học tập:** Khởi tạo nhóm học theo môn, duyệt/từ chối đơn xin gia nhập theo sĩ số tối đa, điều chỉnh sức chứa nhóm và bàn giao quyền trưởng nhóm trước khi rời nhóm.
3. **Quản trị viên (Admin):** Quản lý cây đơn vị Cộng đồng 5 cấp (`Truong → Khoa → Nganh → KhoaHoc → Lop`), đăng & quản lý tin Campus, kiểm duyệt báo cáo vi phạm (`BaoCaoViPham`), quản lý vai trò & trạng thái tài khoản (`NguoiDung`).

---

## 3. Phân công thành viên & Cấu trúc dự án (Modular MVC)

Mỗi thành viên chịu trách nhiệm trọn vẹn **2 Module End-to-End** từ Model PostgreSQL (`Models/`), nghiệp vụ (`Services/`), API FastAPI (`Controllers/`) tới giao diện Desktop Tkinter (`Views/`):

| STT | Thành viên & Vai trò | Module | Thư mục MVC phụ trách | Bảng PostgreSQL sở hữu |
| :-: | :--- | :-: | :--- | :--- |
| 1 | **Nguyễn Ngô Tú Anh** (*Leader*) | `M1`, `M10` | [M01_Auth_TaiKhoan__TuAnh](src/Modules/M01_Auth_TaiKhoan__TuAnh)<br>[M10_QuanTri_KiemDuyet__TuAnh](src/Modules/M10_QuanTri_KiemDuyet__TuAnh) | `NguoiDung`, `BaoCaoViPham` |
| 2 | **Duy** (*Full-stack Module*) | `M2`, `M3` | [M02_CongDong_5Cap__Duy](src/Modules/M02_CongDong_5Cap__Duy)<br>[M03_BaiViet_KetBan__Duy](src/Modules/M03_BaiViet_KetBan__Duy) | `CongDong`, `BaiViet`, `BinhLuan`, `TuongTac`, `KetBan` |
| 3 | **Huy** (*Full-stack Module*) | `M4`, `M5` | [M04_TaiLieu_TepTin__Huy](src/Modules/M04_TaiLieu_TepTin__Huy)<br>[M05_HoiDap_QA__Huy](src/Modules/M05_HoiDap_QA__Huy) | `MonHoc`, `TaiLieu`, `DanhGiaTaiLieu`, `CauHoi`, `CauTraLoi`, `BinhChonCauTraLoi` |
| 4 | **Bảo** (*Full-stack Module*) | `M6`, `M7` | [M06_NhomHoc__Bao](src/Modules/M06_NhomHoc__Bao)<br>[M07_Campus__Bao](src/Modules/M07_Campus__Bao) | `NhomHoc`, `ThanhVienNhom`, `TinTruong` |
| 5 | **Thái** (*Full-stack & UI Lead*) | `M8`, `M9` | [M08_BangTin_RiengTu__Thai](src/Modules/M08_BangTin_RiengTu__Thai)<br>[M09_Chat_ThongBao_Realtime__Thai](src/Modules/M09_Chat_ThongBao_Realtime__Thai) | `TinNhan`, `ThongBao` |

### Cấu trúc thư mục

```text
ltmthu4/
├── README.md
├── THUC_HIEN_DU_AN_MXH_SINH_VIEN.md          # Bản đặc tả thiết kế kỹ thuật chi tiết
├── requirements.txt
├── render.yaml                                # Render Blueprint (Python Web Service + PostgreSQL)
├── .env.example
├── server.py                                  # FastAPI Server, WebSocket /ws & Server Monitor /
├── client_app.py                              # Điểm khởi chạy App Desktop Python Tkinter
├── database/
│   ├── 01_schema_18_tables_postgres.sql       # DDL tạo 18 bảng PostgreSQL, 37 FK, UNIQUE, CHECK, INDEX
│   └── 02_seed_5_cap_truong.sql               # Dữ liệu mẫu cây CongDong 5 cấp & 3 MonHoc cơ bản
└── src/
    ├── Shared/
    │   ├── config/db.py                       # Kết nối PostgreSQL psycopg (get_conn, check_db_health)
    │   └── middlewares/
    │       ├── auth_middleware.py             # Tạo/thu hồi/xác thực JWT & require_admin
    │       └── realtime_helper.py             # ConnectionManager WebSocket (/ws)
    └── Modules/
        ├── M01_Auth_TaiKhoan__TuAnh/          # Controllers, Services, Models, Views (Tkinter), tests
        ├── M02_CongDong_5Cap__Duy/            # Controllers, Services, Models, Views (Tkinter), tests
        ├── M03_BaiViet_KetBan__Duy/           # Controllers, Services, Models, Views (Tkinter), tests
        ├── M04_TaiLieu_TepTin__Huy/           # Controllers, Models, Views (Tkinter)
        ├── M05_HoiDap_QA__Huy/                # Controllers, Models, Views (Tkinter)
        ├── M06_NhomHoc__Bao/                  # Controllers, Models, Views (Tkinter)
        ├── M07_Campus__Bao/                   # Controllers, Models, Views (Tkinter)
        ├── M08_BangTin_RiengTu__Thai/         # Controllers, Models, Views (Tkinter)
        ├── M09_Chat_ThongBao_Realtime__Thai/  # Controllers, Models, Views (Tkinter)
        └── M10_QuanTri_KiemDuyet__TuAnh/      # Controllers, Services, Models, Views (Tkinter), tests
```

---

## 4. Thiết kế Cơ sở dữ liệu (`18` bảng PostgreSQL chuẩn 3NF)

Lược đồ CSDL tinh gọn gồm **`18` bảng**, **`37` khóa ngoại** cùng các ràng buộc `UNIQUE`, `CHECK` và chỉ mục tối ưu truy vấn. Chi tiết DDL và dữ liệu khởi tạo xem tại [database/01_schema_18_tables_postgres.sql](database/01_schema_18_tables_postgres.sql) và [database/02_seed_5_cap_truong.sql](database/02_seed_5_cap_truong.sql).

| # | Bảng | Phân hệ | Vai trò nghiệp vụ |
| :-: | :--- | :--- | :--- |
| 1 | `"CongDong"` | Đào tạo & Cộng đồng | Cây 5 cấp tự tham chiếu `MaCongDongCha` (`Truong → Khoa → Nganh → KhoaHoc → Lop`) |
| 2 | `"NguoiDung"` | Tài khoản & Phân quyền | Tài khoản Sinh viên/Admin, lớp trực thuộc, tùy chọn riêng tư JSON & OTP khôi phục MK |
| 3 | `"KetBan"` | Kết nối bạn bè | Quan hệ bạn bè hai chiều (`ChoDuyet`, `BanBe`, `TuChoi`) và chặn liên lạc (`DaChan`) |
| 4 | `"BaiViet"` | Thảo luận & Bài đăng | Bài đăng theo cộng đồng (`HocTap`, `ChiaSe`...), tệp đính kèm và bộ đếm tương tác |
| 5 | `"BinhLuan"` | Thảo luận & Bài đăng | Bình luận trao đổi dưới từng bài viết |
| 6 | `"TuongTac"` | Thảo luận & Bài đăng | Lượt thích bài viết (`UNIQUE(MaBaiViet, MaNguoiDung)`) |
| 7 | `"TinNhan"` | Nhắn tin Realtime | Tin nhắn trực tiếp 1–1 và tin nhắn trong nhóm học tập (`CHECK` đích nhận hợp lệ) |
| 8 | `"MonHoc"` | Học tập & Q&A | Danh mục môn học theo từng Trường |
| 9 | `"TaiLieu"` | Tài liệu học tập | Thông tin tệp tài liệu, dung lượng, số lượt tải và điểm đánh giá trung bình |
| 10 | `"DanhGiaTaiLieu"` | Tài liệu học tập | Chấm sao `1–5★` và nhận xét chất lượng tài liệu |
| 11 | `"CauHoi"` | Hỏi đáp Q&A | Câu hỏi học thuật gắn môn học và từ khóa chủ đề |
| 12 | `"CauTraLoi"` | Hỏi đáp Q&A | Câu trả lời giải đáp, số lượt upvote và cờ đáp án đúng |
| 13 | `"BinhChonCauTraLoi"` | Hỏi đáp Q&A | Lượt upvote câu trả lời (`UNIQUE(MaCauTraLoi, MaNguoiDung)`) |
| 14 | `"NhomHoc"` | Nhóm học tập | Nhóm học theo môn, trưởng nhóm, sức chứa tối đa và sĩ số hiện tại |
| 15 | `"ThanhVienNhom"` | Nhóm học tập | Đơn xin gia nhập và danh sách thành viên (`ChoDuyet`, `DaThamGia`, `TuChoi`) |
| 16 | `"TinTruong"` | Campus | Thông báo, sự kiện, học bổng, thực tập do Quản trị viên đăng |
| 17 | `"ThongBao"` | Thông báo | Hộp thư thông báo tương tác và kết quả kiểm duyệt |
| 18 | `"BaoCaoViPham"` | Kiểm duyệt Admin | Đơn báo cáo vi phạm từ sinh viên và kết quả xử lý của Quản trị viên |

---

## 5. Tổng quan 10 Module & Tích hợp chéo

### Danh mục Module

- **`M1` — Tài khoản, Hồ sơ & OTP** *(Nguyễn Ngô Tú Anh)*: Đăng ký theo lớp (`MaLop`), đăng nhập/đăng xuất JWT có thu hồi token, xem/cập nhật hồ sơ, chuyển lớp, tùy chỉnh quyền riêng tư, đổi mật khẩu & đặt lại mật khẩu qua OTP 6 số.
  - Endpoints chính (`/api/m01`): `POST /auth/register`, `POST /auth/login`, `POST /auth/logout`, `GET /users/me`, `PUT /users/profile`, `PUT /users/privacy`, `PUT /users/password`, `POST /auth/forgot-otp`, `POST /auth/reset-pw`.
- **`M2` — Cây Cộng đồng 5 Cấp** *(Duy)*: Truy vấn nối tiếp `Truong → Khoa → Nganh → KhoaHoc → Lop`, truy xuất ngược chuỗi 5 cấp từ `MaLop`, dựng cây phân cấp & danh sách nhánh con; trang Admin thêm/sửa/tạm ngưng đơn vị kèm kiểm tra vòng lặp và cấu trúc cấp bậc.
  - Endpoints chính (`/api/m02`): `GET /communities/roots`, `GET /communities/{parent_id}/children`, `GET /communities/chain/{lop_id}`, `GET /communities/tree`, `GET /communities/{community_id}/descendants`, CRUD `/admin/communities`.
- **`M3` — Bài viết, Tương tác & Kết bạn** *(Duy)*: Đăng/sửa/xóa bài viết theo phạm vi cộng đồng (chỉ tác giả được sửa/xóa, tự ẩn bài bị kiểm duyệt hoặc người chặn), bình luận, thích/bỏ thích chống trùng, tìm sinh viên & kết bạn hai chiều kèm thông báo realtime.
  - Endpoints chính (`/api/m03`): CRUD `/posts`, `GET/POST/DELETE /posts/{id}/comments`, `POST /posts/{id}/like`, `GET /friends/search`, `GET /friends`, `POST /friends/request`, `PUT /friends/{id}/respond`, `DELETE /friends/{id}`.
- **`M4` — Tài liệu Học tập & Truyền tệp** *(Huy)*: Quản lý môn học, tải lên/tải về tài liệu (`< 20MB`), thống kê lượt tải và đánh giá `1–5★` trên `MonHoc`, `TaiLieu`, `DanhGiaTaiLieu`.
  - Endpoints (`/api/m04`): `/subjects`, `/documents/upload`, `/documents/search`, `/documents/{id}/download`, `/documents/{id}/rate`.
- **`M5` — Hỏi đáp Học thuật Q&A** *(Huy)*: Đặt câu hỏi theo môn học & thẻ từ khóa, trả lời, upvote chống trùng và chốt đáp án đúng trên `CauHoi`, `CauTraLoi`, `BinhChonCauTraLoi`.
  - Endpoints (`/api/m05`): `/questions`, `/questions/{id}/answers`, `/answers/{id}/upvote`, `/answers/{id}/correct`.
- **`M6` — Nhóm học Tập** *(Bảo)*: Tạo nhóm học, tìm kiếm, xin gia nhập, duyệt thành viên theo sĩ số tối đa, đổi sức chứa và chuyển quyền trưởng nhóm trước khi rời nhóm trên `NhomHoc`, `ThanhVienNhom`.
  - Endpoints (`/api/m06`): `/groups`, `/groups/search`, `/groups/{id}/join`, `/groups/{id}/requests/{uid}`, `/groups/{id}/capacity`, `/groups/{id}/transfer-leave`.
- **`M7` — Tin tức Campus** *(Bảo)*: Xem và lọc thông báo, sự kiện, học bổng theo cộng đồng; Admin đăng, sửa, ẩn tin trên bảng `TinTruong`.
  - Endpoints (`/api/m07`): `GET /campus`, CRUD `/admin/campus`.
- **`M8` — Khung Desktop chính, Bảng tin & Riêng tư** *(Thái)*: Khung điều hướng Tkinter tổng hợp các module trong `client_app.py`, bảng tin tổng hợp theo 5 cấp cộng đồng, quản lý quyền riêng tư và danh sách chặn trên `NguoiDung`, `KetBan`.
  - Endpoints (`/api/m08`): `GET /feed`, `PUT /privacy`, `POST/DELETE /block/{target_id}`.
- **`M9` — Nhắn tin Realtime & Thông báo** *(Thái)*: Kênh WebSocket `/ws` hai chiều cho chat 1–1, chat nhóm học tập và chuông thông báo tức thì trên `TinNhan`, `ThongBao`.
  - Endpoints (`/api/m09` & `/ws`): `GET /chat/history`, `POST /chat/send`, `GET /notifications`, `PUT /notifications/{id}/read`, `WS /ws`.
- **`M10` — Quản trị Hệ thống & Kiểm duyệt** *(Nguyễn Ngô Tú Anh)*: Tìm kiếm, khóa/mở khóa và đổi vai trò tài khoản (bảo vệ không khóa/hạ quyền Admin cuối cùng); tiếp nhận & xử lý báo cáo vi phạm (`BacBo`, `AnNoiDung`, `XoaMem`, `KhoaTaiKhoan`), đồng thời nhúng giao diện quản trị `M02` & `M07`.
  - Endpoints chính (`/api/m10`): `POST /reports`, `GET /admin/users`, `PUT /admin/users/{id}/lock`, `PUT /admin/users/{id}/role`, `GET /admin/reports`, `PUT /admin/reports/{id}`.

### Ma trận điểm nối tích hợp giữa các Module

| Tình huống tích hợp | Module gọi | Module cung cấp | Cơ chế phối hợp |
| :--- | :--- | :--- | :--- |
| Xác thực & phân quyền mọi API | `M2`–`M10` | `M1` ([auth_middleware.py](src/Shared/middlewares/auth_middleware.py)) | `verify_token` & `require_admin` kiểm tra JWT + trạng thái `HoatDong` trong `NguoiDung` |
| Chọn Trường → Lớp khi Đăng ký & Đổi lớp | `M1` | `M2` (`GET /api/m02/communities/...`) | Nạp 5 combobox nối tiếp từ `CongDong` |
| Kiểm tra & đính kèm tệp bài viết | `M3` | `M4` | Ràng buộc loại tệp & dung lượng an toàn trước khi lưu `BaiViet.TepDinhKem` |
| Đẩy thông báo tức thì khi có tương tác | `M3`, `M5`, `M6`, `M7`, `M10` | `M9` ([realtime_helper.py](src/Shared/middlewares/realtime_helper.py)) | Ghi bảng `ThongBao` và đẩy qua `WebSocket /ws` |
| Lọc nội dung riêng tư & quan hệ chặn | `M3`, `M9` | `M8` (`NguoiDung`, `KetBan`) | Ẩn SĐT/Email theo `CaiDatRiengTu` và chặn nội dung/tin nhắn khi `DaChan` |
| Tổng hợp Bảng tin theo cây 5 cấp | `M8` | `M3`, `M4`, `M5`, `M7` | Hợp nhất bài viết, tài liệu, Q&A và tin Campus từ Lớp đến Trường |
| Quản trị đơn vị & Campus chung giao diện | `M2`, `M7` | `M10` (`Module10View`) | Nhúng `Module02View` và `Module07View` vào Admin Dashboard Tkinter |
| Gửi & xử lý báo cáo vi phạm | `M3`, `M4`, `M5` | `M10` (`BaoCaoViPham`) | Cập nhật `TrangThai` nội dung bị vi phạm (`BiAn`/`DaXoa`) & thông báo các bên |

---

## 6. Cài đặt, Chạy thử & Kiểm thử

### Chạy trên máy cá nhân (Local)

```bash
# 1. Tạo môi trường ảo Python & cài thư viện
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# 2. Tạo database PostgreSQL & nạp schema 18 bảng + dữ liệu mẫu
psql -U postgres -c "CREATE DATABASE mxh_sinh_vien;"
psql -U postgres -d mxh_sinh_vien -f database/01_schema_18_tables_postgres.sql
psql -U postgres -d mxh_sinh_vien -f database/02_seed_5_cap_truong.sql

# 3. Cấu hình biến môi trường (.env) từ mẫu .env.example
cp .env.example .env             # Cập nhật DATABASE_URL, JWT_SECRET, SERVER_URL

# 4. Chạy Backend Server (Terminal 1)
uvicorn server:app --host 0.0.0.0 --port 8000 --reload

# 5. Chạy App Desktop Tkinter (Terminal 2)
python3 client_app.py
```

> **Lưu ý trên macOS:** Nếu Python cài qua Homebrew thiếu `_tkinter`, hãy tạo `.venv` bằng Python từ python.org Framework (`/Library/Frameworks/Python.framework/...`) hoặc cài thêm `python-tk` tương ứng với phiên bản Python.

### Chạy kiểm thử tự động (`pytest`)

Các module đã hoàn thiện trên `main` (`M01`, `M02`, `M03`, `M10`) đi kèm bộ kiểm thử API và smoke test giao diện Tkinter (dùng `pytest` và `httpx`):

```bash
pip install pytest httpx
pytest -v src/
```

### Triển khai lên Render Cloud

1. Kết nối repository GitHub với **Render.com** qua **Blueprint** sử dụng file [render.yaml](render.yaml) (tự động tạo Web Service Python và PostgreSQL).
2. Chạy [database/01_schema_18_tables_postgres.sql](database/01_schema_18_tables_postgres.sql) và [database/02_seed_5_cap_truong.sql](database/02_seed_5_cap_truong.sql) lên cơ sở dữ liệu PostgreSQL của Render.
3. Kiểm tra dịch vụ qua các endpoint:
   - `GET /` — Server Monitor hiển thị trạng thái kết nối Database, số client `/ws` và 10 Module MVC.
   - `GET /health` — JSON kiểm tra sức khỏe Server & DB.
   - `GET /docs` — Swagger UI tài liệu API FastAPI.
4. Dán URL Render vào ô **Server Cloud URL** trên `client_app.py` để sử dụng từ các máy trạm.

---

## 7. Quy ước làm việc nhóm (Git Flow)

- Không push trực tiếp lên nhánh `main`; mỗi thành viên phát triển trên nhánh riêng theo module (`feature/...`) trong đúng phạm vi thư mục được phân công.
- Kiểm tra cú pháp, chạy test (`pytest -v src/`) và rà soát `git status` trước khi tạo **Pull Request** vào `main`.
