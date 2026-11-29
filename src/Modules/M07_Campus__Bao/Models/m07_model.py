"""PostgreSQL Model (psycopg) cho M7: Campus (Tin tức, Học bổng, Sự kiện) (Bảo)."""
from __future__ import annotations

from datetime import datetime

from src.Shared.config.db import get_conn, get_database_url

from .m07_permissions import CAMPUS_CATEGORIES

TABLES = ["TinTruong"]

CAMPUS_STATUSES = ("CongBo", "BanNhap", "DaAn")

_NEWS_SELECT = """
    t."MaTinTruong",
    t."MaQuanTriVien",
    u."HoTen" AS "TenQuanTriVien",
    t."MaCongDong",
    cd."TenCongDong",
    cd."CapDo" AS "CapDoCongDong",
    t."DanhMuc",
    t."TieuDe",
    t."NoiDung",
    t."NgayHetHan",
    t."TrangThai",
    t."NgayDang"
"""


class CampusDomainError(Exception):
    """Domain error raised by M7 PostgreSQL helpers."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def get_module_health() -> dict:
    return {
        "module": "M7",
        "owner": "Bảo",
        "tables": TABLES,
        "db_configured": bool(get_database_url()),
    }


def list_communities() -> list[dict]:
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT "MaCongDong", "MaCongDongCha", "KyHieu", "TenCongDong", "CapDo"
            FROM "CongDong"
            WHERE "TrangThai" = 'DangHoatDong'
            ORDER BY
                CASE "CapDo"
                    WHEN 'Truong' THEN 1
                    WHEN 'Khoa' THEN 2
                    WHEN 'Nganh' THEN 3
                    WHEN 'KhoaHoc' THEN 4
                    ELSE 5
                END,
                "TenCongDong" ASC
            """
        )
        return list(cur.fetchall())


def get_campus_news_by_id(news_id: int) -> dict | None:
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            f"""
            SELECT {_NEWS_SELECT}
            FROM "TinTruong" t
            JOIN "NguoiDung" u ON u."MaNguoiDung" = t."MaQuanTriVien"
            JOIN "CongDong" cd ON cd."MaCongDong" = t."MaCongDong"
            WHERE t."MaTinTruong" = %s
            """,
            (news_id,),
        )
        return cur.fetchone()


def list_campus_news(
    *,
    danh_muc: str | None = None,
    allowed_categories: list[str] | tuple[str, ...] | None = None,
    ma_cong_dong: int | None = None,
    search: str = "",
    trang_thai: str | None = None,
    include_expired: bool = False,
    exact_scope: bool = False,
    admin_mode: bool = False,
    limit: int = 20,
    offset: int = 0,
) -> dict:
    clauses: list[str] = []
    params: list[object] = []
    cte_sql = ""

    if admin_mode:
        if trang_thai:
            clauses.append('t."TrangThai" = %s')
            params.append(trang_thai)
        if allowed_categories is not None:
            cats = list(allowed_categories)
            if not cats:
                return {"items": [], "total": 0}
            clauses.append('t."DanhMuc" = ANY(%s)')
            params.append(cats)
    else:
        clauses.append('t."TrangThai" = \'CongBo\'')
        if not include_expired:
            clauses.append('t."NgayHetHan" >= NOW()')

    if danh_muc:
        clauses.append('t."DanhMuc" = %s')
        params.append(danh_muc)

    if search.strip():
        pattern = f"%{search.strip()}%"
        clauses.append('(t."TieuDe" ILIKE %s OR t."NoiDung" ILIKE %s)')
        params.extend([pattern, pattern])

    if ma_cong_dong is not None:
        if exact_scope or admin_mode:
            clauses.append('t."MaCongDong" = %s')
            params.append(ma_cong_dong)
        else:
            cte_sql = """
            WITH RECURSIVE scope_ancestors AS (
                SELECT "MaCongDong", "MaCongDongCha"
                FROM "CongDong"
                WHERE "MaCongDong" = %s
                UNION ALL
                SELECT p."MaCongDong", p."MaCongDongCha"
                FROM "CongDong" p
                JOIN scope_ancestors sa ON p."MaCongDong" = sa."MaCongDongCha"
            )
            """
            params = [ma_cong_dong, *params]
            clauses.append('t."MaCongDong" IN (SELECT "MaCongDong" FROM scope_ancestors)')

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""

    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            f"""
            {cte_sql}
            SELECT COUNT(*)::int AS total
            FROM "TinTruong" t
            {where_sql}
            """,
            tuple(params),
        )
        total = int(cur.fetchone()["total"])

        cur.execute(
            f"""
            {cte_sql}
            SELECT {_NEWS_SELECT}
            FROM "TinTruong" t
            JOIN "NguoiDung" u ON u."MaNguoiDung" = t."MaQuanTriVien"
            JOIN "CongDong" cd ON cd."MaCongDong" = t."MaCongDong"
            {where_sql}
            ORDER BY t."NgayDang" DESC, t."MaTinTruong" DESC
            LIMIT %s OFFSET %s
            """,
            (*params, limit, offset),
        )
        items = list(cur.fetchall())

    return {"items": items, "total": total}


