# M01 — Tài khoản, Hồ sơ & Quên mật khẩu (OTP)

- **Thành viên sở hữu (End-to-End):** Nguyễn Ngô Tú Anh (Leader)
- **Thư mục MVC:** `src/Modules/M01_Auth_TaiKhoan__TuAnh`
- **Kiến trúc:** Standalone TCP Socket (`AF_INET, SOCK_STREAM`) + PostgreSQL `psycopg` Model + Tkinter Desktop View
- **Bảng PostgreSQL:** `NguoiDung`
- **Tập lệnh TCP (`M01.*`):**
  - `M01.STATUS`, `M01.COMMUNITIES_CHILDREN`, `M01.COMMUNITIES_CHAIN`
  - `M01.AUTH_REGISTER`, `M01.AUTH_LOGIN`, `M01.AUTH_LOGOUT`
  - `M01.USER_ME`, `M01.USER_PROFILE_UPDATE`, `M01.USER_PASSWORD`, `M01.USER_PRIVACY_UPDATE`
  - `M01.AUTH_FORGOT_OTP`, `M01.AUTH_RESET_PW`

## Phạm vi chức năng
Đăng ký chọn lớp theo cây 5 cấp `CongDong`, đăng nhập JWT (theo `VaiTro` trong `NguoiDung`), đăng xuất, đổi mật khẩu (thu hồi phiên cũ & đóng kênh TCP Realtime cũ), quên mật khẩu qua `MaOTP`/`HanOTP`, cập nhật hồ sơ & đổi lớp.
