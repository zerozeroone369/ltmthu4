"""PostgreSQL model for M09 messages and persisted notifications."""
from __future__ import annotations

from datetime import date, datetime

from src.Shared.config.db import DATABASE_URL, get_conn

TABLES = ["TinNhan", "ThongBao", "NguoiDung", "KetBan", "NhomHoc", "ThanhVienNhom"]


def _serialize_row(row: dict | None) -> dict | None:
    if row is None:
        return None
    return {
        key: value.isoformat() if isinstance(value, (datetime, date)) else value
        for key, value in row.items()
    }


def get_module_health() -> dict:
    return {
        "module": "M9",
        "owner": "Thái",
        "tables": TABLES,
        "db_configured": bool(DATABASE_URL),
    }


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


def get_group_member_ids(group_id: int, require_active: bool = True) -> list[int]:
    with get_conn() as conn, conn.cursor() as cur:
        if require_active:
            cur.execute(
                """
                SELECT "MaNguoiDung"
                FROM "ThanhVienNhom"
                WHERE "MaNhomHoc" = %s AND "TrangThai" = %s
                ORDER BY "MaNguoiDung"
                """,
                (group_id, "DaThamGia"),
            )
        else:
            cur.execute(
                """
                SELECT "MaNguoiDung"
                FROM "ThanhVienNhom"
                WHERE "MaNhomHoc" = %s
                ORDER BY "MaNguoiDung"
                """,
                (group_id,),
            )
        return [row["MaNguoiDung"] for row in cur.fetchall()]


def create_message(
    sender_id: int,
    content: str,
    recipient_id: int | None = None,
    group_id: int | None = None,
) -> tuple[dict, list[int]]:
    if (recipient_id is None) == (group_id is None):
        raise ValueError("Tin nhắn phải có đúng một người nhận hoặc một nhóm học.")
    if not content.strip():
        raise ValueError("Nội dung tin nhắn không được để trống.")
    if recipient_id == sender_id:
        raise ValueError("Không thể tự gửi tin nhắn 1-1.")

    with get_conn() as conn, conn.cursor() as cur:
        if recipient_id is not None:
            cur.execute(
                """
                SELECT 1 FROM "NguoiDung"
                WHERE "MaNguoiDung" = %s AND "TrangThai" = 'HoatDong'
                """,
                (recipient_id,),
            )
            if cur.fetchone() is None:
                raise LookupError("Không tìm thấy người nhận đang hoạt động.")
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
                (sender_id, recipient_id, recipient_id, sender_id),
            )
            if cur.fetchone()["blocked"]:
                raise PermissionError("Không thể nhắn tin do có quan hệ chặn liên lạc.")
            recipients = [recipient_id]
        else:
            cur.execute(
                """
                SELECT 1
                FROM "NhomHoc" g
                JOIN "ThanhVienNhom" m ON m."MaNhomHoc" = g."MaNhomHoc"
                WHERE g."MaNhomHoc" = %s
                  AND g."TrangThai" NOT IN ('DaDong', 'BiAn', 'DaXoa')
                  AND m."MaNguoiDung" = %s
                  AND m."TrangThai" = 'DaThamGia'
                """,
                (group_id, sender_id),
            )
            if cur.fetchone() is None:
                raise PermissionError("Chỉ thành viên đang tham gia mới được nhắn trong nhóm.")
            cur.execute(
                """
                SELECT m."MaNguoiDung"
                FROM "ThanhVienNhom" m
                JOIN "NguoiDung" u ON u."MaNguoiDung" = m."MaNguoiDung"
                WHERE m."MaNhomHoc" = %s
                  AND m."TrangThai" = 'DaThamGia'
                  AND u."TrangThai" = 'HoatDong'
                ORDER BY m."MaNguoiDung"
                """,
                (group_id,),
            )
            recipients = [row["MaNguoiDung"] for row in cur.fetchall()]
            blocked_member_ids = [
                member_id
                for member_id in recipients
                if member_id != sender_id
            ]
            if blocked_member_ids:
                cur.execute(
                    """
                    SELECT EXISTS (
                        SELECT 1 FROM "KetBan"
                        WHERE "TrangThai" = 'DaChan'
                          AND (
                              ("MaNguoiGui" = %s AND "MaNguoiNhan" = ANY(%s))
                              OR ("MaNguoiNhan" = %s AND "MaNguoiGui" = ANY(%s))
                          )
                    ) AS blocked
                    """,
                    (sender_id, blocked_member_ids, sender_id, blocked_member_ids),
                )
                if cur.fetchone()["blocked"]:
                    raise PermissionError(
                        "Không thể gửi tin nhắn nhóm khi có thành viên đã chặn hoặc bị chặn."
                    )

        cur.execute(
            """
            INSERT INTO "TinNhan"
                ("MaNguoiGui", "MaNguoiNhan", "MaNhomHoc", "NoiDung")
            VALUES (%s, %s, %s, %s)
            RETURNING "MaTinNhan", "MaNguoiGui", "MaNguoiNhan", "MaNhomHoc",
                      "NoiDung", "DaDoc", "ThoiGianGui"
            """,
            (sender_id, recipient_id, group_id, content.strip()),
        )
        message = dict(cur.fetchone())
        cur.execute(
            'SELECT "HoTen" FROM "NguoiDung" WHERE "MaNguoiDung" = %s',
            (sender_id,),
        )
        sender = cur.fetchone()
        message["sender_name"] = sender["HoTen"] if sender else ""
        conn.commit()
    return _serialize_row(message), recipients


