"""PostgreSQL Model (psycopg) cho M4: Tài liệu Học tập & Truyền tệp (Huy).
Bảng sở hữu trong 18 bảng tinh gọn: MonHoc, TaiLieu, DanhGiaTaiLieu.
"""
from __future__ import annotations

import threading
import time

import psycopg
from psycopg.rows import dict_row

from src.Shared.config.db import get_conn, get_database_url

TABLES = ["MonHoc", "TaiLieu", "DanhGiaTaiLieu"]

_SUBJ_CACHE_LOCK = threading.Lock()
_SUBJ_CACHE: tuple[list[dict], float] | None = None
_SUBJ_CACHE_TTL = 30.0


def invalidate_subjects_cache() -> None:
    global _SUBJ_CACHE
    with _SUBJ_CACHE_LOCK:
        _SUBJ_CACHE = None


def get_module_health() -> dict:
    return {
        "module": "M4",
        "owner": "Huy",
        "tables": TABLES,
        "db_configured": bool(get_database_url()),
    }


# =========================================================================
# QUẢN LÝ MÔN HỌC (MonHoc)
# =========================================================================

def list_subjects(ma_truong: int | None = None, search: str = "") -> list[dict]:
    """Lấy danh sách các môn học đang mở kèm bộ lọc mã trường và tìm kiếm tên."""
    global _SUBJ_CACHE
    unfiltered = ma_truong is None and not search.strip()
    if unfiltered:
        now = time.monotonic()
        with _SUBJ_CACHE_LOCK:
            if _SUBJ_CACHE is not None and (now - _SUBJ_CACHE[1]) < _SUBJ_CACHE_TTL:
                return [dict(r) for r in _SUBJ_CACHE[0]]

    clauses = ["\"TrangThai\" = 'DangMo'"]
    params: list[object] = []

    if ma_truong is not None:
        clauses.append('"MaTruong" = %s')
        params.append(ma_truong)

    if search.strip():
        clauses.append('("TenMonHoc" ILIKE %s OR "KyHieuMonHoc" ILIKE %s)')
        pattern = f"%{search.strip()}%"
        params.extend([pattern, pattern])

    where_sql = " AND ".join(clauses)
    query = f"""
        SELECT "MaMonHoc", "MaTruong", "KyHieuMonHoc", "TenMonHoc", "SoTinChi", "TrangThai"
        FROM "MonHoc"
        WHERE {where_sql}
        ORDER BY "TenMonHoc" ASC
    """
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(query, tuple(params))
        rows = list(cur.fetchall())
    if unfiltered:
        with _SUBJ_CACHE_LOCK:
            _SUBJ_CACHE = ([dict(r) for r in rows], time.monotonic())
    return rows


def get_subject_by_id(ma_mon_hoc: int) -> dict | None:
    """Lấy thông tin chi tiết một môn học theo ID."""
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT "MaMonHoc", "MaTruong", "KyHieuMonHoc", "TenMonHoc", "SoTinChi", "TrangThai"
            FROM "MonHoc"
            WHERE "MaMonHoc" = %s
            """,
            (ma_mon_hoc,),
        )
        return cur.fetchone()


def get_subject_by_code(ky_hieu: str) -> dict | None:
    """Tìm môn học theo ký hiệu/mã môn (duy nhất)."""
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT "MaMonHoc", "MaTruong", "KyHieuMonHoc", "TenMonHoc", "SoTinChi", "TrangThai"
            FROM "MonHoc"
            WHERE "KyHieuMonHoc" = %s
            """,
            (ky_hieu.strip(),),
        )
        return cur.fetchone()


