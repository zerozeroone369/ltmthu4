# StudentLife — Ứng dụng Mạng Xã Hội Sinh Viên (Standalone TCP Client–Server)

Đồ án học phần **Lập trình Mạng (Chương 04: TCP)** xây dựng ứng dụng **Client–Server độc lập (Standalone)** bằng **Python 3** sử dụng trực tiếp **TCP Socket (`AF_INET, SOCK_STREAM`)** và **PostgreSQL (18 bảng cốt lõi)**.

> **Nguyên tắc kiến trúc bắt buộc:**
> - **100% Standalone TCP Client–Server:** Giao tiếp giữa Máy khách (`client_app.py`) và Máy chủ (`server_app.py` / `server.py`) đi hoàn toàn qua **TCP Socket (`AF_INET, SOCK_STREAM`)** với 2 loại khung gói tin: **Gói chuỗi (`KIND_STR = b'S'`)** và **Gói tệp tin nhị phân (`KIND_FILE = b'F'`)**.
> - **Tuyệt đối KHÔNG sử dụng giao thức Web:** Không dùng HTTP, HTTPS, REST API, WebSocket, FastAPI, Uvicorn hay Microservice.
> - **Phục vụ đa Client:** Máy chủ tạo `ServerSocket` (`socket` → `bind` → `listen` → `accept`), hỗ trợ 2 chế độ **Song song đa luồng (`RequestProcessing(Thread)` — mặc định)** và **Tuần tự** để đối chiếu trực tiếp khi báo cáo.

---

## 1. Sơ đồ kiến trúc Standalone TCP

```text
┌─────────────────────────────┐      TCP Socket (AF_INET, SOCK_STREAM)       ┌──────────────────────────────────────┐
│   Desktop Client #1..#N     │  ═══ Gói chuỗi ('S') / Gói tệp ('F')    ═══► │   StudentLife Standalone TCP Server  │
│   client_app.py (Tkinter)   │  ◄══ Phản hồi [RES] / Sự kiện [EVENT]   ═══  │   server_app.py / server.py          │
│   Kết nối bằng IP:Port      │                                              │   • IP LAN + Bind IP: 0.0.0.0:9000   │
│   (vd: 127.0.0.1:9000)      │                                              │   • accept() → RequestProcessing     │
└─────────────────────────────┘                                              │   • 10 Mô đun MVC (M01–M10)          │
                                                                             └──────────────────┬───────────────────┘
                                                                                                │ PostgreSQL Wire Protocol
                                                                                                │ (TCP cổng 5432)
                                                                                                ▼
                                                                             ┌──────────────────────────────────────┐
                                                                             │      PostgreSQL (18 bảng cốt lõi)    │
                                                                             └──────────────────────────────────────┘
```

---

## 2. Công nghệ & Thư viện (`requirements.txt`)

- **Tầng mạng:** Thư viện chuẩn Python `socket` (`AF_INET, SOCK_STREAM`), `struct`, `threading`, `json`.
- **Cơ sở dữ liệu:** `psycopg[binary]` (kết nối PostgreSQL trực tiếp qua TCP cổng `5432`, hỗ trợ cả PostgreSQL nội bộ và Render External PostgreSQL URL SSL).
- **Bảo mật phiên:** `passlib[bcrypt]`, `bcrypt`, `PyJWT` (băm mật khẩu và xác thực phiên trên gói lệnh TCP).
- **Giao diện Desktop (Client & Server Console):** `tkinter` / `ttk` + `customtkinter`.
- **Kiểm thử:** `pytest` chạy trực tiếp trên `StudentLifeTCPServer` + `TCPClient` thật.

---

## 3. Phân công 10 Mô đun MVC (`M01`–`M10`)

| Mô đun | Thư mục | Chức năng chính | Phụ trách | Bảng PostgreSQL |
| :---: | :--- | :--- | :--- | :--- |
| **M01** | `M01_Auth_TaiKhoan__TuAnh` | Đăng ký 5 cấp, đăng nhập, hồ sơ, đổi mật khẩu, quên mật khẩu OTP | Nguyễn Ngô Tú Anh | `NguoiDung` |
| **M02** | `M02_CongDong_5Cap__Duy` | Cây Cộng đồng 5 cấp (`Trường → Khoa → Ngành → Khóa → Lớp`) | Duy | `CongDong` |
| **M03** | `M03_BaiViet_KetBan__Duy` | Đăng/sửa/xóa bài viết chính chủ, Thích, Bình luận, Kết bạn | Duy | `BaiViet`, `BinhLuan`, `TuongTac`, `KetBan` |
| **M04** | `M04_TaiLieu_TepTin__Huy` | Kho tài liệu học tập, truyền tệp nhị phân TCP (`≤ 20 MB`), chấm 1–5 sao | Huy | `MonHoc`, `TaiLieu`, `DanhGiaTaiLieu` |
| **M05** | `M05_HoiDap_QA__Huy` | Hỏi đáp học thuật (Q&A), Upvote, chốt Đáp án đúng | Huy | `CauHoi`, `CauTraLoi`, `BinhChonCauTraLoi` |
| **M06** | `M06_NhomHoc__Bao` | Tạo/tìm/tham gia/duyệt đơn/bàn giao/giải tán Nhóm học tập | Bảo | `NhomHoc`, `ThanhVienNhom` |
| **M07** | `M07_Campus__Bao` | Tin tức, Học bổng, Sự kiện Campus & ủy quyền chuyên mục | Bảo | `TinTruong` |
| **M08** | `M08_BangTin_RiengTu__Thai` | Bảng tin tổng hợp, Bài viết của tôi, Quyền riêng tư & Chặn người dùng | Thái | `NguoiDung`, `KetBan` |
| **M09** | `M09_Chat_ThongBao_Realtime__Thai` | Chat 1–1 & nhóm, Typing, Online Presence, Thông báo đẩy TCP (`TCPRealtimeStream`) | Thái | `TinNhan`, `ThongBao` |
| **M10** | `M10_QuanTri_KiemDuyet__TuAnh` | Trung tâm Quản trị (tài khoản, kiểm duyệt báo cáo vi phạm, xuất CSV) | Nguyễn Ngô Tú Anh | `BaoCaoViPham`, `NguoiDung` |