def create_campus_news_transaction(
    *,
    admin_id: int,
    ma_cong_dong: int,
    danh_muc: str,
    tieu_de: str,
    noi_dung: str,
    ngay_het_han: datetime | None,
    trang_thai: str,
) -> dict:
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                'SELECT "MaCongDong", "TenCongDong", "TrangThai" FROM "CongDong" WHERE "MaCongDong" = %s',
                (ma_cong_dong,),
            )
            community = cur.fetchone()
            if not community or community["TrangThai"] != "DangHoatDong":
                raise CampusDomainError("COMMUNITY_NOT_FOUND")

            if ngay_het_han is not None:
                cur.execute(
                    """
                    INSERT INTO "TinTruong" (
                        "MaQuanTriVien", "MaCongDong", "DanhMuc", "TieuDe", "NoiDung", "NgayHetHan", "TrangThai"
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    RETURNING "MaTinTruong"
                    """,
                    (admin_id, ma_cong_dong, danh_muc, tieu_de, noi_dung, ngay_het_han, trang_thai),
                )
            else:
                cur.execute(
                    """
                    INSERT INTO "TinTruong" (
                        "MaQuanTriVien", "MaCongDong", "DanhMuc", "TieuDe", "NoiDung", "TrangThai"
                    )
                    VALUES (%s, %s, %s, %s, %s, %s)
                    RETURNING "MaTinTruong"
                    """,
                    (admin_id, ma_cong_dong, danh_muc, tieu_de, noi_dung, trang_thai),
                )
            news_id = int(cur.fetchone()["MaTinTruong"])

            notifications: list[dict] = []
            if trang_thai == "CongBo":
                notif_content = f"[{danh_muc}] {tieu_de}"[:500]
                notif_link = f"/campus/{news_id}"
                cur.execute(
                    """
                    WITH RECURSIVE target_tree AS (
                        SELECT "MaCongDong"
                        FROM "CongDong"
                        WHERE "MaCongDong" = %s
                        UNION ALL
                        SELECT c."MaCongDong"
                        FROM "CongDong" c
                        JOIN target_tree tt ON c."MaCongDongCha" = tt."MaCongDong"
                    )
                    INSERT INTO "ThongBao" (
                        "MaNguoiNhan", "MaNguoiThucHien", "LoaiThongBao", "NoiDung", "LienKet"
                    )
                    SELECT DISTINCT
                        u."MaNguoiDung",
                        %s,
                        'Campus',
                        %s,
                        %s
                    FROM "NguoiDung" u
                    WHERE u."TrangThai" = 'HoatDong'
                      AND u."MaNguoiDung" <> %s
                      AND (u."MaLop" IN (SELECT "MaCongDong" FROM target_tree) OR u."MaLop" IS NULL)
                    RETURNING "MaNguoiNhan", "MaNguoiThucHien", "LoaiThongBao", "NoiDung", "LienKet"
                    """,
                    (ma_cong_dong, admin_id, notif_content, notif_link, admin_id),
                )
                notifications = [dict(r) for r in cur.fetchall()]

        conn.commit()
    return {"news": get_campus_news_by_id(news_id), "notifications": notifications}


