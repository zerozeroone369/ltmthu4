# M03 — Bài viết, Tương tác & Kết bạn

- **Phụ trách:** Duy (*Full-stack Module*)
- **Cấu trúc MVC:** `Models/m03_model.py` → `Services/m03_service.py` → `Controllers/m03_controller.py` → `Views/m03_view.py`
- **Bảng PostgreSQL:** `"BaiViet"`, `"BinhLuan"`, `"TuongTac"`, `"KetBan"` (đẩy thông báo realtime qua kênh TCP `TCPConnectionManager`)
- **Xác thực:** Token JWT truyền trong gói tin chuỗi TCP (`verify_token` từ M01)
- **Kiểm thử:** `tests/test_m03_posts_friends.py`, `tests/test_cross_module_integration.py`

## Tập lệnh TCP (`M03.*`)

| Lệnh TCP | Mô tả |
| :--- | :--- |
| `M03.STATUS` | Kiểm tra trạng thái module M03 |
| `M03.POST_LIST` | Danh sách bài viết hiển thị (hỗ trợ lọc `mine=True`, cộng đồng, danh mục, từ khóa) |
| `M03.POST_DETAIL` | Chi tiết một bài viết |
| `M03.POST_CREATE` | Đăng bài viết mới lên cộng đồng |
| `M03.POST_UPDATE` | Chỉnh sửa bài viết (chỉ tác giả) |
| `M03.POST_DELETE` | Xóa mềm bài viết (`TrangThai = 'DaXoa'`, chỉ tác giả) |
| `M03.COMMENT_LIST` | Danh sách bình luận hiển thị (ẩn người bị chặn) |
| `M03.COMMENT_CREATE` | Đăng bình luận, tăng `SoBinhLuan` và đẩy thông báo TCP tới tác giả |
| `M03.COMMENT_DELETE` | Xóa mềm bình luận và giảm `SoBinhLuan` |
| `M03.POST_LIKE` | Bật/tắt lượt thích trên `TuongTac` và cập nhật `SoLuotThich` |
| `M03.FRIEND_SEARCH` | Tìm sinh viên theo tên/MSSV/Email/lớp |
| `M03.FRIEND_LIST` | Danh sách bạn bè, lời mời đến và lời mời đã gửi |
| `M03.FRIEND_REQUEST` | Gửi lời mời kết bạn |
| `M03.FRIEND_RESPOND` | Chấp nhận (`BanBe`) hoặc từ chối (`TuChoi`) lời mời |
| `M03.FRIEND_REMOVE` | Thu hồi lời mời hoặc hủy kết bạn |
