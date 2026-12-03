# M09 — Nhắn tin Realtime & Thông báo (TCP Realtime Stream)

- **Phụ trách:** Thái (UI Lead)
- **MVC:** `Models/m09_model.py` → `Controllers/m09_controller.py` → `Views/m09_view.py`
- **CSDL:** `"TinNhan"`, `"ThongBao"` (kiểm tra quyền qua `"NguoiDung"`, `"KetBan"`, `"NhomHoc"`, `"ThanhVienNhom"`)
- **Giao thức:** Hoàn toàn chạy trên **TCP Socket (`AF_INET, SOCK_STREAM`)** — kết hợp lệnh chuỗi (`M09.*`) và kênh **TCP Realtime hai chiều bền vững (`TCPRealtimeStream`: `STREAM_AUTH` / `STREAM_DATA` / `EVENT`)**, không dùng WebSocket hay HTTP.

## Tập lệnh TCP & Sự kiện kênh Realtime

| Lệnh / Sự kiện | Mô tả |
| :--- | :--- |
| `M09.STATUS` | Kiểm tra trạng thái module M09 |
| `M09.CHAT_HISTORY` | Tải lịch sử tin nhắn 1–1 (`recipient_id`) hoặc nhóm (`group_id`) |
| `M09.CHAT_SEND` | Gửi tin nhắn qua gói lệnh chuỗi TCP (dự phòng khi kênh stream đang kết nối lại) |
| `M09.NOTIF_LIST` | Lấy danh sách thông báo của tài khoản hiện tại |
| `M09.NOTIF_READ` | Đánh dấu đã đọc thông báo |
| `STREAM_AUTH` → `EVENT` | Xác thực JWT trên kênh TCP bền vững, nhận sự kiện `connected`, `presence` (Online/Offline), `typing` (Đang nhập...), `chat_message`, `ack`, `notification` |
