"""PostgreSQL model for the M08 feed, privacy settings, and blocks."""
from __future__ import annotations

import json

from src.Shared.config.db import DATABASE_URL, get_conn

TABLES = ["NguoiDung", "KetBan", "BaiViet", "BinhLuan", "TuongTac", "TaiLieu", "CauHoi", "TinTruong"]
DEFAULT_PRIVACY = {
    "hienSdt": "BanBe",
    "hienEmail": "CongDong",
    "hienBaiViet": "CongDong",
}
PRIVACY_AUDIENCES = {"ChiMinhToi", "BanBe", "CongDong"}


def get_module_health() -> dict:
    return {
        "module": "M8",
        "owner": "Thái",
        "tables": TABLES,
        "db_configured": bool(DATABASE_URL),
    }


def get_feed(user_id: int, category: str | None, limit: int, offset: int) -> list[dict]:
    """Return authorized feed items, prioritizing the viewer's class through school."""
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            r"""
            WITH RECURSIVE viewer AS (
                SELECT "MaNguoiDung", "MaLop"
                FROM "NguoiDung"
                WHERE "MaNguoiDung" = %s AND "TrangThai" = 'HoatDong'
            ),
            community_scope AS (
                SELECT c."MaCongDong", c."MaCongDongCha", c."TenCongDong", 0 AS depth
                FROM viewer v
                LEFT JOIN "CongDong" cls ON cls."MaCongDong" = v."MaLop"
                JOIN "CongDong" c ON (
                    (cls."MaCongDong" IS NOT NULL AND c."MaCongDong" = cls."MaCongDong")
                    OR (
                        cls."MaCongDong" IS NULL
                        AND c."TrangThai" = 'DangHoatDong'
                    )
                )
                UNION ALL
                SELECT parent."MaCongDong", parent."MaCongDongCha",
                       parent."TenCongDong", child.depth + 1
                FROM "CongDong" parent
                JOIN community_scope child ON parent."MaCongDong" = child."MaCongDongCha"
                WHERE child.depth < 4
            ),
            blocked_users AS (
                SELECT CASE
                    WHEN k."MaNguoiGui" = v."MaNguoiDung" THEN k."MaNguoiNhan"
                    ELSE k."MaNguoiGui"
                END AS "MaNguoiDung"
                FROM "KetBan" k
                CROSS JOIN viewer v
                WHERE k."TrangThai" = 'DaChan'
                  AND (k."MaNguoiGui" = v."MaNguoiDung"
                       OR k."MaNguoiNhan" = v."MaNguoiDung")
            ),
            feed_items AS (
                SELECT
                    'BaiViet'::text AS item_type,
                    p."MaBaiViet" AS item_id,
                    author."MaNguoiDung" AS author_id,
                    author."HoTen" AS author_name,
                    author."AnhDaiDien" AS author_avatar,
                    cd."MaCongDong" AS community_id,
                    cd."TenCongDong" AS community_name,
                    p."DanhMuc"::text AS category,
                    NULL::text AS title,
                    p."NoiDung" AS content,
                    p."TepDinhKem" AS attachment,
                    (
                        SELECT COUNT(*)::int FROM "TuongTac" likes
                        WHERE likes."MaBaiViet" = p."MaBaiViet"
                          AND likes."LoaiTuongTac" = 'Thich'
                    ) AS likes_count,
                    (
                        SELECT COUNT(*)::int FROM "BinhLuan" comments
                        WHERE comments."MaBaiViet" = p."MaBaiViet"
                          AND comments."TrangThai" = 'HienThi'
                    ) AS comments_count,
                    EXISTS (
                        SELECT 1 FROM "TuongTac" t
                        JOIN viewer v ON v."MaNguoiDung" = t."MaNguoiDung"
                        WHERE t."MaBaiViet" = p."MaBaiViet"
                          AND t."LoaiTuongTac" = 'Thich'
                    ) AS liked_by_me,
                    p."NgayTao" AS created_at,
                    COALESCE(scope.depth, 5) AS community_depth
                FROM "BaiViet" p
                JOIN "NguoiDung" author ON author."MaNguoiDung" = p."MaNguoiDung"
                JOIN "CongDong" cd ON cd."MaCongDong" = p."MaCongDong"
                LEFT JOIN community_scope scope ON scope."MaCongDong" = p."MaCongDong"
                CROSS JOIN viewer
                WHERE p."TrangThai" = 'HienThi'
                  AND author."TrangThai" = 'HoatDong'
                  AND (scope."MaCongDong" IS NOT NULL OR p."MaNguoiDung" = viewer."MaNguoiDung")
                  AND NOT EXISTS (
                      SELECT 1 FROM blocked_users b
                      WHERE b."MaNguoiDung" = author."MaNguoiDung"
                  )
                  AND (
                      p."MaNguoiDung" = viewer."MaNguoiDung"
                      OR COALESCE(
                          CASE
                              WHEN author."CaiDatRiengTu" ~ '^\s*\{.*\}\s*$'
                              THEN NULLIF(author."CaiDatRiengTu"::jsonb ->> 'hienBaiViet', '')
                          END,
                          'CongDong'
                      ) = 'CongDong'
                      OR (
                          COALESCE(
                              CASE
                                  WHEN author."CaiDatRiengTu" ~ '^\s*\{.*\}\s*$'
                                  THEN NULLIF(author."CaiDatRiengTu"::jsonb ->> 'hienBaiViet', '')
                              END,
                              'CongDong'
                          ) = 'BanBe'
                          AND EXISTS (
                              SELECT 1 FROM "KetBan" friendship
                              WHERE friendship."TrangThai" = 'BanBe'
                                AND (
                                    (friendship."MaNguoiGui" = viewer."MaNguoiDung"
                                     AND friendship."MaNguoiNhan" = author."MaNguoiDung")
                                    OR
                                    (friendship."MaNguoiGui" = author."MaNguoiDung"
                                     AND friendship."MaNguoiNhan" = viewer."MaNguoiDung")
                                )
                          )
                      )
                  )
                UNION ALL
                SELECT
                    'TaiLieu'::text, d."MaTaiLieu", author."MaNguoiDung",
                    author."HoTen", author."AnhDaiDien", scope."MaCongDong",
                    scope."TenCongDong", 'TaiLieu'::text, d."TieuDe",
                    d."MoTa", d."DuongDanTep", 0::int, 0::int, FALSE,
                    d."NgayTao", scope.depth
                FROM "TaiLieu" d
                JOIN "NguoiDung" author ON author."MaNguoiDung" = d."MaNguoiDung"
                JOIN community_scope scope ON scope."MaCongDong" = d."MaCongDong"
                WHERE d."TrangThai" = 'CongBo'
                  AND author."TrangThai" = 'HoatDong'
                  AND NOT EXISTS (
                      SELECT 1 FROM blocked_users b
                      WHERE b."MaNguoiDung" = author."MaNguoiDung"
                  )
                UNION ALL
                SELECT
                    'CauHoi'::text, q."MaCauHoi", author."MaNguoiDung",
                    author."HoTen", author."AnhDaiDien", scope."MaCongDong",
                    scope."TenCongDong", 'CauHoi'::text, q."TieuDe",
                    q."NoiDung", NULL::varchar, 0::int, 0::int, FALSE,
                    q."NgayTao", scope.depth
                FROM "CauHoi" q
                JOIN "NguoiDung" author ON author."MaNguoiDung" = q."MaNguoiDung"
                JOIN community_scope scope ON scope."MaCongDong" = q."MaCongDong"
                WHERE q."TrangThai" = 'DangMo'
                  AND author."TrangThai" = 'HoatDong'
                  AND NOT EXISTS (
                      SELECT 1 FROM blocked_users b
                      WHERE b."MaNguoiDung" = author."MaNguoiDung"
                  )
                UNION ALL
                SELECT
                    'TinTruong'::text, n."MaTinTruong", author."MaNguoiDung",
                    author."HoTen", author."AnhDaiDien", scope."MaCongDong",
                    scope."TenCongDong", n."DanhMuc"::text, n."TieuDe",
                    n."NoiDung", NULL::varchar, 0::int, 0::int, FALSE,
                    n."NgayDang", scope.depth
                FROM "TinTruong" n
                JOIN "NguoiDung" author ON author."MaNguoiDung" = n."MaQuanTriVien"
                JOIN community_scope scope ON scope."MaCongDong" = n."MaCongDong"
                WHERE n."TrangThai" = 'CongBo'
                  AND n."NgayHetHan" > NOW()
                  AND author."TrangThai" = 'HoatDong'
                  AND NOT EXISTS (
                      SELECT 1 FROM blocked_users b
                      WHERE b."MaNguoiDung" = author."MaNguoiDung"
                  )
            )
            SELECT item_type, item_id, author_id, author_name, author_avatar,
                   community_id, community_name, category, title, content,
                   attachment, likes_count, comments_count, liked_by_me, created_at
            FROM feed_items
            WHERE (%s::text IS NULL OR category = %s)
            ORDER BY community_depth ASC, created_at DESC, item_id DESC
            LIMIT %s OFFSET %s
            """,
            (user_id, category, category, limit, offset),
        )
        return list(cur.fetchall())


