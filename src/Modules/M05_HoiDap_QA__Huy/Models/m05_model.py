"""PostgreSQL Model (psycopg) cho M5: Hỏi đáp Học thuật (Q&A & Upvote) (Huy).
Bảng sở hữu trong 18 bảng tinh gọn: CauHoi, CauTraLoi, BinhChonCauTraLoi.
"""
from __future__ import annotations

import psycopg
from psycopg.rows import dict_row

from src.Shared.config.db import get_conn, get_database_url

TABLES = ["CauHoi", "CauTraLoi", "BinhChonCauTraLoi"]


def get_module_health() -> dict:
    return {
        "module": "M5",
        "owner": "Huy",
        "tables": TABLES,
        "db_configured": bool(get_database_url()),
    }


# =========================================================================
# QUẢN LÝ CÂU HỎI (CauHoi)
# =========================================================================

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


def create_question(
    ma_nguoi_dung: int,
    ma_mon_hoc: int,
    ma_cong_dong: int,
    tieu_de: str,
    noi_dung: str,
    the_tu_khoa: str = "",
    trang_thai: str = "DangMo",
) -> dict:
    """Tạo mới một câu hỏi học thuật theo môn học."""
    with get_conn() as conn, conn.cursor() as cur:
        try:
            cur.execute(
                """
                INSERT INTO "CauHoi" (
                    "MaNguoiDung", "MaMonHoc", "MaCongDong", "TieuDe", "NoiDung",
                    "TheTuKhoa", "DaGiaiQuyet", "TrangThai", "NgayTao"
                )
                VALUES (%s, %s, %s, %s, %s, %s, FALSE, %s, NOW())
                RETURNING "MaCauHoi", "MaNguoiDung", "MaMonHoc", "MaCongDong", "TieuDe", "NoiDung",
                          "TheTuKhoa", "DaGiaiQuyet", "TrangThai", "NgayTao"
                """,
                (ma_nguoi_dung, ma_mon_hoc, ma_cong_dong, tieu_de.strip(), noi_dung.strip(), the_tu_khoa.strip(), trang_thai),
            )
            row = cur.fetchone()
            conn.commit()
            return row
        except psycopg.errors.Error as exc:
            conn.rollback()
            raise ValueError(str(exc)) from exc


