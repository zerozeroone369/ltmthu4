# M2 — Cây Cộng đồng 5 Cấp (Trường → Lớp)

- **Phụ trách:** Duy (*Full-stack Module*)
- **Cấu trúc MVC:** `Models/m02_model.py` → `Services/m02_service.py` → `Controllers/m02_controller.py` → `Views/m02_view.py` ([view_helpers.py](Views/view_helpers.py))
- **Bảng PostgreSQL:** `"CongDong"` (tự tham chiếu `MaCongDongCha` cho đủ 5 cấp `Truong → Khoa → Nganh → KhoaHoc → Lop`)
- **Kiểm thử:** `tests/test_m02_community.py`

## API Endpoints (`/api/m02`)

| Method | Path | Quyền | Mô tả |
| :-: | :--- | :--- | :--- |
| `GET` | `/api/m02/status` | Public | Kiểm tra trạng thái module và kết nối DB |
| `GET` | `/api/m02/communities/roots` | Public | Danh sách các Trường đang hoạt động (`MaCongDongCha IS NULL`) |
| `GET` | `/api/m02/communities/{parent_id}/children` | Public | Danh sách cấp con trực tiếp của một đơn vị |
| `GET` | `/api/m02/communities/chain/{lop_id}` | Public | Truy vấn đệ quy ngược chuỗi 5 cấp từ Lớp lên Trường |
| `GET` | `/api/m02/communities/tree` | Public | Trả danh sách phẳng và cây phân cấp lồng nhau |
| `GET` | `/api/m02/communities/{community_id}/descendants` | Public | Danh sách ID nhánh con thuộc một đơn vị |
| `GET` | `/api/m02/admin/communities` | Admin | Lọc, tìm kiếm toàn bộ đơn vị (kể cả `NgungHoatDong`) |
| `POST` | `/api/m02/admin/communities` | Admin | Tạo mới đơn vị (kiểm tra đúng cặp cấp cha–con & chống trùng `KyHieu`) |
| `PUT` | `/api/m02/admin/communities/{community_id}` | Admin | Cập nhật tên, ký hiệu, năm bắt đầu, đơn vị cha (chống vòng lặp) hoặc trạng thái |
| `DELETE` | `/api/m02/admin/communities/{community_id}` | Admin | Tạm ngưng đơn vị (`cascade=true` để ngừng cả nhánh con) |

## Desktop View (`Module02View`)

- **Tab Chọn & Xem Cây 5 Cấp:** Bộ lọc 5 Combobox nối tiếp (`Trường → Khoa → Ngành → Khóa học → Lớp`), hiển thị chuỗi phân cấp đầy đủ và `Treeview` toàn bộ cây cộng đồng.
- **Tab Quản trị Đơn vị (Admin):** Hỗ trợ lọc, thêm mới, chỉnh sửa và tạm ngưng đơn vị; tự kế thừa session token khi được nhúng trong tab Quản trị của `Module10View`.
