# KỊCH BẢN & TÀI LIỆU TRÌNH BÀY BÁO CÁO ĐỒ ÁN LẬP TRÌNH MẠNG (CHƯƠNG 04: TCP)

**Đề tài:** StudentLife — Mạng Xã Hội Sinh Viên (Ứng dụng Standalone Client–Server thuần TCP Socket)  
**Ngôn ngữ & Nền tảng:** Python 3 (`socket` AF_INET / SOCK_STREAM, `threading.Thread`, Tkinter/CustomTkinter)  
**Cơ sở dữ liệu:** PostgreSQL (18 bảng cốt lõi — kết nối trực tiếp qua giao thức TCP cổng `5432`)  
**Tuân thủ nguyên tắc báo cáo:** **100% Standalone TCP Client–Server**, tuyệt đối **KHÔNG** sử dụng HTTP, HTTPS, REST API, WebSocket, FastAPI, Uvicorn hay Microservice.

> **Thứ tự trình bày bắt buộc (theo yêu cầu giảng viên):**
> 1. **Các phân hệ**
> 2. **Các chức năng**
> 3. **Các mô đun (`M01`–`M10`) & Cơ chế TCP Socket**
> 4. **Thao tác luồng chính (Demo trực tiếp Server Console ↔ nhiều Client)**

---

## PHẦN 1: CÁC PHÂN HỆ CỦA HỆ THỐNG

Hệ thống **StudentLife** được tổ chức theo mô hình **Client–Server độc lập (Standalone)** gồm 2 ứng dụng Desktop riêng biệt (`server_app.py` / `server.py` và `client_app.py`) giao tiếp hoàn toàn qua **TCP Socket (`AF_INET, SOCK_STREAM`)**. Về mặt nghiệp vụ, hệ thống chia thành **4 phân hệ chính**:

| STT | Phân hệ | Mô đun trực thuộc | Vai trò chính |
| :-: | :--- | :--- | :--- |
| **1** | **Phân hệ Định danh, Phân quyền & Tổ chức Cộng đồng** | `M01`, `M02` | Quản lý đăng ký/đăng nhập (mã hóa bcrypt + phiên JWT), khôi phục mật khẩu OTP, phân quyền Sinh viên / Quản trị viên và cây phân cấp cộng đồng 5 cấp (`Trường → Khoa → Ngành → Khóa → Lớp`). |
| **2** | **Phân hệ Mạng xã hội, Tương tác & Giao tiếp Realtime** | `M03`, `M08`, `M09` | Quản lý bảng tin tổng hợp theo quyền riêng tư, đăng/sửa/xóa bài viết, thích/bình luận, kết bạn/chặn người dùng, nhắn tin 1–1 & nhóm thời gian thực, trạng thái Online/Đang nhập và thông báo đẩy qua kênh TCP bền vững. |
| **3** | **Phân hệ Học tập, Học liệu & Đời sống Campus** | `M04`, `M05`, `M06`, `M07` | Kho tài liệu học tập truyền tệp nhị phân trực tiếp qua TCP (`≤ 20 MB`), diễn đàn Hỏi–Đáp học thuật (Upvote & Đáp án tốt nhất), nhóm học tập và bảng tin Campus (tin tức, học bổng, sự kiện). |
| **4** | **Phân hệ Quản trị & Kiểm duyệt Hệ thống** | `M10` | Quản lý danh sách người dùng, khóa/mở tài khoản & thu hồi phiên TCP tức thì, xử lý báo cáo vi phạm (bác bỏ / ẩn nội dung / xóa mềm / khóa tài khoản) và xuất báo cáo CSV. |

### Sơ đồ kiến trúc Standalone Client–Server (TCP thuần)

