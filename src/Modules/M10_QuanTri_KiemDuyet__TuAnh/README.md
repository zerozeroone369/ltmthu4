# M10 — Quản trị Hệ thống & Kiểm duyệt (Admin Console)

- **Thành viên sở hữu (End-to-End):** Nguyễn Ngô Tú Anh (Leader)
- **Thư mục MVC:** `src/Modules/M10_QuanTri_KiemDuyet__TuAnh`
- **Giao thức:** Gói tin chuỗi TCP (`KIND_STR = b'S'`) + đẩy thông báo kiểm duyệt realtime qua `TCPConnectionManager`
- **Bảng PostgreSQL:** `BaoCaoViPham`, `NguoiDung`

## Tập lệnh TCP (`M10.*`)

| Lệnh TCP | Quyền hạn | Mô tả |
| :--- | :--- | :--- |
| `M10.STATUS` | Công khai | Kiểm tra trạng thái module M10 |
| `M10.REPORT_CREATE` | Đã đăng nhập | Sinh viên gửi báo cáo vi phạm (`BaiViet`, `BinhLuan`, `TaiLieu`, `CauHoi`, `NhomHoc`, `TinTruong`, `NguoiDung`) |
| `M10.ADMIN_USERS_LIST` | Quản trị viên | Tìm kiếm, lọc, thống kê danh sách tài khoản |
| `M10.ADMIN_USER_LOCK` | Quản trị viên | Khóa / mở khóa tài khoản (chống khóa Admin cuối cùng, thu hồi token & ngắt kênh TCP ngay lập tức) |
| `M10.ADMIN_USER_ROLE` | Quản trị viên | Cấp / thu hồi vai trò Quản trị viên |
| `M10.ADMIN_REPORTS_LIST` | Quản trị viên | Danh sách báo cáo vi phạm kèm nội dung gốc |
| `M10.ADMIN_REPORT_MODERATE` | Quản trị viên | Xử lý báo cáo (`BacBo`, `AnNoiDung`, `XoaMem`, `KhoaTaiKhoan`) trong 1 transaction PostgreSQL & đẩy thông báo TCP |