def get_chat_history(
    user_id: int,
    recipient_id: int | None,
    group_id: int | None,
    limit: int,
    before_id: int | None,
) -> list[dict]:
    if (recipient_id is None) == (group_id is None):
        raise ValueError("Lịch sử phải chỉ định đúng một người nhận hoặc một nhóm học.")
    if recipient_id == user_id:
        raise ValueError("Không thể mở cuộc trò chuyện với chính mình.")
    with get_conn() as conn, conn.cursor() as cur:
        if recipient_id is not None:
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
                (user_id, recipient_id, recipient_id, user_id),
            )
            if cur.fetchone()["blocked"]:
                raise PermissionError("Không thể xem lịch sử do có quan hệ chặn liên lạc.")
            cur.execute(
                """
                SELECT 1 FROM "NguoiDung"
                WHERE "MaNguoiDung" = %s AND "TrangThai" = 'HoatDong'
                """,
                (recipient_id,),
            )
            if cur.fetchone() is None:
                raise LookupError("Không tìm thấy người nhận đang hoạt động.")
            cur.execute(
                """
                SELECT m."MaTinNhan", m."MaNguoiGui", m."MaNguoiNhan",
                       m."MaNhomHoc", m."NoiDung", m."DaDoc", m."ThoiGianGui",
                       u."HoTen" AS sender_name
                FROM "TinNhan" m
                JOIN "NguoiDung" u ON u."MaNguoiDung" = m."MaNguoiGui"
                WHERE (
                    (m."MaNguoiGui" = %s AND m."MaNguoiNhan" = %s)
                    OR (m."MaNguoiGui" = %s AND m."MaNguoiNhan" = %s)
                )
                  AND (%s::bigint IS NULL OR m."MaTinNhan" < %s)
                ORDER BY m."MaTinNhan" DESC
                LIMIT %s
                """,
                (user_id, recipient_id, recipient_id, user_id, before_id, before_id, limit),
            )
            messages = list(cur.fetchall())
            cur.execute(
                """
                UPDATE "TinNhan"
                SET "DaDoc" = TRUE
                WHERE "MaNguoiNhan" = %s AND "MaNguoiGui" = %s AND "DaDoc" = FALSE
                """,
                (user_id, recipient_id),
            )
            for message in messages:
                if message["MaNguoiNhan"] == user_id:
                    message["DaDoc"] = True
        else:
            cur.execute(
                """
                SELECT 1
                FROM "ThanhVienNhom"
                WHERE "MaNhomHoc" = %s AND "MaNguoiDung" = %s
                  AND "TrangThai" = 'DaThamGia'
                """,
                (group_id, user_id),
            )
            if cur.fetchone() is None:
                raise PermissionError("Chỉ thành viên đang tham gia mới được xem lịch sử nhóm.")
            cur.execute(
                """
                SELECT m."MaTinNhan", m."MaNguoiGui", m."MaNguoiNhan",
                       m."MaNhomHoc", m."NoiDung", m."DaDoc", m."ThoiGianGui",
                       u."HoTen" AS sender_name
                FROM "TinNhan" m
                JOIN "NguoiDung" u ON u."MaNguoiDung" = m."MaNguoiGui"
                WHERE m."MaNhomHoc" = %s
                  AND (%s::bigint IS NULL OR m."MaTinNhan" < %s)
                ORDER BY m."MaTinNhan" DESC
                LIMIT %s
                """,
                (group_id, before_id, before_id, limit),
            )
            messages = list(cur.fetchall())
        conn.commit()
    messages.reverse()
    return [_serialize_row(dict(m)) for m in messages]


def create_notification(
    recipient_id: int,
    actor_id: int | None,
    notification_type: str,
    content: str,
    link: str | None = None,
) -> dict | None:
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT 1 FROM "NguoiDung"
            WHERE "MaNguoiDung" = %s AND "TrangThai" = 'HoatDong'
            """,
            (recipient_id,),
        )
        if cur.fetchone() is None:
            return None
        cur.execute(
            """
            INSERT INTO "ThongBao"
                ("MaNguoiNhan", "MaNguoiThucHien", "LoaiThongBao", "NoiDung", "LienKet")
            VALUES (%s, %s, %s, %s, %s)
            RETURNING "MaThongBao", "MaNguoiNhan", "MaNguoiThucHien",
                      "LoaiThongBao", "NoiDung", "LienKet", "DaDoc", "NgayTao"
            """,
            (recipient_id, actor_id, notification_type, content.strip(), link),
        )
        notification = dict(cur.fetchone())
        conn.commit()
    return _serialize_row(notification)


def list_notifications(user_id: int, unread_only: bool, limit: int, offset: int) -> list[dict]:
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT n."MaThongBao", n."MaNguoiNhan", n."MaNguoiThucHien",
                   n."LoaiThongBao", n."NoiDung", n."LienKet", n."DaDoc",
                   n."NgayTao", actor."HoTen" AS actor_name
            FROM "ThongBao" n
            LEFT JOIN "NguoiDung" actor
                   ON actor."MaNguoiDung" = n."MaNguoiThucHien"
            WHERE n."MaNguoiNhan" = %s
              AND (%s = FALSE OR n."DaDoc" = FALSE)
            ORDER BY n."NgayTao" DESC, n."MaThongBao" DESC
            LIMIT %s OFFSET %s
            """,
            (user_id, unread_only, limit, offset),
        )
        return [_serialize_row(dict(row)) for row in cur.fetchall()]


def mark_notification_read(user_id: int, notification_id: int) -> dict | None:
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """
            UPDATE "ThongBao"
            SET "DaDoc" = TRUE
            WHERE "MaThongBao" = %s AND "MaNguoiNhan" = %s
            RETURNING "MaThongBao", "MaNguoiNhan", "DaDoc"
            """,
            (notification_id, user_id),
        )
        notification = cur.fetchone()
        conn.commit()
    return _serialize_row(dict(notification)) if notification else None
