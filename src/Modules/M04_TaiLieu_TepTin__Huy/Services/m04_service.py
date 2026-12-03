"""Nghiệp vụ (Service) cho M4: Tài liệu Học tập & Truyền tệp (Huy).
Xử lý:
- Kiểm tra định dạng (PDF/DOCX/...) và kiểm duyệt dung lượng <= 20 MB (NFR-05, TC-12, TC-13).
- Lưu trữ tệp an toàn và đồng bộ metadata vào bảng TaiLieu.
- Tải về tệp nguyên vẹn, tăng bộ đếm lượt tải SoLuotTai (FR-04).
- Đánh giá 1-5 sao, chống đánh giá trùng lặp (TC-14) và tính lại điểm trung bình DiemDanhGiaTB.
"""
from __future__ import annotations

import os
import shutil
import uuid
from pathlib import Path
from typing import BinaryIO

from src.Shared.errors import AppError

from ..Models import m04_model as model

# Thư mục lưu tệp tải lên
UPLOAD_DIR = Path("uploads/documents")
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

# Giới hạn kích thước tệp: tối đa 20 MB (NFR-05)
MAX_FILE_SIZE_BYTES = 20 * 1024 * 1024  # 20 MB

# Định dạng tệp cho phép
ALLOWED_EXTENSIONS = {
    ".pdf", ".docx", ".doc", ".pptx", ".ppt",
    ".xlsx", ".xls", ".txt", ".zip", ".rar",
    ".png", ".jpg", ".jpeg",
}


def validate_file_format_and_size(filename: str, file_size: int) -> str:
    """Kiểm tra định dạng hợp lệ và dung lượng không vượt quá 20MB."""
    ext = Path(filename).suffix.lower()
    if not ext or ext not in ALLOWED_EXTENSIONS:
        raise AppError(
            status_code=400,
            detail=f"Định dạng tệp '{ext}' không được hỗ trợ. Vui lòng tải lên tệp PDF, DOCX hoặc tài liệu học tập.",
        )

    if file_size <= 0:
        raise AppError(status_code=400, detail="Tệp rỗng không có nội dung.")

    if file_size > MAX_FILE_SIZE_BYTES:
        raise AppError(
            status_code=400,
            detail=f"Dung lượng tệp ({file_size / (1024 * 1024):.2f} MB) vượt quá giới hạn tối đa 20 MB.",
        )

    return ext


def save_uploaded_file(file_obj: BinaryIO, original_filename: str) -> tuple[str, str, int]:
    """Lưu tệp vào thư mục uploads/documents và trả về (ten_tep, duong_dan_tep, kich_thuoc)."""
    safe_name = Path(original_filename).name.strip() or "upload.bin"
    unique_name = f"{uuid.uuid4().hex[:12]}_{safe_name.replace(' ', '_')}"
    target_path = UPLOAD_DIR / unique_name

    file_obj.seek(0, os.SEEK_END)
    size = file_obj.tell()
    file_obj.seek(0)

    validate_file_format_and_size(safe_name, size)

    with open(target_path, "wb") as out_f:
        shutil.copyfileobj(file_obj, out_f)

    # Đường dẫn lưu dạng tương đối chuẩn hóa
    rel_path = str(target_path).replace("\\", "/")
    return safe_name, rel_path, size


def upload_document(
    user_id: int,
    ma_mon_hoc: int,
    ma_cong_dong: int,
    tieu_de: str,
    mo_ta: str,
    file_obj: BinaryIO,
    filename: str,
) -> dict:
    """Xử lý tải lên tài liệu học tập mới."""
    if not tieu_de.strip():
        raise AppError(status_code=400, detail="Tiêu đề tài liệu không được để trống.")

    # Kiểm tra môn học tồn tại
    subject = model.get_subject_by_id(ma_mon_hoc)
    if not subject:
        raise AppError(status_code=404, detail="Môn học không tồn tại trong hệ thống.")

    # Kiểm tra cộng đồng tồn tại trước khi ghi tệp ra đĩa
    community = model.get_community_by_id(ma_cong_dong)
    if not community:
        raise AppError(status_code=404, detail="Cộng đồng không tồn tại hoặc đã ngừng hoạt động.")

    original_name, rel_path, size = save_uploaded_file(file_obj, filename)

    try:
        doc = model.create_document(
            ma_nguoi_dung=user_id,
            ma_mon_hoc=ma_mon_hoc,
            ma_cong_dong=ma_cong_dong,
            tieu_de=tieu_de,
            mo_ta=mo_ta,
            ten_tep=original_name,
            duong_dan_tep=rel_path,
            kich_thuoc_byte=size,
        )
    except Exception:
        Path(rel_path).unlink(missing_ok=True)
        raise
    return doc


def search_documents(
    keyword: str = "",
    ma_mon_hoc: int | None = None,
    ma_cong_dong: int | None = None,
    limit: int = 20,
    offset: int = 0,
) -> dict:
    """Tìm kiếm tài liệu có phân trang và bộ lọc."""
    items, total = model.list_documents(
        keyword=keyword,
        ma_mon_hoc=ma_mon_hoc,
        ma_cong_dong=ma_cong_dong,
        limit=limit,
        offset=offset,
    )
    return {
        "items": items,
        "total": total,
        "limit": limit,
        "offset": offset,
    }


