# M08 — Bảng tin, Bài viết của tôi, Quyền riêng tư & Chặn liên lạc

- **Phụ trách:** Thái (UI Lead)
- **MVC:** `Models/m08_model.py` → `Controllers/m08_controller.py` → `Views/m08_view.py`
- **CSDL:** `"NguoiDung"`, `"KetBan"`, `"BaiViet"`, `"BinhLuan"`, `"TuongTac"`, `"TaiLieu"`, `"CauHoi"`, `"TinTruong"`
- **Giao thức:** Gói tin chuỗi TCP (`KIND_STR = b'S'`, xác thực JWT trong gói tin)

## Tập lệnh TCP (`M08.*`)

| Lệnh TCP | Mô tả |
| :--- | :--- |
| `M08.STATUS` | Kiểm tra trạng thái module M08 |
| `M08.FEED` | Bảng tin tổng hợp theo cây cộng đồng từ Lớp lên Trường, tôn trọng quyền riêng tư & danh sách chặn |
| `M08.PRIVACY_GET` | Đọc cài đặt riêng tư (`hienSdt`, `hienEmail`, `hienBaiViet`) |
| `M08.PRIVACY_UPDATE` | Cập nhật cài đặt riêng tư (`ChiMinhToi`, `BanBe`, `CongDong`) |
| `M08.USER_PROFILE` | Xem hồ sơ công khai (SĐT/Email lọc tại Server theo quyền chủ hồ sơ) |
| `M08.BLOCK_LIST` | Danh sách tài khoản đang chặn |
| `M08.BLOCK_ADD` | Chặn tài khoản hai chiều |
| `M08.BLOCK_REMOVE` | Gỡ chặn tài khoản |
