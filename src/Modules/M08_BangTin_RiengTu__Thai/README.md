# M08 — Bảng tin, Quyền riêng tư & Chặn liên lạc

- **Phụ trách:** Thái (UI Lead)
- **MVC:** `Models/m08_model.py` → `Controllers/m08_controller.py` → `Views/m08_view.py`
- **CSDL:** `"NguoiDung"`, `"KetBan"`, `"BaiViet"`, `"BinhLuan"`, `"TuongTac"`, `"TaiLieu"`, `"CauHoi"`, `"TinTruong"`.
- **Xác thực:** mọi API cần `Authorization: Bearer <JWT>` do M01 cấp; ID người xem luôn lấy từ token.

## API

| Method | Path | Mô tả |
|---|---|---|
| `GET` | `/api/m08/feed?category=HocTap&limit=30&offset=0` | Bảng tin theo cấp cộng đồng từ Lớp lên Trường, mới nhất trước trong cùng cấp. `category` tùy chọn. |
| `GET` | `/api/m08/privacy` | Đọc cài đặt của tài khoản hiện tại. |
| `PUT` | `/api/m08/privacy` | Cập nhật một hoặc nhiều trường `hienSdt`, `hienEmail`, `hienBaiViet`. |
| `GET` | `/api/m08/users/{target_id}/profile` | Hồ sơ công khai; SĐT/Email được lọc ở Server theo quyền của chủ hồ sơ. |
| `GET` | `/api/m08/blocks` | Danh sách tài khoản do người hiện tại chặn. |
| `POST` | `/api/m08/block/{target_id}` | Chặn; quan hệ bạn bè/lời mời giữa hai tài khoản được thay bằng trạng thái `DaChan`. |
| `DELETE` | `/api/m08/block/{target_id}` | Gỡ trạng thái chặn do người hiện tại tạo. |

Ví dụ cập nhật:

```json
{
  "hienSdt": "BanBe",
  "hienEmail": "CongDong",
  "hienBaiViet": "CongDong"
}
```

Giá trị audience hợp lệ: `ChiMinhToi`, `BanBe`, `CongDong`. `CongDong` cho phép người cùng một nhánh cộng đồng đào tạo; `BanBe` yêu cầu `"KetBan"."TrangThai" = 'BanBe'`. Mặc định nếu chưa có `hienBaiViet` là `CongDong`. Cài đặt được lưu dưới dạng JSON trong cột `"NguoiDung"."CaiDatRiengTu"` (`TEXT`); Server từ chối cấu hình JSON sai thay vì tự thay bằng giá trị mặc định.

Feed gộp bài viết, tài liệu đã `CongBo`, câu hỏi `DangMo` và tin trường `CongBo` còn hạn. Nội dung được giới hạn vào nhánh cộng đồng của người xem; bài bị ẩn, tài khoản không hoạt động và tác giả bị chặn theo một trong hai chiều không được trả về. Bài viết tôn trọng `hienBaiViet`; số lượt thích và bình luận được đếm từ `"TuongTac"`/`"BinhLuan"`, trạng thái thích của người xem lấy từ `"TuongTac"`.

## Desktop View

`Module08View` được nhúng trong `client_app.py`, có tab Bảng tin và tab Riêng tư/Chặn. Các request chạy ở worker thread, kết quả được chuyển về Tkinter qua hàng đợi và `after()`; không gọi widget từ worker. Lỗi HTTP, token hết hạn, mất mạng, danh sách rỗng và mã người dùng không hợp lệ đều hiện trên thanh trạng thái.

## Lưu ý vận hành

- Chạy schema `database/01_schema_18_tables_postgres.sql` trước khi gọi API.
- Mỗi yêu cầu dùng tham số SQL `%s`; chỉ tên bảng/cột cố định trong mã nguồn được ghép vào SQL.
- API hồ sơ không trả số điện thoại/email nếu quyền của chủ hồ sơ không cho phép; quan hệ chặn hai chiều ngăn xem hồ sơ và dùng M09.
- Khi gỡ chặn, quan hệ bạn bè cũ không tự khôi phục; người dùng có thể gửi lời mời kết bạn lại qua M03.
