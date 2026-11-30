# M3 — Bài viết, Tương tác & Kết bạn

- **Phụ trách:** Duy (*Full-stack Module*)
- **Cấu trúc MVC:** `Models/m03_model.py` → `Services/m03_service.py` → `Controllers/m03_controller.py` → `Views/m03_view.py`
- **Bảng PostgreSQL:** `"BaiViet"`, `"BinhLuan"`, `"TuongTac"`, `"KetBan"` (kèm tạo bản ghi `"ThongBao"` và đẩy realtime qua `WebSocket /ws` khi có tương tác/kết bạn)
- **Xác thực:** Các route nghiệp vụ yêu cầu `Authorization: Bearer <JWT>` (`verify_token` từ M01)
- **Kiểm thử:** `tests/test_m03_posts_friends.py`, `tests/test_cross_module_integration.py`

## API Endpoints (`/api/m03`)

| Method | Path | Mô tả |
| :-: | :--- | :--- |
| `GET` | `/api/m03/status` | Kiểm tra trạng thái module M03 |
| `GET` | `/api/m03/posts` | Danh sách bài viết hiển thị (lọc cộng đồng, danh mục, từ khóa; tôn trọng quyền riêng tư & chặn) |
| `GET` | `/api/m03/posts/{post_id}` | Chi tiết một bài viết |
| `POST` | `/api/m03/posts` | Đăng bài viết mới lên cộng đồng (`TepDinhKem` tùy chọn) |
| `PUT` | `/api/m03/posts/{post_id}` | Chỉnh sửa bài viết (chỉ tác giả) |
| `DELETE` | `/api/m03/posts/{post_id}` | Xóa mềm bài viết (`TrangThai = 'DaXoa'`, chỉ tác giả) |
| `GET` | `/api/m03/posts/{post_id}/comments` | Danh sách bình luận hiển thị (ẩn người bị chặn) |
| `POST` | `/api/m03/posts/{post_id}/comments` | Đăng bình luận, tăng `SoBinhLuan` và thông báo tác giả |
| `DELETE` | `/api/m03/posts/{post_id}/comments/{comment_id}` | Xóa mềm bình luận và giảm `SoBinhLuan` |
| `POST` | `/api/m03/posts/{post_id}/like` | Bật/tắt lượt thích trên `TuongTac` (không trùng) và cập nhật `SoLuotThich` |
| `GET` | `/api/m03/friends/search` | Tìm sinh viên theo tên/MSSV/Email/lớp (che SĐT/Email theo `CaiDatRiengTu`, ẩn người bị chặn) |
| `GET` | `/api/m03/friends` | Danh sách bạn bè (`BanBe`), lời mời đến và lời mời đã gửi (`ChoDuyet`) |
| `POST` | `/api/m03/friends/request` | Gửi lời mời kết bạn hai chiều (tái sử dụng bản ghi `TuChoi` nếu gửi lại) |
| `PUT` | `/api/m03/friends/{friendship_id}/respond` | Người nhận chấp nhận (`BanBe`) hoặc từ chối (`TuChoi`) lời mời |
| `DELETE` | `/api/m03/friends/{friendship_id}` | Thu hồi lời mời đang chờ hoặc hủy kết bạn |

## Desktop View (`Module03View`)

- **Tab Bài viết & Tương tác:** Soạn/chỉnh sửa/xóa bài theo cộng đồng nạp từ `M02`, lọc danh sách bài viết, bấm Thích/Bỏ thích tức thì và gửi bình luận.
- **Tab Tìm bạn & Kết bạn:** Tìm kiếm sinh viên, gửi lời mời kết bạn, chấp nhận/từ chối lời mời đến và quản lý danh sách bạn bè.
