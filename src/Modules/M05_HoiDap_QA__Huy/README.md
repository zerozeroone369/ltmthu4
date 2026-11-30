# M5 — Hỏi đáp Học thuật (Q&A & Upvote)

- **Thành viên sở hữu (End-to-End):** **Hoàng Gia Huy** (*Full-stack Module*)
- **Thư mục MVC:** `src/Modules/M05_HoiDap_QA__Huy`
- **Ngôn ngữ & Công nghệ:** Python 3 (FastAPI Controller + PostgreSQL `psycopg` Model + Tkinter Desktop View)
- **Bảng PostgreSQL (trong 18 bảng tinh gọn):** `CauHoi`, `CauTraLoi`, `BinhChonCauTraLoi` (liên kết `MonHoc`, `NguoiDung`, `CongDong`, `ThongBao`)

---

## 1. Danh sách Endpoints REST API

| Phương thức | Đường dẫn | Quyền hạn | Mô tả chức năng |
|---|---|---|---|
| `GET` | `/api/m05/status` | Công khai | Kiểm tra tình trạng kết nối DB & thông tin module M05 |
| `GET` | `/api/m05/questions` | Công khai | Tra cứu câu hỏi theo môn học, từ khóa, thẻ hashtags, trạng thái |
| `POST` | `/api/m05/questions` | SinhVien (JWT) | Đặt câu hỏi học thuật mới gắn liền với một môn học cụ thể |
| `GET` | `/api/m05/questions/{id}` | Công khai | Xem chi tiết câu hỏi & danh sách câu trả lời xếp theo vote |
| `POST` | `/api/m05/questions/{id}/answers` | SinhVien (JWT) | Gửi câu trả lời và tự động gửi thông báo tới tác giả câu hỏi |
| `POST` | `/api/m05/answers/{id}/upvote` | SinhVien (JWT) | Bấm Upvote câu trả lời hữu ích (ràng buộc `UNIQUE` chống vote 2 lần) |
| `PUT` | `/api/m05/answers/{id}/correct` | Chủ hỏi / Admin | Chốt đáp án đúng, tự động ghim lên đầu và đổi trạng thái câu hỏi |

---

## 2. Đáp ứng Yêu cầu & Test Cases trong Báo cáo Đồ án

- **FR-05 (Hỏi đáp học thuật):**
  - **TC-15 (Đặt câu hỏi và trả lời):** Sinh viên đặt câu hỏi gắn liền với môn học; sinh viên khác gửi câu trả lời thì chủ câu hỏi nhận được thông báo thời gian thực qua WebSocket & bảng `ThongBao`.
  - **TC-16 (Vote câu trả lời hai lần):** Kiểm soát bằng ràng buộc duy nhất `UNIQUE(MaCauTraLoi, MaNguoiDung)` trong bảng `BinhChonCauTraLoi`. Nếu người dùng cố tình gửi vote lần thứ hai, máy chủ chặn lại và trả về lỗi `HTTP 400 Bad Request`.
  - **TC-17 (Người không có quyền chốt đáp án):** Chỉ tác giả câu hỏi (`MaNguoiDung`) hoặc Quản trị viên (`QuanTriVien`) mới có quyền chốt đáp án đúng. Người khác gọi API này sẽ bị từ chối với mã lỗi `HTTP 403 Forbidden`.

---

## 3. Kiến trúc Modular MVC

1. **Model (`Models/m05_model.py`):**
   - Quản lý 3 bảng cốt lõi: `CauHoi` (kèm `TheTuKhoa`, `DaGiaiQuyet`), `CauTraLoi` (kèm `SoUpvote`, `LaCauTraLoiDung`), `BinhChonCauTraLoi`.
   - Hỗ trợ thêm bản ghi thông báo vào bảng `ThongBao`.
2. **Service (`Services/m05_service.py`):**
   - Kiểm tra môn học tồn tại trước khi tạo câu hỏi.
   - Chuẩn hóa hashtags thẻ từ khóa (#Socket, #SQL, #Python).
   - Kiểm tra quyền sở hữu câu hỏi trước khi cho phép chốt đáp án đúng.
   - Bắn thông báo thời gian thực (`realtime_helper.manager`).
3. **Controller (`Controllers/m05_controller.py`):**
   - Định tuyến API JSON theo chuẩn RESTful với FastAPI.
   - Xác thực người dùng qua JWT `verify_token`.
4. **View Desktop (`Views/m05_view.py`):**
   - Giao diện Tkinter với layout 2 tầng: Danh sách câu hỏi phía trên và Chi tiết thảo luận/câu trả lời phía dưới.
   - Hỗ trợ xem trực quan đáp án đúng, số lượng Upvotes, và thao tác một chạm trên Desktop.
