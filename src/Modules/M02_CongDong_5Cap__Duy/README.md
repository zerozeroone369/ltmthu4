# M02 — Cây Cộng đồng 5 Cấp (Trường → Lớp)

- **Phụ trách:** Duy (*Full-stack Module*)
- **Cấu trúc MVC:** `Models/m02_model.py` → `Services/m02_service.py` → `Controllers/m02_controller.py` → `Views/m02_view.py`
- **Bảng PostgreSQL:** `"CongDong"` (tự tham chiếu `MaCongDongCha` cho đủ 5 cấp `Truong → Khoa → Nganh → KhoaHoc → Lop`)
- **Kiểm thử:** `tests/test_m02_community.py`

## Tập lệnh TCP (`M02.*`)

| Lệnh TCP | Quyền | Mô tả |
| :--- | :--- | :--- |
| `M02.STATUS` | Công khai | Kiểm tra trạng thái module và kết nối DB |
| `M02.COMMUNITIES_ROOTS` | Công khai | Danh sách các Trường đang hoạt động (`MaCongDongCha IS NULL`) |
| `M02.COMMUNITIES_CHILDREN` | Công khai | Danh sách cấp con trực tiếp của một đơn vị |
| `M02.COMMUNITIES_CHAIN` | Công khai | Truy vấn đệ quy ngược chuỗi 5 cấp từ Lớp lên Trường |
| `M02.COMMUNITIES_TREE` | Công khai | Trả danh sách phẳng và cây phân cấp lồng nhau |
| `M02.COMMUNITIES_DESCENDANTS` | Công khai | Danh sách ID nhánh con thuộc một đơn vị |
| `M02.ADMIN_LIST` | Quản trị viên | Lọc, tìm kiếm toàn bộ đơn vị (kể cả `NgungHoatDong`) |
| `M02.ADMIN_CREATE` | Quản trị viên | Tạo mới đơn vị (kiểm tra cặp cha–con & chống trùng `KyHieu`) |
| `M02.ADMIN_UPDATE` | Quản trị viên | Cập nhật thông tin, đơn vị cha (chống vòng lặp) hoặc trạng thái |
| `M02.ADMIN_DELETE` | Quản trị viên | Tạm ngưng (`cascade=True`) hoặc xóa vĩnh viễn (`hard=True`) |
