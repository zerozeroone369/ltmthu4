# M6 — Nhóm học tập (Study Groups)

- **Thành viên sở hữu (End-to-End):** Bảo (Full-stack MVC Module)
- **Thư mục MVC:** `src/Modules/M06_NhomHoc__Bao`
- **Ngôn ngữ:** Python 3 (`FastAPI` Controller + `psycopg` PostgreSQL Model + Service nghiệp vụ + Tkinter Desktop View)
- **Bảng PostgreSQL (trong 18 bảng tinh gọn):** `NhomHoc`, `ThanhVienNhom` *(tham chiếu `MonHoc`, `CongDong`, `NguoiDung`; đẩy thông báo vào `ThongBao` và WebSocket M09)*

## Cấu trúc thư mục
- `Models/m06_model.py`: Truy vấn PostgreSQL và các transaction khóa dòng (`FOR UPDATE`), kiểm tra sĩ số `SoThanhVienHienTai < SoThanhVienToiDa`, cập nhật trạng thái nhóm (`DangTuyen`, `DaDay`, `DaDong`) và bàn giao Trưởng nhóm.
- `Services/m06_service.py`: Xử lý luật nghiệp vụ, kiểm tra quyền Trưởng nhóm, đẩy thông báo nền qua `BackgroundTasks` và `manager.send_notification`.
- `Controllers/m06_controller.py`: Router FastAPI `/api/m06` sử dụng xác thực JWT (`verify_token` và `OptionalUser`).
- `Views/m06_view.py` & `Views/view_helpers.py`: Giao diện Desktop Tkinter (`Module06View`) hiển thị tiếng Việt trực quan, hỗ trợ chạy độc lập hoặc nhúng vào ứng dụng chính.
- `tests/test_m06_study_groups.py`: Bộ kiểm thử tự động API, transaction nghiệp vụ và smoke test giao diện Tkinter.

## API Endpoints (`/api/m06`)
- `GET /api/m06/status` — Kiểm tra trạng thái hoạt động và danh sách endpoint của module.
- `GET /api/m06/meta` — Lấy danh mục môn học (`MonHoc`) và cộng đồng (`CongDong`).
- `POST /api/m06/groups` — Sinh viên tạo nhóm học mới (người tạo tự động thành `TruongNhom`, `SoThanhVienHienTai = 1`).
- `GET /api/m06/groups/search` — Tìm kiếm & lọc nhóm theo từ khóa `q`, `ma_mon_hoc`, `ma_cong_dong`, `trang_thai`, `only_mine`, phân trang `limit`/`offset`.
- `GET /api/m06/groups/{group_id}` — Xem chi tiết nhóm, danh sách thành viên (`DaThamGia`) và danh sách đơn chờ duyệt (`ChoDuyet`).
- `POST /api/m06/groups/{group_id}/join` — Gửi đơn xin gia nhập nhóm (trạng thái `ChoDuyet`, gửi thông báo tới Trưởng nhóm).
- `PUT /api/m06/groups/{group_id}/requests/{uid}` — Trưởng nhóm duyệt (`DaThamGia`) hoặc từ chối (`TuChoi`); tự chuyển nhóm sang `DaDay` khi đủ sĩ số.
- `PUT /api/m06/groups/{group_id}/capacity` — Trưởng nhóm cập nhật `so_thanh_vien_toi_da` (`2..200`, không nhỏ hơn số thành viên hiện có).
- `POST /api/m06/groups/{group_id}/transfer-leave` — Thành viên thường rời nhóm; Trưởng nhóm bàn giao quyền cho người kế nhiệm (`new_leader_id`) trước khi rời, hoặc đóng nhóm (`DaDong`) nếu là thành viên cuối cùng.

## Giao diện Desktop Tkinter (`Module06View`)
- **Màn hình chính:** Ô tìm kiếm & lọc (`Từ khóa`, `Môn học`, `Cộng đồng`, `Trạng thái`, `Chỉ nhóm của tôi`), bảng `Danh sách nhóm học`, khung `Chi tiết nhóm`, khu vực `Tham gia / Rời nhóm` và bảng `Thành viên nhóm`.
- **Menu `⋮` (góc trên bên trái):**
  - `Tạo nhóm mới...`: Mở hộp thoại tạo nhóm học mới.
  - `Quản lý nhóm (Trưởng nhóm)`: Mở khu vực dành riêng cho Trưởng nhóm — ô `Chọn nhóm:` chỉ liệt kê các nhóm mà tài khoản đang đăng nhập làm `TruongNhom`; hỗ trợ duyệt/từ chối đơn chờ (nút bấm, chuột phải hoặc nhấp đúp), đổi `Giới hạn sĩ số` và `Bàn giao trưởng nhóm & Rời nhóm`.
  - `Danh sách nhóm` & `Làm mới`: Điều hướng quay lại danh sách và tải lại dữ liệu.

## Cách chạy & Kiểm thử độc lập
Chạy server local (nếu chưa chạy):
```powershell
.venv\Scripts\uvicorn.exe server:app --host 127.0.0.1 --port 8000
```

Mở giao diện M6:
```powershell
.venv\Scripts\python.exe -m src.Modules.M06_NhomHoc__Bao.Views.m06_view
```

Chạy kiểm thử tự động M6:
```powershell
.venv\Scripts\python.exe -m unittest src.Modules.M06_NhomHoc__Bao.tests.test_m06_study_groups -v
```