def get_privacy_settings(user_id: int) -> dict:
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            'SELECT "CaiDatRiengTu" FROM "NguoiDung" WHERE "MaNguoiDung" = %s',
            (user_id,),
        )
        row = cur.fetchone()
    if row is None:
        return {}
    settings = json.loads(row["CaiDatRiengTu"])
    if not isinstance(settings, dict):
        raise ValueError('"CaiDatRiengTu" must contain a JSON object.')
    return {**DEFAULT_PRIVACY, **settings}


def update_privacy_settings(user_id: int, updates: dict) -> dict | None:
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            'SELECT "CaiDatRiengTu" FROM "NguoiDung" WHERE "MaNguoiDung" = %s FOR UPDATE',
            (user_id,),
        )
        row = cur.fetchone()
        if row is None:
            return None
        current = json.loads(row["CaiDatRiengTu"])
        if not isinstance(current, dict):
            raise ValueError('"CaiDatRiengTu" must contain a JSON object.')
        settings = {**DEFAULT_PRIVACY, **current, **updates}
        cur.execute(
            'UPDATE "NguoiDung" SET "CaiDatRiengTu" = %s, "NgayCapNhat" = NOW() '
            'WHERE "MaNguoiDung" = %s',
            (json.dumps(settings, ensure_ascii=False), user_id),
        )
        conn.commit()
        return settings


