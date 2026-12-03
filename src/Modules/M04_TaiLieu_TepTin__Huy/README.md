# M04 — Tài liệu Học tập & Truyền tệp Nhị phân TCP

- **Thành viên sở hữu (End-to-End):** Hoàng Gia Huy (*Full-stack Module*)
- **Thư mục MVC:** `src/Modules/M04_TaiLieu_TepTin__Huy`
- **Giao thức:** Gói chuỗi TCP (`KIND_STR = b'S'`) cho tra cứu/đánh giá & **Gói tệp tin nhị phân TCP (`KIND_FILE = b'F'`, chunk 64 KB)** cho Upload/Download (`≤ 20 MB`)
- **Bảng PostgreSQL:** `MonHoc`, `TaiLieu`, `DanhGiaTaiLieu`

## Tập lệnh TCP (`M04.*`)

| Lệnh TCP | Loại gói tin | Quyền hạn | Mô tả |
| :--- | :---: | :--- | :--- |
| `M04.STATUS` | Chuỗi (`'S'`) | Công khai | Kiểm tra tình trạng module M04 |
| `M04.SUBJECT_LIST` | Chuỗi (`'S'`) | Công khai | Danh mục môn học |
| `M04.SUBJECT_CREATE` | Chuỗi (`'S'`) | Đã đăng nhập | Thêm môn học mới |
| `M04.DOC_UPLOAD` | **Tệp (`'F'`)** | Đã đăng nhập | Truyền tệp nhị phân (`≤ 20 MB`) trực tiếp qua TCP Socket lên Server |
| `M04.DOC_SEARCH` | Chuỗi (`'S'`) | Công khai | Tìm kiếm & lọc tài liệu theo môn học, cộng đồng, từ khóa |
| `M04.DOC_DETAIL` | Chuỗi (`'S'`) | Công khai | Xem chi tiết tài liệu kèm đánh giá |
| `M04.DOC_DOWNLOAD` | **Tệp (`'F'`)** | Công khai | Nhận luồng tệp nhị phân từ Server qua TCP Socket & tăng `SoLuotTai` |
| `M04.DOC_DELETE` | Chuỗi (`'S'`) | Chủ tệp / Admin | Xóa tài liệu |
| `M04.DOC_RATE` | Chuỗi (`'S'`) | Đã đăng nhập | Đánh giá 1–5★ (chống đánh giá trùng lặp bằng khóa chính cặp) |