```text
┌─────────────────────────────┐         TCP Socket (AF_INET, SOCK_STREAM)         ┌─────────────────────────────────────────┐
│   Desktop Client #1         │  ═══ Gói tin Chuỗi ('S') / Gói tin Tệp ('F') ═══► │   StudentLife Standalone TCP Server     │
│   (client_app.py — Tkinter) │  ◄══ Phản hồi [RES] / Sự kiện đẩy [EVENT]    ═══  │   (server_app.py / server.py)           │
└─────────────────────────────┘                                                   │   • IP LAN + Bind IP: 0.0.0.0:9000      │
                                                                                  │   • ServerSocket: AF_INET, SOCK_STREAM  │
┌─────────────────────────────┐         TCP Socket (AF_INET, SOCK_STREAM)         │   • accept() → RequestProcessing(Thread)│
│   Desktop Client #2 .. #N   │  ═══ Kênh Realtime TCP 2 chiều (STREAM)      ═══► │   • Bộ điều phối 10 Mô đun MVC M01–M10  │
│   (Cùng máy hoặc mạng LAN)  │  ◄══ Chat / Typing / Presence / Notification ═══  └────────────────────┬────────────────────┘
└─────────────────────────────┘                                                                        │ PostgreSQL Wire Protocol
                                                                                                       │ (TCP cổng 5432, SSL nếu Render)
                                                                                                       ▼
                                                                                  ┌─────────────────────────────────────────┐
                                                                                  │         PostgreSQL Database             │
                                                                                  │          (18 bảng cốt lõi)              │
                                                                                  └─────────────────────────────────────────┘
```

---

## PHẦN 2: CÁC CHỨC NĂNG CỦA HỆ THỐNG

### 2.1. Chức năng phía Máy chủ Standalone (`server_app.py` / `server.py`)
- **Hiển thị trực quan thông số mạng:** Địa chỉ **IP mạng LAN**, **IP Bind**, **Cổng TCP** (mặc định `9000`), loại **Socket (`AF_INET, SOCK_STREAM`)** kèm **File Descriptor (`fd`)** thật của hệ điều hành.
- **Hai chế độ phục vụ đúng giáo trình Chương 04:**
  - **Song song (Đa luồng Thread — mặc định):** Mỗi Client được `accept()` tạo một luồng riêng `RequestProcessing(threading.Thread)` để xử lý độc lập nhiều Client cùng lúc.
  - **Tuần tự (1 Client / lượt):** Dùng để so sánh trực tiếp nguyên lý phục vụ tuần tự và song song khi báo cáo.
- **Giám sát kết nối & gói tin thời gian thực:**
  - Bảng **Kết nối Client đang hoạt động** (`#ID`, `IP:Port Client`, `Tên luồng Thread`, `Kênh Lệnh / Realtime`, `Người dùng`, `Gói RX/TX`, `Dung lượng`), có nút **Ngắt kết nối Client** trực tiếp.
  - Nhật ký phân loại rõ từng bước TCP: `[SOCKET]`, `[BIND]`, `[LISTEN]`, `[ACCEPT]`, `[THREAD]`, `[PKT-STR]`, `[PKT-FILE]`, `[STREAM]`, `[CLOSE]`.
  - Công cụ kiểm chứng nhanh tại chỗ: **Test gói chuỗi Echo**, **+ Mở cửa sổ Client**, và cấu hình lưu `DATABASE_URL` vào `.env` + kiểm tra 18 bảng PostgreSQL.

