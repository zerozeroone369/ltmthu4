# M06 — Nhóm học tập (Study Groups)

- **Thành viên sở hữu (End-to-End):** Bảo (*Full-stack Module*)
- **Thư mục MVC:** `src/Modules/M06_NhomHoc__Bao`
- **Giao thức:** Gói tin chuỗi TCP (`KIND_STR = b'S'`) + đẩy thông báo TCP Realtime
- **Bảng PostgreSQL:** `NhomHoc`, `ThanhVienNhom`

## Tập lệnh TCP (`M06.*`)

- `M06.STATUS` — Kiểm tra trạng thái module M06.
- `M06.META` — Lấy danh mục môn học (`MonHoc`) và cộng đồng (`CongDong`).
- `M06.GROUP_CREATE` — Tạo nhóm học mới (người tạo tự động thành `TruongNhom`).
- `M06.GROUP_SEARCH` — Tìm kiếm & lọc nhóm (`q`, `ma_mon_hoc`, `ma_cong_dong`, `trang_thai`, `only_mine`).
- `M06.GROUP_DETAIL` — Xem chi tiết nhóm, danh sách thành viên và đơn chờ duyệt.
- `M06.GROUP_JOIN` — Gửi đơn xin gia nhập nhóm.
- `M06.GROUP_REVIEW_REQUEST` — Trưởng nhóm duyệt (`DaThamGia`) hoặc từ chối (`TuChoi`) đơn.
- `M06.GROUP_UPDATE_CAPACITY` — Cập nhật sĩ số tối đa (`2..200`).
- `M06.GROUP_TRANSFER_LEAVE` — Rời nhóm hoặc bàn giao Trưởng nhóm trước khi rời.
- `M06.GROUP_REMOVE_MEMBER` — Trưởng nhóm mời thành viên ra khỏi nhóm.
- `M06.GROUP_DISBAND` — Giải tán và đóng nhóm vĩnh viễn.