def get_question_by_id(ma_cau_hoi: int) -> dict | None:
    """Lấy chi tiết câu hỏi kèm thông tin tác giả và môn học."""
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT ch."MaCauHoi", ch."MaNguoiDung", ch."MaMonHoc", ch."MaCongDong",
                   ch."TieuDe", ch."NoiDung", ch."TheTuKhoa", ch."DaGiaiQuyet",
                   ch."TrangThai", ch."NgayTao",
                   mh."TenMonHoc", mh."KyHieuMonHoc",
                   nd."HoTen" AS "TenTacGia", nd."Email" AS "EmailTacGia", nd."AnhDaiDien",
                   cd."TenCongDong"
            FROM "CauHoi" ch
            JOIN "MonHoc" mh ON ch."MaMonHoc" = mh."MaMonHoc"
            JOIN "NguoiDung" nd ON ch."MaNguoiDung" = nd."MaNguoiDung"
            JOIN "CongDong" cd ON ch."MaCongDong" = cd."MaCongDong"
            WHERE ch."MaCauHoi" = %s
            """,
            (ma_cau_hoi,),
        )
        return cur.fetchone()


def list_questions(
    keyword: str = "",
    the_tu_khoa: str = "",
    ma_mon_hoc: int | None = None,
    ma_cong_dong: int | None = None,
    da_giai_quyet: bool | None = None,
    limit: int = 20,
    offset: int = 0,
) -> tuple[list[dict], int]:
    """Tìm kiếm và lọc câu hỏi phân trang theo môn, từ khóa, thẻ và trạng thái."""
    clauses = ["ch.\"TrangThai\" = 'DangMo'"]
    params: list[object] = []

    if ma_mon_hoc is not None:
        clauses.append('ch."MaMonHoc" = %s')
        params.append(ma_mon_hoc)

    if ma_cong_dong is not None:
        clauses.append('ch."MaCongDong" = %s')
        params.append(ma_cong_dong)

    if da_giai_quyet is not None:
        clauses.append('ch."DaGiaiQuyet" = %s')
        params.append(da_giai_quyet)

    if the_tu_khoa.strip():
        clauses.append('ch."TheTuKhoa" ILIKE %s')
        params.append(f"%{the_tu_khoa.strip()}%")

    if keyword.strip():
        clauses.append('(ch."TieuDe" ILIKE %s OR ch."NoiDung" ILIKE %s)')
        p = f"%{keyword.strip()}%"
        params.extend([p, p])

    where_sql = " AND ".join(clauses)

    count_query = f"""
        SELECT COUNT(*)::int AS total
        FROM "CauHoi" ch
        WHERE {where_sql}
    """

    data_query = f"""
        SELECT ch."MaCauHoi", ch."MaNguoiDung", ch."MaMonHoc", ch."MaCongDong",
               ch."TieuDe", ch."NoiDung", ch."TheTuKhoa", ch."DaGiaiQuyet",
               ch."TrangThai", ch."NgayTao",
               mh."TenMonHoc", mh."KyHieuMonHoc",
               nd."HoTen" AS "TenTacGia", cd."TenCongDong",
               (SELECT COUNT(*)::int FROM "CauTraLoi" ctl WHERE ctl."MaCauHoi" = ch."MaCauHoi") AS "SoCauTraLoi"
        FROM "CauHoi" ch
        JOIN "MonHoc" mh ON ch."MaMonHoc" = mh."MaMonHoc"
        JOIN "NguoiDung" nd ON ch."MaNguoiDung" = nd."MaNguoiDung"
        JOIN "CongDong" cd ON ch."MaCongDong" = cd."MaCongDong"
        WHERE {where_sql}
        ORDER BY ch."NgayTao" DESC
        LIMIT %s OFFSET %s
    """

    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(count_query, tuple(params))
        total = cur.fetchone()["total"]

        cur.execute(data_query, tuple(params + [limit, offset]))
        rows = list(cur.fetchall())

    return rows, total


def update_question_solved(ma_cau_hoi: int, da_giai_quyet: bool = True) -> bool:
    """Cập nhật trạng thái đã giải quyết của câu hỏi."""
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """
            UPDATE "CauHoi"
            SET "DaGiaiQuyet" = %s
            WHERE "MaCauHoi" = %s
            """,
            (da_giai_quyet, ma_cau_hoi),
        )
        conn.commit()
        return cur.rowcount > 0


def delete_question(ma_cau_hoi: int) -> bool:
    """Xóa câu hỏi cùng toàn bộ câu trả lời và vote liên quan."""
    with get_conn() as conn, conn.cursor() as cur:
        # Xóa các bình chọn thuộc câu trả lời của câu hỏi
        cur.execute(
            """
            DELETE FROM "BinhChonCauTraLoi"
            WHERE "MaCauTraLoi" IN (
                SELECT "MaCauTraLoi" FROM "CauTraLoi" WHERE "MaCauHoi" = %s
            )
            """,
            (ma_cau_hoi,),
        )
        cur.execute('DELETE FROM "CauTraLoi" WHERE "MaCauHoi" = %s', (ma_cau_hoi,))
        cur.execute('DELETE FROM "CauHoi" WHERE "MaCauHoi" = %s', (ma_cau_hoi,))
        conn.commit()
        return cur.rowcount > 0


# =========================================================================
# QUẢN LÝ CÂU TRẢ LỜI (CauTraLoi)
# =========================================================================

def create_answer(ma_cau_hoi: int, ma_nguoi_dung: int, noi_dung: str) -> dict:
    """Gửi câu trả lời cho câu hỏi."""
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO "CauTraLoi" (
                "MaCauHoi", "MaNguoiDung", "NoiDung", "SoUpvote", "LaCauTraLoiDung", "NgayTao"
            )
            VALUES (%s, %s, %s, 0, FALSE, NOW())
            RETURNING "MaCauTraLoi", "MaCauHoi", "MaNguoiDung", "NoiDung",
                      "SoUpvote", "LaCauTraLoiDung", "NgayTao"
            """,
            (ma_cau_hoi, ma_nguoi_dung, noi_dung.strip()),
        )
        conn.commit()
        return cur.fetchone()


def get_answer_by_id(ma_cau_tra_loi: int) -> dict | None:
    """Lấy chi tiết câu trả lời theo ID."""
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT ctl."MaCauTraLoi", ctl."MaCauHoi", ctl."MaNguoiDung",
                   ctl."NoiDung", ctl."SoUpvote", ctl."LaCauTraLoiDung", ctl."NgayTao",
                   nd."HoTen" AS "TenNguoiTraLoi", nd."Email" AS "EmailNguoiTraLoi",
                   ch."MaNguoiDung" AS "MaChuCauHoi"
            FROM "CauTraLoi" ctl
            JOIN "NguoiDung" nd ON ctl."MaNguoiDung" = nd."MaNguoiDung"
            JOIN "CauHoi" ch ON ctl."MaCauHoi" = ch."MaCauHoi"
            WHERE ctl."MaCauTraLoi" = %s
            """,
            (ma_cau_tra_loi,),
        )
        return cur.fetchone()


def list_answers_for_question(ma_cau_hoi: int) -> list[dict]:
    """
    Lấy danh sách câu trả lời của câu hỏi.
    Sắp xếp: Đáp án đúng lên đầu, kế đến theo Số Upvote giảm dần, sau đó theo Ngày tạo.
    """
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT ctl."MaCauTraLoi", ctl."MaCauHoi", ctl."MaNguoiDung",
                   ctl."NoiDung", ctl."SoUpvote", ctl."LaCauTraLoiDung", ctl."NgayTao",
                   nd."HoTen" AS "TenNguoiTraLoi", nd."Email" AS "EmailNguoiTraLoi",
                   nd."AnhDaiDien"
            FROM "CauTraLoi" ctl
            JOIN "NguoiDung" nd ON ctl."MaNguoiDung" = nd."MaNguoiDung"
            WHERE ctl."MaCauHoi" = %s
            ORDER BY ctl."LaCauTraLoiDung" DESC, ctl."SoUpvote" DESC, ctl."NgayTao" ASC
            """,
            (ma_cau_hoi,),
        )
        return list(cur.fetchall())