def get_community_by_id(ma_cong_dong: int) -> dict | None:
    """Kiểm tra cộng đồng tồn tại và đang hoạt động."""
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT "MaCongDong", "TenCongDong", "CapDo", "TrangThai"
            FROM "CongDong"
            WHERE "MaCongDong" = %s AND "TrangThai" = 'DangHoatDong'
            """,
            (ma_cong_dong,),
        )
        return cur.fetchone()


def create_subject(
    ma_truong: int,
    ky_hieu: str,
    ten_mon_hoc: str,
    so_tin_chi: int = 3,
    trang_thai: str = "DangMo",
) -> dict:
    """Tạo mới một môn học trong CSDL."""
    with get_conn() as conn, conn.cursor() as cur:
        try:
            cur.execute(
                """
                INSERT INTO "MonHoc" ("MaTruong", "KyHieuMonHoc", "TenMonHoc", "SoTinChi", "TrangThai")
                VALUES (%s, %s, %s, %s, %s)
                RETURNING "MaMonHoc", "MaTruong", "KyHieuMonHoc", "TenMonHoc", "SoTinChi", "TrangThai"
                """,
                (ma_truong, ky_hieu.strip(), ten_mon_hoc.strip(), so_tin_chi, trang_thai),
            )
            row = cur.fetchone()
            conn.commit()
            invalidate_subjects_cache()
            return row
        except psycopg.errors.Error as exc:
            conn.rollback()
            raise ValueError(str(exc)) from exc


# =========================================================================
# QUẢN LÝ TÀI LIỆU (TaiLieu)
# =========================================================================

def create_document(
    ma_nguoi_dung: int,
    ma_mon_hoc: int,
    ma_cong_dong: int,
    tieu_de: str,
    mo_ta: str,
    ten_tep: str,
    duong_dan_tep: str,
    kich_thuoc_byte: int,
    trang_thai: str = "CongBo",
) -> dict:
    """Thêm tài liệu học tập mới vào CSDL."""
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO "TaiLieu" (
                "MaNguoiDung", "MaMonHoc", "MaCongDong", "TieuDe", "MoTa",
                "TenTep", "DuongDanTep", "KichThuocByte", "SoLuotTai", "DiemDanhGiaTB",
                "TrangThai", "NgayTao"
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 0, 0.00, %s, NOW())
            RETURNING "MaTaiLieu", "MaNguoiDung", "MaMonHoc", "MaCongDong", "TieuDe", "MoTa",
                      "TenTep", "DuongDanTep", "KichThuocByte", "SoLuotTai", "DiemDanhGiaTB",
                      "TrangThai", "NgayTao"
            """,
            (
                ma_nguoi_dung, ma_mon_hoc, ma_cong_dong, tieu_de.strip(), mo_ta.strip(),
                ten_tep.strip(), duong_dan_tep.strip(), kich_thuoc_byte, trang_thai,
            ),
        )
        conn.commit()
        return cur.fetchone()


def get_document_by_id(ma_tai_lieu: int) -> dict | None:
    """Lấy chi tiết tài liệu kèm thông tin môn học và người đăng."""
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT tl."MaTaiLieu", tl."MaNguoiDung", tl."MaMonHoc", tl."MaCongDong",
                   tl."TieuDe", tl."MoTa", tl."TenTep", tl."DuongDanTep", tl."KichThuocByte",
                   tl."SoLuotTai", tl."DiemDanhGiaTB", tl."TrangThai", tl."NgayTao",
                   mh."TenMonHoc", mh."KyHieuMonHoc",
                   nd."HoTen" AS "TenNguoiDang", nd."Email" AS "EmailNguoiDang",
                   cd."TenCongDong"
            FROM "TaiLieu" tl
            JOIN "MonHoc" mh ON tl."MaMonHoc" = mh."MaMonHoc"
            JOIN "NguoiDung" nd ON tl."MaNguoiDung" = nd."MaNguoiDung"
            JOIN "CongDong" cd ON tl."MaCongDong" = cd."MaCongDong"
            WHERE tl."MaTaiLieu" = %s
            """,
            (ma_tai_lieu,),
        )
        return cur.fetchone()


def list_documents(
    keyword: str = "",
    ma_mon_hoc: int | None = None,
    ma_cong_dong: int | None = None,
    limit: int = 20,
    offset: int = 0,
) -> tuple[list[dict], int]:
    """Tìm kiếm và phân trang tài liệu theo môn học, cộng đồng và từ khóa."""
    clauses = ["tl.\"TrangThai\" = 'CongBo'"]
    params: list[object] = []

    if ma_mon_hoc is not None:
        clauses.append('tl."MaMonHoc" = %s')
        params.append(ma_mon_hoc)

    if ma_cong_dong is not None:
        clauses.append('tl."MaCongDong" = %s')
        params.append(ma_cong_dong)

    if keyword.strip():
        clauses.append('(tl."TieuDe" ILIKE %s OR tl."MoTa" ILIKE %s OR tl."TenTep" ILIKE %s)')
        p = f"%{keyword.strip()}%"
        params.extend([p, p, p])

    where_sql = " AND ".join(clauses)

    count_query = f"""
        SELECT COUNT(*)::int AS total
        FROM "TaiLieu" tl
        WHERE {where_sql}
    """

    data_query = f"""
        SELECT tl."MaTaiLieu", tl."MaNguoiDung", tl."MaMonHoc", tl."MaCongDong",
               tl."TieuDe", tl."MoTa", tl."TenTep", tl."DuongDanTep", tl."KichThuocByte",
               tl."SoLuotTai", tl."DiemDanhGiaTB", tl."TrangThai", tl."NgayTao",
               mh."TenMonHoc", mh."KyHieuMonHoc",
               nd."HoTen" AS "TenNguoiDang", cd."TenCongDong"
        FROM "TaiLieu" tl
        JOIN "MonHoc" mh ON tl."MaMonHoc" = mh."MaMonHoc"
        JOIN "NguoiDung" nd ON tl."MaNguoiDung" = nd."MaNguoiDung"
        JOIN "CongDong" cd ON tl."MaCongDong" = cd."MaCongDong"
        WHERE {where_sql}
        ORDER BY tl."NgayTao" DESC
        LIMIT %s OFFSET %s
    """

    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(count_query, tuple(params))
        total = cur.fetchone()["total"]

        cur.execute(data_query, tuple(params + [limit, offset]))
        rows = list(cur.fetchall())

    return rows, total


def increment_download_count(ma_tai_lieu: int) -> int:
    """Tăng số lượt tải (SoLuotTai) lên 1 và trả về số lượt tải mới."""
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """
            UPDATE "TaiLieu"
            SET "SoLuotTai" = "SoLuotTai" + 1
            WHERE "MaTaiLieu" = %s
            RETURNING "SoLuotTai"
            """,
            (ma_tai_lieu,),
        )
        conn.commit()
        row = cur.fetchone()
        return row["SoLuotTai"] if row else 0


def delete_document(ma_tai_lieu: int) -> bool:
    """Xóa tài liệu và các đánh giá liên quan."""
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute('DELETE FROM "DanhGiaTaiLieu" WHERE "MaTaiLieu" = %s', (ma_tai_lieu,))
        cur.execute('DELETE FROM "TaiLieu" WHERE "MaTaiLieu" = %s', (ma_tai_lieu,))
        conn.commit()
        return cur.rowcount > 0


# =========================================================================
# QUẢN LÝ ĐÁNH GIÁ (DanhGiaTaiLieu)
# =========================================================================

def has_user_rated(ma_tai_lieu: int, ma_nguoi_dung: int) -> bool:
    """Kiểm tra người dùng đã đánh giá tài liệu này trước đó chưa."""
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT 1 FROM "DanhGiaTaiLieu"
            WHERE "MaTaiLieu" = %s AND "MaNguoiDung" = %s
            """,
            (ma_tai_lieu, ma_nguoi_dung),
        )
        return cur.fetchone() is not None