### 2.2. Chức năng phía Sinh viên (`client_app.py` — Cổng Sinh viên)
1. **Tài khoản & Bảo mật:** Đăng ký chọn cây 5 cấp (Trường → Khoa → Ngành → Khóa → Lớp), đăng nhập, ghi nhớ phiên, tự động kết nối lại Server TCP, cập nhật hồ sơ, đổi mật khẩu, quên mật khẩu bằng mã OTP.
2. **Bảng tin & Quyền riêng tư:** Xem bảng tin tổng hợp theo bộ lọc cộng đồng/danh mục, chỉ hiển thị bài hợp lệ theo quyền riêng tư (`CongKhai`, `BanBe`, `ChiMinhToi`) và danh sách chặn.
3. **Bài viết & Tương tác:** Đăng bài mới, xem riêng mục **Bài viết của tôi**, chỉnh sửa/xóa **chỉ bài viết của chính mình**, thả tim (Thích), xem & viết bình luận trực tiếp bên dưới bài viết, gửi báo cáo vi phạm.
4. **Kết bạn & Riêng tư:** Tìm kiếm sinh viên, gửi/chấp nhận/từ chối lời mời kết bạn, hủy kết bạn, chặn/bỏ chặn người dùng.
5. **Kho Tài liệu học tập (Truyền tệp nhị phân TCP):** Tìm kiếm/lọc theo môn học & cộng đồng, tải lên tệp (`PDF, DOCX, PPTX, ZIP, PNG... ≤ 20 MB`) bằng gói tin nhị phân `KIND_FILE`, tải tệp về máy, đánh giá 1–5 sao.
6. **Hỏi đáp học thuật (Q&A):** Đặt câu hỏi theo môn học, trả lời câu hỏi, bình chọn (Upvote) câu trả lời hữu ích, chủ câu hỏi đánh dấu **Đáp án tốt nhất**.
7. **Nhóm học tập & Tin tức Campus:** Tạo/tham gia/rời nhóm học tập, xem danh sách thành viên; đọc thông báo, học bổng, sự kiện của nhà trường.
8. **Nhắn tin Realtime & Thông báo:** Chat 1–1 và chat nhóm học tập theo thời gian thực qua kênh TCP hai chiều (`TCPRealtimeStream`), hiển thị chấm **Online (Presence)**, trạng thái **Đang nhập... (Typing)**, thông báo đẩy tức thì & đánh dấu đã đọc.

### 2.3. Chức năng phía Quản trị viên (`client_app.py` — Cổng Quản trị)
1. **Quản lý Người dùng:** Tìm kiếm, lọc theo vai trò/trạng thái, khóa/mở khóa tài khoản (lập tức thu hồi token và ngắt kênh TCP đang mở của tài khoản bị khóa), cấp/thu hồi quyền Quản trị viên (bảo vệ không khóa/hạ quyền Admin cuối cùng), xuất danh sách CSV UTF-8 BOM.
2. **Kiểm duyệt Báo cáo Vi phạm:** Xem danh sách báo cáo chờ duyệt kèm nội dung gốc, xử lý 1 trong 4 quyết định (`BacBo`, `AnNoiDung`, `XoaMem`, `KhoaTaiKhoan`) trong giao dịch nguyên tử PostgreSQL và đẩy thông báo realtime về người báo cáo/chủ nội dung qua TCP, xuất báo cáo CSV.
3. **Quản lý Cây Cộng đồng 5 Cấp & Tin tức Campus:** Thêm/sửa/xóa nút cộng đồng 5 cấp (`Trường → Lớp`), đăng/sửa/xóa tin tức, học bổng, sự kiện toàn trường.

---

## PHẦN 3: CÁC MÔ ĐUN (`M01`–`M10`) & CƠ CHẾ TCP SOCKET

### 3.1. Bảng 10 Mô đun MVC và Ánh xạ 18 Bảng PostgreSQL

Mỗi mô đun nằm trong `src/Modules/` tuân thủ cấu trúc **MVC thuần Python** (`Models/` truy vấn SQL PostgreSQL, `Services/` xử lý nghiệp vụ, `Controllers/` xử lý gói tin lệnh TCP `handle_command(action, payload, token)`, `Views/` giao diện Desktop Tkinter):

