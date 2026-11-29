# M7 — Bảng tin Campus (Tin tức, Học bổng, Sự kiện)

- **Thành viên sở hữu (End-to-End):** Bảo (Full-stack MVC Module)
- **Thư mục MVC:** `src/Modules/M07_Campus__Bao`
- **Ngôn ngữ:** Python 3 (`FastAPI` Controller + `psycopg` PostgreSQL Model + Service phân quyền/nghiệp vụ + Tkinter Desktop View)
- **Bảng PostgreSQL (trong 18 bảng tinh gọn):** `TinTruong` *(tham chiếu `NguoiDung`, `CongDong`; đẩy thông báo vào `ThongBao` và WebSocket M09 khi đăng tin `CongBo`)*

## Cấu trúc thư mục
- `Models/m07_model.py`: Truy vấn & transaction PostgreSQL trên `TinTruong` (lọc `TrangThai = 'CongBo'`, kiểm tra `NgayHetHan`, phạm vi cây 5 cấp `CongDong`, phân trang `LIMIT/OFFSET`, tạo thông báo cho sinh viên thuộc phạm vi).
- `Models/m07_permissions.py`: Lưu trữ và đọc phân quyền quản trị theo từng chuyên mục ở tầng ứng dụng (`category_permissions.json`), **giữ nguyên hoàn toàn 18 bảng PostgreSQL chung**.
- `Services/m07_service.py`: Áp dụng luật phân quyền (`QuanTriVien` quản trị toàn bộ 5 chuyên mục và có quyền ủy quyền; `SinhVien` được ủy quyền chỉ quản trị các chuyên mục được giao), xử lý CRUD và gửi thông báo nền.
- `Controllers/m07_controller.py`: Router FastAPI `/api/m07` dùng `verify_token` và `require_admin`.
- `Views/m07_view.py`: Giao diện Desktop Tkinter (`Module07View`), chạy độc lập hoặc nhúng trực tiếp vào tab Campus trong Admin Dashboard `M10`.
- `tests/test_m07_campus.py`: Bộ kiểm thử lọc tin, phân trang, CRUD, ủy quyền chuyên mục và smoke test giao diện M7/M10.

## API Endpoints (`/api/m07`)
- `GET /api/m07/status` — Kiểm tra trạng thái module và danh sách endpoint.
- `GET /api/m07/meta` — Lấy 5 chuyên mục (`SuKien`, `HocBong`, `ThucTap`, `CLB`, `ThongBao`), 3 trạng thái (`CongBo`, `BanNhap`, `DaAn`) và danh sách `CongDong`.
- `GET /api/m07/my-permissions` — Lấy quyền quản trị chuyên mục M7 của tài khoản hiện tại (`is_super_admin`, `allowed_categories`, `can_manage_any`, `can_delegate`).
- `GET /api/m07/campus` — Danh sách bản tin `CongBo` dành cho sinh viên (lọc chuyên mục, phạm vi `CongDong`, từ khóa `search`, phân trang `limit`/`offset`).
- `GET /api/m07/admin/campus` — Lấy danh sách tin theo quyền quản trị (`QuanTriVien` xem tất cả; `SinhVien` được ủy quyền chỉ thấy các chuyên mục được giao).
- `POST /api/m07/admin/campus` — Đăng tin Campus mới trong chuyên mục được phép; khi trạng thái là `CongBo`, đẩy thông báo vào `ThongBao` và WebSocket M09.
- `PUT /api/m07/admin/campus/{news_id}` — Sửa tiêu đề, nội dung, chuyên mục, phạm vi, trạng thái hoặc ngày hết hạn của bản tin thuộc quyền quản lý.
- `DELETE /api/m07/admin/campus/{news_id}` — Ẩn tin (`DaAn`, mặc định) hoặc xóa cứng (`hard_delete=true`).
- `GET /api/m07/admin/permissions` — *(Chỉ `QuanTriVien`)* Xem danh sách tài khoản hoạt động và quyền chuyên mục M7 hiện tại.
- `PUT /api/m07/admin/permissions/{user_id}` — *(Chỉ `QuanTriVien`)* Cấp hoặc thu hồi quyền quản trị từng chuyên mục M7 cho tài khoản `SinhVien`.

## Phân quyền & Giao diện Desktop Tkinter (`Module07View`)
- **Sinh viên chưa được ủy quyền:** Chỉ thấy màn hình `Tin Campus` (lọc chuyên mục/phạm vi/từ khóa, phân trang, đọc `Nội dung chi tiết`); ẩn hoàn toàn nút `Quản trị chuyên mục` và các mục đăng tin/ủy quyền trong menu `⋮`.
- **Sinh viên được ủy quyền chuyên mục (ví dụ phụ trách `CLB`):** Hiển thị thêm mục `Quản trị chuyên mục` và `Đăng tin Campus mới...` (trong menu `⋮`), nhưng chỉ được đăng/sửa/ẩn các bài thuộc chuyên mục được cấp quyền và không có nút `Ủy quyền mục...`.
- **Quản trị viên (`QuanTriVien`):** Có quyền cao nhất trên cả 5 chuyên mục (`Sự kiện`, `Học bổng`, `Thực tập`, `Câu lạc bộ`, `Thông báo`), dùng được hộp thoại `Ủy quyền mục...` để cấp/thu hồi quyền cho sinh viên, và tích hợp sẵn trong màn hình quản trị `M10`.

## Cách chạy & Kiểm thử độc lập
Chạy server local (nếu chưa chạy):
```powershell
.venv\Scripts\uvicorn.exe server:app --host 127.0.0.1 --port 8000
```

Mở giao diện M7:
```powershell
.venv\Scripts\python.exe -m src.Modules.M07_Campus__Bao.Views.m07_view
```

Chạy kiểm thử tự động M7:
```powershell
.venv\Scripts\python.exe -m unittest src.Modules.M07_Campus__Bao.tests.test_m07_campus -v
```
