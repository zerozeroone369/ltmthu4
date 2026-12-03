# M05 — Hỏi đáp Học thuật (Q&A & Upvote)

- **Thành viên sở hữu (End-to-End):** Hoàng Gia Huy (*Full-stack Module*)
- **Thư mục MVC:** `src/Modules/M05_HoiDap_QA__Huy`
- **Giao thức:** Gói tin chuỗi TCP (`KIND_STR = b'S'`) + đẩy thông báo realtime qua `TCPConnectionManager`
- **Bảng PostgreSQL:** `CauHoi`, `CauTraLoi`, `BinhChonCauTraLoi`

## Tập lệnh TCP (`M05.*`)

| Lệnh TCP | Quyền hạn | Mô tả |
| :--- | :--- | :--- |
| `M05.STATUS` | Công khai | Kiểm tra trạng thái module M05 |
| `M05.QUESTION_LIST` | Công khai | Tra cứu câu hỏi theo môn học, từ khóa, thẻ hashtags, trạng thái |
| `M05.QUESTION_CREATE` | Đã đăng nhập | Đặt câu hỏi học thuật mới theo môn học |
| `M05.QUESTION_DETAIL` | Công khai | Xem chi tiết câu hỏi & câu trả lời sắp theo đáp án đúng / Upvote |
| `M05.ANSWER_CREATE` | Đã đăng nhập | Gửi câu trả lời & đẩy thông báo TCP tới chủ câu hỏi |
| `M05.ANSWER_UPVOTE` | Đã đăng nhập | Upvote câu trả lời hữu ích (`UNIQUE` chống vote 2 lần) |
| `M05.ANSWER_MARK_CORRECT` | Chủ hỏi / Admin | Chốt đáp án đúng & đổi trạng thái câu hỏi sang đã giải quyết |