def get_public_profile(viewer_id: int, target_id: int) -> dict | None:
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """
            WITH RECURSIVE viewer_chain AS (
                SELECT c."MaCongDong", c."MaCongDongCha", 0 AS depth
                FROM "NguoiDung" u
                JOIN "CongDong" c ON c."MaCongDong" = u."MaLop"
                WHERE u."MaNguoiDung" = %s
                UNION ALL
                SELECT parent."MaCongDong", parent."MaCongDongCha", child.depth + 1
                FROM "CongDong" parent
                JOIN viewer_chain child ON parent."MaCongDong" = child."MaCongDongCha"
                WHERE child.depth < 4
            ),
            target_chain AS (
                SELECT c."MaCongDong", c."MaCongDongCha", 0 AS depth
                FROM "NguoiDung" u
                JOIN "CongDong" c ON c."MaCongDong" = u."MaLop"
                WHERE u."MaNguoiDung" = %s
                UNION ALL
                SELECT parent."MaCongDong", parent."MaCongDongCha", child.depth + 1
                FROM "CongDong" parent
                JOIN target_chain child ON parent."MaCongDong" = child."MaCongDongCha"
                WHERE child.depth < 4
            )
            SELECT target."MaNguoiDung", target."HoTen", target."AnhDaiDien",
                   target."GioiThieu", target."SoDienThoai", target."Email",
                   target."MaSinhVien", lop."TenCongDong" AS "TenLop",
                   target."CaiDatRiengTu",
                   EXISTS (
                       SELECT 1 FROM "KetBan" k
                       WHERE k."TrangThai" = 'BanBe'
                         AND (
                             (k."MaNguoiGui" = %s AND k."MaNguoiNhan" = target."MaNguoiDung")
                             OR
                             (k."MaNguoiGui" = target."MaNguoiDung" AND k."MaNguoiNhan" = %s)
                         )
                   ) AS are_friends,
                   EXISTS (
                       SELECT 1 FROM viewer_chain v
                       JOIN target_chain t USING ("MaCongDong")
                   ) AS same_community,
                   EXISTS (
                       SELECT 1 FROM "KetBan" k
                       WHERE k."TrangThai" = 'DaChan'
                         AND (
                             (k."MaNguoiGui" = %s AND k."MaNguoiNhan" = target."MaNguoiDung")
                             OR
                             (k."MaNguoiGui" = target."MaNguoiDung" AND k."MaNguoiNhan" = %s)
                         )
                   ) AS blocked
            FROM "NguoiDung" target
            LEFT JOIN "CongDong" lop ON lop."MaCongDong" = target."MaLop"
            WHERE target."MaNguoiDung" = %s AND target."TrangThai" = 'HoatDong'
            """,
            (viewer_id, target_id, viewer_id, viewer_id, viewer_id, viewer_id, target_id),
        )
        row = cur.fetchone()
    if row is None:
        return None
    if row["blocked"]:
        raise PermissionError("Không thể xem hồ sơ do có quan hệ chặn liên lạc.")

    settings = json.loads(row["CaiDatRiengTu"])
    if not isinstance(settings, dict):
        raise ValueError('"CaiDatRiengTu" must contain a JSON object.')
    settings = {**DEFAULT_PRIVACY, **settings}
    profile = {
        "user_id": row["MaNguoiDung"],
        "full_name": row["HoTen"],
        "avatar": row["AnhDaiDien"],
        "bio": row["GioiThieu"],
        "student_code": row.get("MaSinhVien"),
        "class_name": row.get("TenLop"),
    }
    is_owner = viewer_id == target_id
    for key, column in (("hienSdt", "SoDienThoai"), ("hienEmail", "Email")):
        audience = settings.get(key, "ChiMinhToi")
        allowed = (
            is_owner
            or audience == "CongDong" and row["same_community"]
            or audience == "BanBe" and row["are_friends"]
        )
        profile["phone" if key == "hienSdt" else "email"] = row[column] if allowed else None
    return profile