def set_correct_answer(ma_cau_hoi: int, ma_cau_tra_loi: int) -> bool:
    """
    Chốt đáp án đúng cho câu hỏi.
    Chuyển tất cả câu trả lời khác về FALSE và gán câu được chọn là TRUE.
    """
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """
            UPDATE "CauTraLoi"
            SET "LaCauTraLoiDung" = (CASE WHEN "MaCauTraLoi" = %s THEN TRUE ELSE FALSE END)
            WHERE "MaCauHoi" = %s
            """,
            (ma_cau_tra_loi, ma_cau_hoi),
        )
        cur.execute(
            """
            UPDATE "CauHoi"
            SET "DaGiaiQuyet" = TRUE
            WHERE "MaCauHoi" = %s
            """,
            (ma_cau_hoi,),
        )
        conn.commit()
        return True


# =========================================================================
# QUẢN LÝ BÌNH CHỌN / UPVOTE (BinhChonCauTraLoi)
# =========================================================================

def has_user_voted(ma_cau_tra_loi: int, ma_nguoi_dung: int) -> bool:
    """Kiểm tra người dùng đã upvote cho câu trả lời này chưa."""
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT 1 FROM "BinhChonCauTraLoi"
            WHERE "MaCauTraLoi" = %s AND "MaNguoiDung" = %s
            """,
            (ma_cau_tra_loi, ma_nguoi_dung),
        )
        return cur.fetchone() is not None


def add_upvote(ma_cau_tra_loi: int, ma_nguoi_dung: int) -> int:
    """
    Thêm lượt upvote mới. Ràng buộc UNIQUE(MaCauTraLoi, MaNguoiDung).
    Tăng SoUpvote trong bảng CauTraLoi và trả về tổng số Upvote mới.
    """
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO "BinhChonCauTraLoi" ("MaCauTraLoi", "MaNguoiDung", "NgayTao")
            VALUES (%s, %s, NOW())
            ON CONFLICT ("MaCauTraLoi", "MaNguoiDung") DO NOTHING
            RETURNING "MaCauTraLoi"
            """,
            (ma_cau_tra_loi, ma_nguoi_dung),
        )
        if cur.fetchone() is None:
            raise ValueError("DUPLICATE_UPVOTE")
        cur.execute(
            """
            UPDATE "CauTraLoi"
            SET "SoUpvote" = "SoUpvote" + 1
            WHERE "MaCauTraLoi" = %s
            RETURNING "SoUpvote"
            """,
            (ma_cau_tra_loi,),
        )
        conn.commit()
        row = cur.fetchone()
        return row["SoUpvote"] if row else 0


def get_user_voted_answer_ids(ma_cau_hoi: int, ma_nguoi_dung: int) -> set[int]:
    """Lấy danh sách các ID câu trả lời mà người dùng đã vote trong câu hỏi này."""
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT bc."MaCauTraLoi"
            FROM "BinhChonCauTraLoi" bc
            JOIN "CauTraLoi" ctl ON bc."MaCauTraLoi" = ctl."MaCauTraLoi"
            WHERE ctl."MaCauHoi" = %s AND bc."MaNguoiDung" = %s
            """,
            (ma_cau_hoi, ma_nguoi_dung),
        )
        return {r["MaCauTraLoi"] for r in cur.fetchall()}


# =========================================================================
# THÔNG BÁO (ThongBao)
# =========================================================================

def create_notification(
    ma_nguoi_nhan: int,
    ma_nguoi_thuc_hien: int | None,
    loai_thong_bao: str,
    noi_dung: str,
    lien_ket: str | None = None,
) -> dict | None:
    """Tạo bản ghi thông báo vào bảng ThongBao."""
    try:
        with get_conn() as conn, conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO "ThongBao" (
                    "MaNguoiNhan", "MaNguoiThucHien", "LoaiThongBao", "NoiDung", "LienKet", "DaDoc", "NgayTao"
                )
                VALUES (%s, %s, %s, %s, %s, FALSE, NOW())
                RETURNING "MaThongBao", "MaNguoiNhan", "MaNguoiThucHien", "LoaiThongBao",
                          "NoiDung", "LienKet", "DaDoc", "NgayTao"
                """,
                (ma_nguoi_nhan, ma_nguoi_thuc_hien, loai_thong_bao, noi_dung.strip(), lien_ket),
            )
            conn.commit()
            return cur.fetchone()
    except Exception:
        return None
