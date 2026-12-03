# M07 — Bảng tin Campus (Tin tức, Học bổng, Sự kiện)

- **Thành viên sở hữu (End-to-End):** Bảo (*Full-stack Module*)
- **Thư mục MVC:** `src/Modules/M07_Campus__Bao`
- **Giao thức:** Gói tin chuỗi TCP (`KIND_STR = b'S'`) + đẩy thông báo TCP Realtime khi công bố tin mới
- **Bảng PostgreSQL:** `TinTruong`

## Tập lệnh TCP (`M07.*`)

- `M07.STATUS` — Kiểm tra trạng thái module M07.
- `M07.META` — Lấy danh sách chuyên mục, trạng thái và cộng đồng.
- `M07.MY_PERMISSIONS` — Kiểm tra quyền quản trị chuyên mục Campus của tài khoản hiện tại.
- `M07.CAMPUS_LIST` — Danh sách tin `CongBo` còn hạn cho sinh viên (lọc chuyên mục, cộng đồng, từ khóa, phân trang).
- `M07.ADMIN_CAMPUS_LIST` — Danh sách tin theo quyền quản trị / ủy quyền.
- `M07.ADMIN_CAMPUS_CREATE` — Đăng tin Campus mới và đẩy thông báo TCP tới sinh viên thuộc phạm vi.
- `M07.ADMIN_CAMPUS_UPDATE` — Chỉnh sửa bản tin thuộc quyền quản lý.
- `M07.ADMIN_CAMPUS_DELETE` — Ẩn (`DaAn`) hoặc xóa bản tin.
- `M07.ADMIN_PERMISSIONS_LIST` / `M07.ADMIN_PERMISSIONS_ASSIGN` — Quản trị viên cấp/thu hồi quyền chuyên mục cho sinh viên.