def get_user_rating(ma_tai_lieu: int, ma_nguoi_dung: int) -> dict | None:
    """Lấy bản ghi đánh giá của người dùng cho tài liệu."""
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT "MaTaiLieu", "MaNguoiDung", "Diem", "NhanXet", "NgayDanhGia"
            FROM "DanhGiaTaiLieu"
            WHERE "MaTaiLieu" = %s AND "MaNguoiDung" = %s
            """,
            (ma_tai_lieu, ma_nguoi_dung),
        )
        return cur.fetchone()


def add_rating(
    ma_tai_lieu: int,
    ma_nguoi_dung: int,
    diem: int,
    nhan_xet: str = "",
) -> dict:
    """Thêm đánh giá mới (1–5 sao). Ràng buộc UNIQUE(MaTaiLieu, MaNguoiDung)."""
    with get_conn() as conn, conn.cursor() as cur:
        try:
            cur.execute(
                """
                INSERT INTO "DanhGiaTaiLieu" ("MaTaiLieu", "MaNguoiDung", "Diem", "NhanXet", "NgayDanhGia")
                VALUES (%s, %s, %s, %s, NOW())
                RETURNING "MaTaiLieu", "MaNguoiDung", "Diem", "NhanXet", "NgayDanhGia"
                """,
                (ma_tai_lieu, ma_nguoi_dung, diem, nhan_xet.strip()),
            )
            row = cur.fetchone()
            conn.commit()
            invalidate_subjects_cache()
            return row
        except psycopg.errors.UniqueViolation as exc:
            conn.rollback()
            raise ValueError("DUPLICATE_RATING") from exc
        except psycopg.errors.Error as exc:
            conn.rollback()
            raise ValueError(str(exc)) from exc


def recalculate_average_rating(ma_tai_lieu: int) -> float:
    """Tính toán lại điểm trung bình từ bảng DanhGiaTaiLieu và cập nhật vào TaiLieu."""
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT COALESCE(ROUND(AVG("Diem")::numeric, 2), 0.00) AS avg_score
            FROM "DanhGiaTaiLieu"
            WHERE "MaTaiLieu" = %s
            """,
            (ma_tai_lieu,),
        )
        avg_score = float(cur.fetchone()["avg_score"])

        cur.execute(
            """
            UPDATE "TaiLieu"
            SET "DiemDanhGiaTB" = %s
            WHERE "MaTaiLieu" = %s
            """,
            (avg_score, ma_tai_lieu),
        )
        conn.commit()
        return avg_score


def list_document_ratings(ma_tai_lieu: int, limit: int = 50) -> list[dict]:
    """Lấy danh sách các nhận xét, đánh giá của một tài liệu."""
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT dg."MaTaiLieu", dg."MaNguoiDung", dg."Diem", dg."NhanXet", dg."NgayDanhGia",
                   nd."HoTen" AS "TenNguoiDanhGia", nd."AnhDaiDien"
            FROM "DanhGiaTaiLieu" dg
            JOIN "NguoiDung" nd ON dg."MaNguoiDung" = nd."MaNguoiDung"
            WHERE dg."MaTaiLieu" = %s
            ORDER BY dg."NgayDanhGia" DESC
            LIMIT %s
            """,
            (ma_tai_lieu, limit),
        )
        return list(cur.fetchall())