| Mô đun | Tên chức năng | Phụ trách | Bảng PostgreSQL sử dụng (18 bảng) | Nhóm lệnh TCP tiêu biểu |
| :---: | :--- | :--- | :--- | :--- |
| **M01** | Tài khoản, Hồ sơ & Quên mật khẩu OTP | Nguyễn Ngô Tú Anh | `NguoiDung` | `M01.AUTH_REGISTER`, `M01.AUTH_LOGIN`, `M01.AUTH_LOGOUT`, `M01.USER_ME`, `M01.USER_PROFILE_UPDATE`, `M01.USER_PASSWORD`, `M01.AUTH_FORGOT_OTP`, `M01.AUTH_RESET_PW` |
| **M02** | Cây Cộng đồng 5 Cấp (`Trường → Lớp`) | Duy | `CongDong` | `M02.COMMUNITIES_ROOTS`, `M02.COMMUNITIES_TREE`, `M02.COMMUNITIES_CHILDREN`, `M02.COMMUNITIES_CHAIN`, `M02.ADMIN_CREATE`, `M02.ADMIN_UPDATE`, `M02.ADMIN_DELETE` |
| **M03** | Bài viết, Tương tác & Kết bạn | Duy | `BaiViet`, `BinhLuan`, `TuongTac`, `KetBan` | `M03.POST_LIST`, `M03.POST_CREATE`, `M03.POST_UPDATE`, `M03.POST_DELETE`, `M03.COMMENT_CREATE`, `M03.POST_LIKE`, `M03.FRIEND_REQUEST`, `M03.FRIEND_RESPOND` |
| **M04** | Kho Tài liệu & Truyền tệp nhị phân TCP | Huy | `MonHoc`, `TaiLieu`, `DanhGiaTaiLieu` | `M04.SUBJECT_LIST`, `M04.DOC_SEARCH`, `M04.DOC_DETAIL`, `M04.DOC_UPLOAD` *(gói FILE)*, `M04.DOC_DOWNLOAD` *(gói FILE)*, `M04.DOC_RATE` |
| **M05** | Diễn đàn Hỏi đáp học thuật (Q&A) | Huy | `CauHoi`, `CauTraLoi`, `BinhChonCauTraLoi` | `M05.QUESTION_LIST`, `M05.QUESTION_CREATE`, `M05.ANSWER_CREATE`, `M05.ANSWER_UPVOTE`, `M05.ANSWER_MARK_CORRECT` |
| **M06** | Nhóm học tập (Study Groups) | Bảo | `NhomHoc`, `ThanhVienNhom` | `M06.META`, `M06.GROUP_SEARCH`, `M06.GROUP_CREATE`, `M06.GROUP_JOIN`, `M06.GROUP_REVIEW_REQUEST`, `M06.GROUP_TRANSFER_LEAVE` |
| **M07** | Campus (Tin tức, Học bổng, Sự kiện) | Bảo | `TinTruong` | `M07.CAMPUS_LIST`, `M07.MY_PERMISSIONS`, `M07.ADMIN_CAMPUS_CREATE`, `M07.ADMIN_CAMPUS_UPDATE`, `M07.ADMIN_CAMPUS_DELETE` |
| **M08** | Khung giao diện chung, Bảng tin & Riêng tư | Thái | `NguoiDung`, `KetBan` | `M08.FEED`, `M08.PRIVACY_GET`, `M08.PRIVACY_UPDATE`, `M08.USER_PROFILE`, `M08.BLOCK_ADD`, `M08.BLOCK_REMOVE` |
| **M09** | Nhắn tin Realtime & Thông báo đẩy | Thái | `TinNhan`, `ThongBao` | `M09.CHAT_HISTORY`, `M09.CHAT_SEND`, `M09.NOTIF_LIST`, `M09.NOTIF_READ` + kênh `STREAM_AUTH`/`STREAM_DATA`/`EVENT` |
| **M10** | Quản trị Hệ thống & Kiểm duyệt Vi phạm | Nguyễn Ngô Tú Anh | `BaoCaoViPham`, `NguoiDung` | `M10.REPORT_CREATE`, `M10.ADMIN_USERS_LIST`, `M10.ADMIN_USER_LOCK`, `M10.ADMIN_USER_ROLE`, `M10.ADMIN_REPORTS_LIST`, `M10.ADMIN_REPORT_MODERATE` |

*(Ngoài 10 mô đun nghiệp vụ, hệ thống có lệnh `SYS.HEALTH`, `SYS.MODULES` và lệnh cơ bản `ECHO`, `PING` của TCP Server.)*

### 3.2. Chi tiết Kỹ thuật Giao thức TCP (Đối chiếu Slide Chương 04)