---

## 4. Cấu trúc thư mục chính

```text
ltm/
├── server_app.py                  # Giao diện Server Console (IP, Socket fd, Port, Client list, Log gói tin)
├── server.py                      # Điểm chạy dòng lệnh cho Standalone TCP Server
├── client_app.py                  # Ứng dụng Desktop Client (Cổng Sinh viên & Cổng Quản trị viên)
├── client_ui.py                   # Thành phần giao diện chung & cổng đăng nhập Client
├── Chay_App_Server.bat            # Script mở nhanh Server Console trên Windows
├── Chay_App_Client.bat            # Script mở nhanh Desktop Client trên Windows
├── BAO_CAO_TRINH_BAY_TCP.md       # Kịch bản trình bày báo cáo 4 phần theo yêu cầu giảng viên
├── requirements.txt               # 7 gói thư viện thuần Python/TCP/PostgreSQL/Tkinter
├── .env.example                   # Mẫu biến môi trường (TCP_HOST, TCP_PORT, DATABASE_URL, JWT_SECRET)
├── database/
│   ├── 01_schema_18_tables_postgres.sql
│   └── 02_seed_5_cap_truong.sql
└── src/
    ├── Shared/
    │   ├── tcp_protocol.py        # Khung gói tin Chuỗi ('S') & Tệp nhị phân ('F'), parse_server_addr
    │   ├── tcp_server.py          # StudentLifeTCPServer & RequestProcessing(Thread)
    │   ├── tcp_client.py          # TCPClient, tcp_send_command, tcp_upload_file, tcp_download_file, TCPRealtimeStream
    │   ├── tcp_dispatcher.py      # Điều phối gói lệnh SYS & M01..M10 vào Controller MVC
    │   ├── tcp_view_client.py     # Helper tcp_command / tcp_request / run_async_tk cho giao diện Tkinter
    │   ├── tcp_test_client.py     # Harness kiểm thử trên TCP ServerSocket thật
    │   ├── config/db.py           # Kết nối PostgreSQL trực tiếp (TCP cổng 5432)
    │   └── middlewares/
    │       ├── auth_middleware.py # Xác thực JWT & trạng thái tài khoản
    │       └── realtime_helper.py # TCPConnectionManager đẩy sự kiện realtime qua TCP Socket
    └── Modules/
        └── M01_* .. M10_*         # 10 mô đun MVC (Models / Services / Controllers / Views / tests)
```

---

## 5. Hướng dẫn cài đặt và chạy ứng dụng

### Bước 1: Tạo môi trường ảo và cài thư viện
```bash
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### Bước 2: Cấu hình PostgreSQL (`.env`)
Sao chép `.env.example` thành `.env` và điền `DATABASE_URL` (PostgreSQL nội bộ hoặc **External Database URL** cổng `5432` của Render):
```env
TCP_HOST=0.0.0.0
TCP_PORT=9000
TCP_SERVER_ADDR=127.0.0.1:9000
DATABASE_URL=postgresql://<user>:<password>@<host>:5432/<dbname>
JWT_SECRET=chuoi-bi-mat-toi-thieu-32-ky-tu
```
*(Nếu CSDL chưa có bảng, chạy `database/01_schema_18_tables_postgres.sql` và `database/02_seed_5_cap_truong.sql`.)*

### Bước 3: Khởi động Máy chủ Standalone TCP
- **Giao diện trực quan (khuyến nghị khi báo cáo):**
  ```bash
  python server_app.py --autostart --port 9000
  ```
  *(Windows: nhấp đúp `Chay_App_Server.bat`)*
- **Hoặc chạy dòng lệnh (CLI):**
  ```bash
  python server.py --host 0.0.0.0 --port 9000 --mode parallel
  ```

### Bước 4: Khởi động Desktop Client (mở 1 hoặc nhiều cửa sổ song song)
- Bấm nút **`+ Mở cửa sổ Client`** ngay trên **Server Console**, hoặc chạy:
  ```bash
  python client_app.py --server 127.0.0.1:9000
  ```
  *(Nếu kết nối từ máy khác trong cùng mạng LAN, thay `127.0.0.1:9000` bằng `<IP_LAN_cua_Server>:9000` hiển thị trên Server Console. Tài khoản Quản trị mặc định: `admin@studentlife.edu.vn` / `Admin@123`.)*

---

## 6. Chạy bộ kiểm thử tự động (11 bộ test TCP thật)

```bash
for tf in src/Modules/*/tests/test_*.py; do
  python -m pytest "$tf" -q
done
```

Tài liệu kịch bản trình bày đầy đủ theo đúng 4 phần (**Phân hệ → Chức năng → Mô đun → Thao tác luồng chính**) xem tại [BAO_CAO_TRINH_BAY_TCP.md](BAO_CAO_TRINH_BAY_TCP.md).
