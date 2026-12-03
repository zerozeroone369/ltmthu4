"""Ngoại lệ nghiệp vụ nội bộ cho hệ thống Standalone TCP Client–Server StudentLife.

Thay thế hoàn toàn ngoại lệ Web/HTTP bằng lớp ngoại lệ Python thuần kèm mã trạng thái
(ví dụ: 400 Dữ liệu không hợp lệ, 401 Chưa xác thực, 403 Không đủ quyền, 404 Không tìm thấy, 409 Trùng lặp).
"""
from __future__ import annotations


class AppError(Exception):
    """Ngoại lệ ứng dụng trả về cho Client trong gói tin phản hồi TCP."""

    def __init__(self, status_code: int = 400, detail: str = "Yêu cầu không hợp lệ.") -> None:
        self.status_code = int(status_code)
        self.code = self.status_code
        self.detail = str(detail)
        super().__init__(self.detail)