#### A. Chu trình Socket phía Server ([tcp_server.py](file:///Users/nguyenduy/Documents/ltm/src/Shared/tcp_server.py))
1. **Tạo ServerSocket:** `socket.socket(socket.AF_INET, socket.SOCK_STREAM)` + `SO_REUSEADDR`.
2. **Gán địa chỉ & cổng:** `server_socket.bind((host, port))` (mặc định `0.0.0.0:9000`).
3. **Lắng nghe:** `server_socket.listen(backlog=128)`.
4. **Tiếp nhận kết nối:** Vòng lặp `client_sock, client_addr = server_socket.accept()`.
5. **Phục vụ Client:** Khởi tạo `worker = RequestProcessing(client_sock, client_addr, server=self, conn_id=conn_id)`:
   - Chế độ **Song song (`parallel`)**: gọi `worker.start()` để chạy đa luồng (`threading.Thread`).
   - Chế độ **Tuần tự (`sequential`)**: gọi `worker.run()` để xử lý xong từng Client.
6. **Xử lý & Trả kết quả:** Đọc gói tin từ `InputStream` (`recv_packet_header`) → điều phối qua [tcp_dispatcher.py](file:///Users/nguyenduy/Documents/ltm/src/Shared/tcp_dispatcher.py) → Controller/Service/Model truy vấn PostgreSQL → đóng gói kết quả gửi về `OutputStream` (`send_str_packet` hoặc `send_file_packet_from_path`).

#### B. Chu trình Socket phía Client ([tcp_client.py](file:///Users/nguyenduy/Documents/ltm/src/Shared/tcp_client.py))
1. **Kết nối TCP (`TCPClient`):** Tạo `socket.socket(AF_INET, SOCK_STREAM)` → `connect((ip, port))` → gửi gói tin và đọc phản hồi → `close()`.
2. **Kênh Realtime bền vững (`TCPRealtimeStream`):** Giữ 1 TCP Socket dài hạn mở với Server, xác thực bằng gói `STREAM_AUTH`, trao đổi 2 chiều `STREAM_DATA` (`chat_message`, `typing`) và nhận `EVENT` (`connected`, `presence`, `typing`, `chat_message`, `notification`, `ack`).

#### C. Định dạng 2 loại gói tin trên luồng Byte TCP ([tcp_protocol.py](file:///Users/nguyenduy/Documents/ltm/src/Shared/tcp_protocol.py))
Do TCP là giao thức hướng luồng byte (*stream-oriented*), nhóm sử dụng kỹ thuật **Length-Prefixed Framing** (5 byte đầu xác định loại & kích thước gói) để chống dính gói/cắt gói (*TCP framing*):

1. **Gói tin Chuỗi (`KIND_STR = b'S'`):**
   ```text
   ┌──────────┬──────────────────────────────┬─────────────────────────────────────────┐
   │ 1 byte   │ 4 bytes (Big-Endian uint32)  │ N bytes (UTF-8 JSON)                    │
   │  b'S'    │  payload_len (≤ 4 MB)        │ {"packet_type":"CMD","module":"M03",...}│
   └──────────┴──────────────────────────────┴─────────────────────────────────────────┘
   ```
   Dùng cho mọi lệnh nghiệp vụ (`CMD`/`RES`), kiểm tra đường truyền (`ECHO`/`ECHO_REPLY`, `PING`/`PONG`) và sự kiện thời gian thực (`STREAM_AUTH`, `STREAM_DATA`, `EVENT`).

2. **Gói tin Tệp tin Nhị phân (`KIND_FILE = b'F'`):**
   ```text
   ┌──────────┬──────────────────────────────┬───────────────────────────┬─────────────────────────────┐
   │ 1 byte   │ 4 bytes (Big-Endian uint32)  │ M bytes (UTF-8 JSON Meta) │ file_size bytes (Raw Binary)│
   │  b'F'    │  meta_len                    │ {"filename":...,"file_size│ Luồng byte thô từng khối    │
   │          │                              │  ": 1245184, ...}         │ 64 KB (không Base64/HTTP)   │
   └──────────┴──────────────────────────────┴───────────────────────────┴─────────────────────────────┘
   ```
   Dùng khi Sinh viên **Tải lên** (`M04.DOC_UPLOAD`) và **Tải về** (`M04.DOC_DOWNLOAD`) tài liệu học tập lên tới `20 MB`.

#### D. Kiểm chứng tuân thủ 100% Standalone TCP (Không dùng Web/HTTP/API)
- Toàn bộ mã nguồn vận hành (`server.py`, `server_app.py`, `client_app.py`, `client_ui.py`, `src/`) có **0 dòng import** `fastapi`, `uvicorn`, `starlette`, `websockets`, `urllib`, `http`, `requests`, `httpx`, `aiohttp`.
- Hàm `parse_server_addr()` trong [tcp_protocol.py](file:///Users/nguyenduy/Documents/ltm/src/Shared/tcp_protocol.py) chỉ chấp nhận địa chỉ `IP:Port` (vd `127.0.0.1:9000`, `192.168.x.x:9000`) và **từ chối ngay lập tức** mọi địa chỉ có tiền tố `http://`, `https://`, `ws://`, `wss://`.
- Tệp [requirements.txt](file:///Users/nguyenduy/Documents/ltm/requirements.txt) chỉ gồm 7 thư viện thuần Python/TCP/PostgreSQL/GUI (`psycopg`, `python-dotenv`, `passlib[bcrypt]`, `bcrypt`, `PyJWT`, `customtkinter`, `pytest`).

---

## PHẦN 4: KỊCH BẢN THAO TÁC LUỒNG CHÍNH KHI BÁO CÁO TRỰC TIẾP

### Chuẩn bị trước giờ trình bày (2 phút)
1. Đảm bảo đã chạy khởi tạo 18 bảng từ [01_schema_18_tables_postgres.sql](file:///Users/nguyenduy/Documents/ltm/database/01_schema_18_tables_postgres.sql) và dữ liệu mẫu [02_seed_5_cap_truong.sql](file:///Users/nguyenduy/Documents/ltm/database/02_seed_5_cap_truong.sql) trên PostgreSQL (PostgreSQL nội bộ hoặc **External Database URL** của Render — cổng TCP `5432`, KHÔNG phải link web).
2. Mở cửa sổ **Server Console**:
   - Windows: nhấp đúp [Chay_App_Server.bat](file:///Users/nguyenduy/Documents/ltm/Chay_App_Server.bat)
   - macOS/Linux: chạy `.venv/bin/python server_app.py`
3. Dán chuỗi `DATABASE_URL` vào thanh cấu hình trên Server Console → nhấn **Lưu .env & Kiểm tra CSDL** → xác nhận nhãn xanh **`PostgreSQL OK (18 bảng)`**.

---

### Trình tự 7 bước thao tác luồng chính trước giảng viên (7–10 phút)

#### Bước 1 — Trình bày Máy chủ TCP (IP, Socket, Port, Listen)
1. Nhấn **Khởi động TCP Server** trên `server_app.py`.
2. Chỉ rõ trực tiếp cho thầy 4 thông tin trên thanh trạng thái Server:
   - **Địa chỉ IP phục vụ:** IP LAN của máy + IP Bind (`0.0.0.0`)
   - **Cổng TCP:** `9000`
   - **Socket phục vụ:** `AF_INET, SOCK_STREAM (fd=...)`
   - **Nhật ký khởi tạo:** `[SOCKET]` → `[BIND]` → `[LISTEN] Phục vụ song song (Đa luồng Thread)`.

#### Bước 2 — Demo gói tin Chuỗi TCP cơ bản (Echo)
1. Nhấn nút **Test gói chuỗi Echo** trên Server Console.
2. Chỉ thầy thấy trọn vẹn 1 vòng đời TCP trong bảng log:
   - `[ACCEPT]` Tiếp nhận kết nối Client `#1` từ `127.0.0.1:<ephemeral_port>`
   - `[THREAD]` Tạo luồng `RequestProcessing-1`
   - `[PKT-STR]` Nhận gói chuỗi `ECHO` → Trả gói chuỗi `ECHO_REPLY`
   - `[CLOSE]` Đóng socket kênh ảo.

#### Bước 3 — Kết nối nhiều Client đồng thời (Song song đa luồng)
1. Nhấn **+ Mở cửa sổ Client** hai lần để mở **2 cửa sổ Desktop Client** (hoặc cho 1 bạn trong nhóm mở Client trên máy khác cùng Wi-Fi/LAN và nhập `<IP_LAN>:9000`).
2. Trên **Client 1**, đăng nhập tài khoản **Sinh viên A**; trên **Client 2**, đăng nhập tài khoản **Sinh viên B** (hoặc Quản trị viên `admin@studentlife.edu.vn` / `Admin@123`).
3. Chỉ trên Server Console:
   - Nhật ký hiện `[PKT-STR] Nhận gói chuỗi [CMD] M01.AUTH_LOGIN` → Server truy vấn bảng `NguoiDung` trong PostgreSQL → trả `[RES] OK (200)`.
   - Bảng **Kết nối Client đang hoạt động** hiện **2 kênh Realtime TCP** song song chạy trên 2 luồng `RequestProcessing` khác nhau cùng tên 2 người dùng.

#### Bước 4 — Demo luồng Chuỗi nghiệp vụ (Đăng bài M03 → Bảng tin M08 → Bình luận)
1. Ở **Client 1 (Sinh viên A)**: vào **Bài viết & Bạn bè** (hoặc nút **+ Đăng bài**), đăng 1 bài viết mới vào cộng đồng lớp.
   - Server ghi log `[PKT-STR] M03.POST_CREATE` → lưu bảng `BaiViet` → trả `[RES] 200`.
2. Ở **Client 2 (Sinh viên B)**: mở **Bảng tin**, thấy ngay bài viết mới của Sinh viên A, nhấn **Thích** và viết **Bình luận** ngay bên dưới bài.
   - Server ghi log `[PKT-STR] M03.POST_LIKE` và `M03.COMMENT_CREATE` → lưu PostgreSQL → đồng thời đẩy gói `[EVENT]` thông báo về Client 1 qua kênh TCP Realtime.
3. Ở **Client 1**: vào mục **Bài viết của tôi** minh họa sinh viên chỉ có quyền sửa/xóa bài viết của chính mình.

#### Bước 5 — Demo luồng Gói tin Tệp tin Nhị phân (Upload & Download M04)
1. Ở **Client 1**: vào **Kho tài liệu** → nhấn **+ Tải lên** → chọn 1 tệp thật (`.pdf` hoặc `.docx`), nhập tiêu đề, môn học, cộng đồng → nhấn **Tải lên**.
   - **Điểm nhấn cho thầy xem trên Server Console:** dòng log `[PKT-FILE] Nhận gói FILE '<tên_tệp>' (XX KB) [M04.DOC_UPLOAD]` → `Đã lưu tệp vào Server & CSDL → trả [RES] OK (200)`.
2. Ở **Client 2**: vào **Kho tài liệu** → nhấn **Làm mới** → chọn tài liệu vừa đăng → nhấn **Tải tệp về máy** và mở tệp lên kiểm tra nguyên vẹn.
   - Server ghi log `[PKT-FILE] Gửi gói FILE '<tên_tệp>' (XX KB) [M04.DOC_DOWNLOAD]` và bộ đếm dung lượng **TX** tăng đúng bằng kích thước tệp.

#### Bước 6 — Demo luồng Chat & Trạng thái Realtime trên TCP Socket (M09)
1. Đặt 2 cửa sổ Client cạnh nhau cùng mở mục **Tin nhắn & Thông báo**.
2. Chỉ chấm **Online** màu xanh (gói `presence`).
3. Sinh viên A gõ phím → Sinh viên B thấy chữ **`... đang nhập`** (gói `typing`).
4. Sinh viên A gửi tin nhắn → tin nhắn xuất hiện tức thì trên màn hình Sinh viên B, trên Server hiện lưu bảng `TinNhan` và đẩy qua kênh `[STREAM]` TCP thuần (không WebSocket, không HTTP polling).

#### Bước 7 — Demo Kiểm duyệt (M10) & So sánh Chế độ Song song vs Tuần tự *(nếu còn thời gian)*
1. Sinh viên gửi **Báo cáo vi phạm** trên một bài viết (`M10.REPORT_CREATE`).
2. Cửa sổ **Quản trị viên** mở **Cổng Quản trị → Kiểm duyệt vi phạm** → chọn quyết định (`AnNoiDung` hoặc `BacBo`) → nhấn **Xử lý** → hệ thống cập nhật PostgreSQL trong 1 transaction và đẩy thông báo TCP về Sinh viên.
3. Trở lại Server Console, chỉ tùy chọn chuyển đổi **`Song song (Đa luồng Thread)` ↔ `Tuần tự (1 Client / lượt)`** để giải thích vì sao ứng dụng thực tế (đặc biệt có kênh Chat Realtime) bắt buộc phải dùng mô hình **Server phục vụ song song bằng `Thread`** theo Chương 04.

---

## PHỤ LỤC: GỢI Ý TRẢ LỜI NHANH CÁC CÂU HỎI CỦA GIẢNG VIÊN

1. **Hỏi: Dùng cơ sở dữ liệu PostgreSQL trên Render có vi phạm lệnh cấm HTTP/Web không?**
   - **Đáp:** Không. Client **không bao giờ** kết nối tới Render và không dùng bất kỳ dịch vụ Web/HTTP nào. Chỉ có **Standalone TCP Server** chạy trên máy nhóm kết nối tới PostgreSQL bằng **External Database URL** qua **giao thức PostgreSQL Wire Protocol thuần trên TCP cổng `5432`** (hoàn toàn giống kết nối PostgreSQL cài cục bộ trên máy).
2. **Hỏi: TCP truyền theo luồng byte liên tục, nhóm xử lý tách gói tin Chuỗi và gói tin Tệp như thế nào?**
   - **Đáp:** Nhóm tự định nghĩa khung gói tin có header cố định **5 byte** trong [tcp_protocol.py](file:///Users/nguyenduy/Documents/ltm/src/Shared/tcp_protocol.py): byte đầu tiên là `'S'` (gói chuỗi JSON) hoặc `'F'` (gói tệp nhị phân), 4 byte tiếp theo là độ dài `uint32` Big-Endian. Phía nhận dùng hàm `recv_exact()` đọc đủ chính xác số byte của header và payload nên không bị dính gói hay đứt gói. Với gói `'F'`, sau metadata JSON là luồng byte thô đọc/ghi trực tiếp từng khối `64 KB`.
3. **Hỏi: Server xử lý nhiều Client kết nối cùng lúc như thế nào?**
   - **Đáp:** Vòng lặp chính của `StudentLifeTCPServer` gọi `accept()` trên `ServerSocket`. Mỗi khi có Client mới kết nối, Server khởi tạo một đối tượng `RequestProcessing(threading.Thread)` riêng biệt giữ socket kênh ảo của Client đó và dùng `threading.Lock` để đồng bộ thống kê và bảng quản lý kênh Realtime `TCPConnectionManager`.
4. **Hỏi: Chứng minh ứng dụng không hề dùng HTTP, FastAPI hay Web API?**
   - **Đáp:** Có thể mở [requirements.txt](file:///Users/nguyenduy/Documents/ltm/requirements.txt) (không có `fastapi`, `uvicorn`, `requests`, `websockets`) và chạy ngay lệnh kiểm tra trước mặt thầy:
     ```bash
     grep -rnE "^\s*(import|from)\s+(fastapi|uvicorn|starlette|websockets|urllib|http|requests|httpx|aiohttp)\b" server.py server_app.py client_app.py client_ui.py src/
     ```
     Kết quả trả về **0 dòng** trên toàn bộ dự án.