def block_user(user_id: int, target_id: int) -> bool:
    if user_id == target_id:
        raise ValueError("Không thể tự chặn tài khoản của mình.")
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT "VaiTro" FROM "NguoiDung"
            WHERE "MaNguoiDung" = %s AND "TrangThai" = 'HoatDong'
            """,
            (target_id,),
        )
        target_row = cur.fetchone()
        if target_row is None:
            return False
        if target_row.get("VaiTro") == "QuanTriVien":
            raise ValueError("Không thể chặn tài khoản Quản trị viên hệ thống.")
        cur.execute(
            """
            DELETE FROM "KetBan"
            WHERE "TrangThai" <> 'DaChan'
              AND (
                  ("MaNguoiGui" = %s AND "MaNguoiNhan" = %s)
                  OR ("MaNguoiGui" = %s AND "MaNguoiNhan" = %s)
              )
            """,
            (user_id, target_id, target_id, user_id),
        )
        cur.execute(
            """
            INSERT INTO "KetBan" ("MaNguoiGui", "MaNguoiNhan", "TrangThai", "NgayCapNhat")
            VALUES (%s, %s, 'DaChan', NOW())
            ON CONFLICT ("MaNguoiGui", "MaNguoiNhan")
            DO UPDATE SET "TrangThai" = 'DaChan', "NgayCapNhat" = NOW()
            """,
            (user_id, target_id),
        )
        conn.commit()
    return True


def unblock_user(user_id: int, target_id: int) -> bool:
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """
            DELETE FROM "KetBan"
            WHERE "MaNguoiGui" = %s AND "MaNguoiNhan" = %s AND "TrangThai" = 'DaChan'
            RETURNING "MaKetBan"
            """,
            (user_id, target_id),
        )
        removed = cur.fetchone() is not None
        conn.commit()
    return removed


def list_blocked_users(user_id: int) -> list[dict]:
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT u."MaNguoiDung" AS user_id, u."HoTen" AS full_name
            FROM "KetBan" k
            JOIN "NguoiDung" u ON u."MaNguoiDung" = k."MaNguoiNhan"
            WHERE k."MaNguoiGui" = %s AND k."TrangThai" = 'DaChan'
            ORDER BY u."HoTen"
            """,
            (user_id,),
        )
        return list(cur.fetchall())


def is_blocked(first_user_id: int, second_user_id: int) -> bool:
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT EXISTS (
                SELECT 1 FROM "KetBan"
                WHERE "TrangThai" = 'DaChan'
                  AND (
                      ("MaNguoiGui" = %s AND "MaNguoiNhan" = %s)
                      OR ("MaNguoiGui" = %s AND "MaNguoiNhan" = %s)
                  )
            ) AS blocked
            """,
            (first_user_id, second_user_id, second_user_id, first_user_id),
        )
        return bool(cur.fetchone()["blocked"])