def get_document_detail(document_id: int, user_id: int | None = None) -> dict:
    """Lấy thông tin chi tiết tài liệu kèm trạng thái đánh giá của user hiện tại."""
    doc = model.get_document_by_id(document_id)
    if not doc or doc.get("TrangThai") != "CongBo":
        raise AppError(status_code=404, detail="Không tìm thấy tài liệu yêu cầu.")

    ratings = model.list_document_ratings(document_id)
    user_rating = None
    if user_id:
        user_rating = model.get_user_rating(document_id, user_id)

    return {
        "document": doc,
        "ratings": ratings,
        "user_rating": user_rating,
    }


def prepare_download(document_id: int) -> tuple[str, str, int]:
    """Kiểm tra và chuẩn bị đường dẫn tệp để tải về, đồng thời tăng lượt tải SoLuotTai."""
    doc = model.get_document_by_id(document_id)
    if not doc or doc.get("TrangThai") != "CongBo":
        raise AppError(status_code=404, detail="Tài liệu không tồn tại.")

    file_path = Path(doc["DuongDanTep"])
    if not file_path.exists():
        # Thử tìm trong thư mục uploads/documents
        alt_path = UPLOAD_DIR / file_path.name
        if alt_path.exists():
            file_path = alt_path
        else:
            raise AppError(status_code=404, detail="Tệp tin vật lý không tồn tại trên máy chủ.")

    new_downloads = model.increment_download_count(document_id)
    return str(file_path), doc["TenTep"], new_downloads


def rate_document(
    document_id: int,
    user_id: int,
    score: int,
    comment: str = "",
) -> dict:
    """Đánh giá tài liệu (1-5 sao). Chống đánh giá 2 lần (TC-14)."""
    if score < 1 or score > 5:
        raise AppError(status_code=400, detail="Điểm đánh giá phải trong khoảng từ 1 đến 5 sao.")

    doc = model.get_document_by_id(document_id)
    if not doc or doc.get("TrangThai") != "CongBo":
        raise AppError(status_code=404, detail="Tài liệu không tồn tại.")

    if doc.get("MaNguoiDung") is not None and int(doc["MaNguoiDung"]) == int(user_id):
        raise AppError(
            status_code=400,
            detail="Bạn không thể tự đánh giá tài liệu do chính mình tải lên.",
        )

    # Kiểm tra trùng lặp đánh giá (TC-14: Đánh giá tài liệu hai lần -> Bị chặn theo quy tắc duy nhất)
    if model.has_user_rated(document_id, user_id):
        raise AppError(
            status_code=400,
            detail="Bạn đã đánh giá tài liệu này rồi. Mỗi người dùng chỉ được đánh giá 1 lần.",
        )

    try:
        rating = model.add_rating(document_id, user_id, score, comment)
    except ValueError as exc:
        if "DUPLICATE_RATING" in str(exc):
            raise AppError(
                status_code=400,
                detail="Bạn đã đánh giá tài liệu này rồi. Mỗi người dùng chỉ được đánh giá 1 lần.",
            ) from exc
        raise AppError(status_code=400, detail=f"Không thể lưu đánh giá: {exc}") from exc
    avg_score = model.recalculate_average_rating(document_id)

    return {
        "rating": rating,
        "new_average_score": avg_score,
    }


def delete_document(
    document_id: int,
    user_id: int,
    user_role: str = "SinhVien",
) -> dict:
    """Xóa mềm tài liệu (chỉ tác giả đăng tải hoặc Quản trị viên)."""
    doc = model.get_document_by_id(document_id)
    if not doc or doc.get("TrangThai") != "CongBo":
        raise AppError(status_code=404, detail="Không tìm thấy tài liệu yêu cầu.")
    is_owner = doc.get("MaNguoiDung") is not None and int(doc["MaNguoiDung"]) == int(user_id)
    is_admin = user_role == "QuanTriVien"
    if not is_owner and not is_admin:
        raise AppError(status_code=403, detail="Chỉ người đăng tải hoặc Quản trị viên mới có quyền xóa tài liệu này.")
    ok = model.delete_document(document_id)
    if not ok:
        raise AppError(status_code=404, detail="Không tìm thấy tài liệu để xóa.")
    return {"ok": True, "message": f"Đã xóa tài liệu #{document_id}."}


def list_subjects(ma_truong: int | None = None, search: str = "") -> list[dict]:
    """Danh mục môn học phục vụ chọn môn khi upload/tìm kiếm."""
    return model.list_subjects(ma_truong=ma_truong, search=search)


def create_subject(
    ma_truong: int,
    ky_hieu: str,
    ten_mon_hoc: str,
    so_tin_chi: int = 3,
) -> dict:
    """Thêm môn học mới nếu chưa tồn tại."""
    existing = model.get_subject_by_code(ky_hieu)
    if existing:
        raise AppError(status_code=400, detail=f"Môn học có ký hiệu '{ky_hieu}' đã tồn tại.")

    try:
        return model.create_subject(
            ma_truong=ma_truong,
            ky_hieu=ky_hieu,
            ten_mon_hoc=ten_mon_hoc,
            so_tin_chi=so_tin_chi,
        )
    except ValueError as exc:
        raise AppError(status_code=400, detail=f"Không thể tạo môn học: {exc}") from exc