def update_campus_news(
    *,
    news_id: int,
    fields: dict,
) -> dict | None:
    if not fields:
        return get_campus_news_by_id(news_id)

    with get_conn() as conn:
        with conn.cursor() as cur:
            if "MaCongDong" in fields:
                cur.execute(
                    'SELECT "MaCongDong", "TrangThai" FROM "CongDong" WHERE "MaCongDong" = %s',
                    (fields["MaCongDong"],),
                )
                community = cur.fetchone()
                if not community or community["TrangThai"] != "DangHoatDong":
                    raise CampusDomainError("COMMUNITY_NOT_FOUND")

            allowed_cols = ("MaCongDong", "DanhMuc", "TieuDe", "NoiDung", "NgayHetHan", "TrangThai")
            set_clauses = [f'"{col}" = %s' for col in allowed_cols if col in fields]
            values = [fields[col] for col in allowed_cols if col in fields]
            if not set_clauses:
                return get_campus_news_by_id(news_id)

            cur.execute(
                f"""
                UPDATE "TinTruong"
                SET {', '.join(set_clauses)}
                WHERE "MaTinTruong" = %s
                RETURNING "MaTinTruong"
                """,
                (*values, news_id),
            )
            row = cur.fetchone()
        conn.commit()

    return get_campus_news_by_id(news_id) if row else None


def delete_campus_news(*, news_id: int, hard_delete: bool = False) -> dict | None:
    existing = get_campus_news_by_id(news_id)
    if not existing:
        return None

    with get_conn() as conn:
        with conn.cursor() as cur:
            if hard_delete:
                cur.execute(
                    'DELETE FROM "TinTruong" WHERE "MaTinTruong" = %s RETURNING "MaTinTruong"',
                    (news_id,),
                )
                deleted = cur.fetchone()
                conn.commit()
                if deleted:
                    existing["TrangThai"] = "DaXoa"
                    return existing
                return None

            cur.execute(
                """
                UPDATE "TinTruong"
                SET "TrangThai" = 'DaAn'
                WHERE "MaTinTruong" = %s
                RETURNING "MaTinTruong"
                """,
                (news_id,),
            )
            row = cur.fetchone()
        conn.commit()
    return get_campus_news_by_id(news_id) if row else None


def list_assignable_users() -> list[dict]:
    """List active users with class name for QuanTriVien category delegation UI."""
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT
                u."MaNguoiDung",
                u."HoTen",
                u."Email",
                u."MaSinhVien",
                u."VaiTro",
                u."TrangThai",
                cd."TenCongDong" AS "TenLop"
            FROM "NguoiDung" u
            LEFT JOIN "CongDong" cd ON cd."MaCongDong" = u."MaLop"
            WHERE u."TrangThai" = 'HoatDong'
            ORDER BY
                CASE WHEN u."VaiTro" = 'QuanTriVien' THEN 0 ELSE 1 END,
                u."HoTen" ASC,
                u."MaNguoiDung" ASC
            """
        )
        return list(cur.fetchall())


def get_user_basic_by_id(user_id: int) -> dict | None:
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT "MaNguoiDung", "HoTen", "Email", "VaiTro", "TrangThai"
            FROM "NguoiDung"
            WHERE "MaNguoiDung" = %s
            """,
            (user_id,),
        )
        return cur.fetchone()
