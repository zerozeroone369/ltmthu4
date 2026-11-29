# M09 — Nhắn tin Realtime & Thông báo

- **Phụ trách:** Thái (UI Lead)
- **MVC:** `Models/m09_model.py` → `Controllers/m09_controller.py` → `Views/m09_view.py`
- **CSDL:** `"TinNhan"`, `"ThongBao"`; kiểm tra quyền qua `"NguoiDung"`, `"KetBan"`, `"NhomHoc"`, `"ThanhVienNhom"`.
- **Xác thực:** REST và `/ws` đều yêu cầu JWT hợp lệ. WebSocket nhận `Authorization: Bearer <JWT>`; ID tài khoản luôn lấy từ JWT, không nhận `user_id` do client tự khai.

## API

| Method | Path | Mô tả |
|---|---|---|
| `GET` | `/api/m09/chat/history?recipient_id=12&limit=50` | Lịch sử chat 1-1; chỉ định đúng một trong `recipient_id` hoặc `group_id`. |
| `POST` | `/api/m09/chat/send` | Gửi tin nhắn qua HTTP nếu WebSocket chưa kết nối. |
| `GET` | `/api/m09/notifications?unread_only=true&limit=50` | Hộp thư thông báo của tài khoản hiện tại. |
| `PUT` | `/api/m09/notifications/{notification_id}/read` | Đánh dấu đã đọc, chỉ tác động thông báo thuộc người gọi. |
| `WS` | `/ws` | Nhận/gửi sự kiện chat và nhận thông báo realtime. |

Payload gửi chat:

```json
{"recipient_id": 12, "content": "Chào bạn"}
```

hoặc:

```json
{"group_id": 4, "content": "Tối nay mình học chương 3 nhé"}
```

WebSocket client gửi:

```json
{"event": "chat_message", "payload": {"recipient_id": 12, "content": "Chào bạn"}}
```

Server trả `ack` cho người gửi và phát `chat_message` tới các tài khoản đích đang online. Chat nhóm chỉ cho thành viên có `"ThanhVienNhom"."TrangThai" = 'DaThamGia'`. Tin được lưu trước khi phát nên người offline vẫn lấy được lịch sử khi đăng nhập lại. Với chat 1-1, khi tải lịch sử, tin nhận được của người gọi được đánh dấu `"DaDoc" = TRUE`. Schema chỉ có một cột `DaDoc` cho tin nhóm nên không biểu diễn trạng thái đã đọc riêng của từng thành viên.

Sự kiện thông báo có dạng:

```json
{"event": "notification", "payload": {"MaThongBao": 9, "NoiDung": "Có bình luận mới"}}
```

Thông báo được ghi vào `"ThongBao"` trước khi đẩy; nếu người nhận offline, thông báo vẫn còn trong hộp thư. Controller của module khác gọi `send_notification(recipient_id, actor_id, notification_type, content, link=None)` từ controller M09 để lưu và phát thông báo. `src/Shared/middlewares/realtime_helper.py::send_notification()` là primitive push WebSocket; không gọi primitive này thay cho hàm M09 nếu cần lưu hộp thư.

## Desktop View

`Module09View` có chat người dùng/nhóm, tải lịch sử, gửi qua WebSocket (fallback REST), danh sách thông báo và thao tác đánh dấu đã đọc. WebSocket/HTTP chạy trong thread nền; các sự kiện được chuyển về giao diện qua queue và `after()`. Mất kết nối sẽ hiển thị trạng thái và tự thử kết nối lại; token hoặc quyền không hợp lệ được báo rõ.

## Lưu ý vận hành

- Cài `websockets>=13.1` để dùng synchronous client trong thread nền của Tkinter.
- Chạy schema trước khi dùng; các câu truy vấn đều dùng tham số `%s`.
- Tin nhắn 1-1 bị từ chối nếu một trong hai chiều đang có quan hệ `DaChan`. Chat nhóm cũng bị từ chối nếu người gửi có quan hệ chặn với thành viên nhóm để tránh phát nội dung tới phía bị chặn.
- Chạy nhiều worker Uvicorn/Render instance cần Redis hoặc broker dùng chung thay cho registry WebSocket trong bộ nhớ; `ConnectionManager` hiện chỉ phân phối trong một process.
