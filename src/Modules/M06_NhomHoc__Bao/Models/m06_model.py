"""PostgreSQL Model (psycopg) cho M6: Nhóm học Tập (Study Groups) (Bảo)."""
from __future__ import annotations

from src.Shared.config.db import get_conn, get_database_url

TABLES = ["NhomHoc", "ThanhVienNhom"]

_GROUP_SELECT = """
    nh."MaNhomHoc",
    nh."MaMonHoc",
    mh."KyHieuMonHoc",
    mh."TenMonHoc",
    nh."MaCongDong",
    cd."TenCongDong",
    cd."CapDo" AS "CapDoCongDong",
    nh."MaTruongNhom",
    tn."HoTen" AS "TenTruongNhom",
    nh."TenNhom",
    nh."MucTieu",
    nh."SoThanhVienHienTai",
    nh."SoThanhVienToiDa",
    GREATEST(nh."SoThanhVienToiDa" - nh."SoThanhVienHienTai", 0)::int AS "SoChoTrong",
    nh."TrangThai",
    nh."NgayTao",
    COALESCE((
        SELECT COUNT(*)::int
        FROM "ThanhVienNhom" tvp
        WHERE tvp."MaNhomHoc" = nh."MaNhomHoc" AND tvp."TrangThai" = 'ChoDuyet'
    ), 0) AS "SoDonChoDuyet"
"""


class DomainError(Exception):
    """Domain-level error code raised by PostgreSQL transaction helpers."""

    def __init__(self, code: str, **extra: object) -> None:
        super().__init__(code)
        self.code = code
        self.extra = extra


def get_module_health() -> dict:
    return {
        "module": "M6",
        "owner": "Bảo",
        "tables": TABLES,
        "db_configured": bool(get_database_url()),
    }


def list_meta_options() -> dict:
    """Load active MonHoc and CongDong items for Tkinter search/create forms."""
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT "MaMonHoc", "KyHieuMonHoc", "TenMonHoc", "SoTinChi"
            FROM "MonHoc"
            WHERE "TrangThai" = 'DangMo'
            ORDER BY "TenMonHoc" ASC
            """
        )
        subjects = list(cur.fetchall())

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
        communities = list(cur.fetchall())
    return {"subjects": subjects, "communities": communities}


def _insert_notification(cur, notif: dict | None) -> None:
    if not notif:
        return
    cur.execute(
        """
        INSERT INTO "ThongBao" (
            "MaNguoiNhan", "MaNguoiThucHien", "LoaiThongBao", "NoiDung", "LienKet"
        )
        VALUES (%s, %s, %s, %s, %s)
        """,
        (
            notif["MaNguoiNhan"],
            notif.get("MaNguoiThucHien"),
            notif["LoaiThongBao"],
            notif["NoiDung"],
            notif.get("LienKet"),
        ),
    )


def _fetch_group_row(cur, group_id: int, viewer_id: int | None = None) -> dict | None:
    if viewer_id is not None:
        cur.execute(
            f"""
            SELECT
                {_GROUP_SELECT},
                me."VaiTro" AS "VaiTroCuaToi",
                me."TrangThai" AS "TrangThaiCuaToi"
            FROM "NhomHoc" nh
            JOIN "MonHoc" mh ON mh."MaMonHoc" = nh."MaMonHoc"
            JOIN "CongDong" cd ON cd."MaCongDong" = nh."MaCongDong"
            JOIN "NguoiDung" tn ON tn."MaNguoiDung" = nh."MaTruongNhom"
            LEFT JOIN "ThanhVienNhom" me
                ON me."MaNhomHoc" = nh."MaNhomHoc" AND me."MaNguoiDung" = %s
            WHERE nh."MaNhomHoc" = %s
            """,
            (viewer_id, group_id),
        )
    else:
        cur.execute(
            f"""
            SELECT
                {_GROUP_SELECT},
                NULL::varchar AS "VaiTroCuaToi",
                NULL::varchar AS "TrangThaiCuaToi"
            FROM "NhomHoc" nh
            JOIN "MonHoc" mh ON mh."MaMonHoc" = nh."MaMonHoc"
            JOIN "CongDong" cd ON cd."MaCongDong" = nh."MaCongDong"
            JOIN "NguoiDung" tn ON tn."MaNguoiDung" = nh."MaTruongNhom"
            WHERE nh."MaNhomHoc" = %s
            """,
            (group_id,),
        )
    return cur.fetchone()


def get_group_detail(group_id: int, viewer_id: int | None = None) -> dict | None:
    """Load group header, active members, and pending join requests (if viewer is leader)."""
    with get_conn() as conn, conn.cursor() as cur:
        group = _fetch_group_row(cur, group_id, viewer_id=viewer_id)
        if not group or group.get("TrangThai") in {"BiAn", "DaXoa"}:
            return None

        cur.execute(
            """
            SELECT
                tv."MaNhomHoc",
                tv."MaNguoiDung",
                u."HoTen",
                u."MaSinhVien",
                cd."TenCongDong" AS "TenLop",
                tv."VaiTro",
                tv."TrangThai",
                tv."NgayThamGia"
            FROM "ThanhVienNhom" tv
            JOIN "NguoiDung" u ON u."MaNguoiDung" = tv."MaNguoiDung"
            LEFT JOIN "CongDong" cd ON cd."MaCongDong" = u."MaLop"
            WHERE tv."MaNhomHoc" = %s AND tv."TrangThai" = 'DaThamGia'
            ORDER BY
                CASE WHEN tv."VaiTro" = 'TruongNhom' THEN 0 ELSE 1 END,
                tv."NgayThamGia" ASC
            """,
            (group_id,),
        )
        members = list(cur.fetchall())

        pending_requests: list[dict] = []
        if viewer_id is not None and int(group["MaTruongNhom"]) == int(viewer_id):
            cur.execute(
                """
                SELECT
                    tv."MaNhomHoc",
                    tv."MaNguoiDung",
                    u."HoTen",
                    u."MaSinhVien",
                    cd."TenCongDong" AS "TenLop",
                    tv."LoiNhan",
                    tv."TrangThai",
                    tv."NgayThamGia"
                FROM "ThanhVienNhom" tv
                JOIN "NguoiDung" u ON u."MaNguoiDung" = tv."MaNguoiDung"
                LEFT JOIN "CongDong" cd ON cd."MaCongDong" = u."MaLop"
                WHERE tv."MaNhomHoc" = %s AND tv."TrangThai" = 'ChoDuyet'
                ORDER BY tv."NgayThamGia" ASC
                """,
                (group_id,),
            )
            pending_requests = list(cur.fetchall())

    return {
        "group": group,
        "members": members,
        "pending_requests": pending_requests,
    }


def search_groups(
    *,
    q: str = "",
    ma_mon_hoc: int | None = None,
    ma_cong_dong: int | None = None,
    trang_thai: str | None = None,
    only_mine: bool = False,
    viewer_id: int | None = None,
    limit: int = 30,
    offset: int = 0,
) -> dict:
    clauses = ['nh."TrangThai" NOT IN (\'BiAn\', \'DaXoa\')']
    params: list[object] = []

    if q.strip():
        pattern = f"%{q.strip()}%"
        clauses.append('(nh."TenNhom" ILIKE %s OR nh."MucTieu" ILIKE %s OR mh."TenMonHoc" ILIKE %s)')
        params.extend([pattern, pattern, pattern])
    if ma_mon_hoc is not None:
        clauses.append('nh."MaMonHoc" = %s')
        params.append(ma_mon_hoc)
    if ma_cong_dong is not None:
        clauses.append('nh."MaCongDong" = %s')
        params.append(ma_cong_dong)
    if trang_thai:
        clauses.append('nh."TrangThai" = %s')
        params.append(trang_thai)
    if only_mine and viewer_id is not None:
        clauses.append(
            """
            EXISTS (
                SELECT 1 FROM "ThanhVienNhom" mytv
                WHERE mytv."MaNhomHoc" = nh."MaNhomHoc"
                  AND mytv."MaNguoiDung" = %s
                  AND mytv."TrangThai" IN ('DaThamGia', 'ChoDuyet')
            )
            """
        )
        params.append(viewer_id)

    where_sql = f"WHERE {' AND '.join(clauses)}"

    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            f"""
            SELECT COUNT(*)::int AS total
            FROM "NhomHoc" nh
            JOIN "MonHoc" mh ON mh."MaMonHoc" = nh."MaMonHoc"
            {where_sql}
            """,
            tuple(params),
        )
        total = int(cur.fetchone()["total"])

        if viewer_id is not None:
            select_viewer = 'me."VaiTro" AS "VaiTroCuaToi", me."TrangThai" AS "TrangThaiCuaToi"'
            join_viewer = (
                'LEFT JOIN "ThanhVienNhom" me '
                'ON me."MaNhomHoc" = nh."MaNhomHoc" AND me."MaNguoiDung" = %s'
            )
            query_params: tuple[object, ...] = (viewer_id, *params, limit, offset)
        else:
            select_viewer = 'NULL::varchar AS "VaiTroCuaToi", NULL::varchar AS "TrangThaiCuaToi"'
            join_viewer = ""
            query_params = (*params, limit, offset)

        cur.execute(
            f"""
            SELECT {_GROUP_SELECT}, {select_viewer}
            FROM "NhomHoc" nh
            JOIN "MonHoc" mh ON mh."MaMonHoc" = nh."MaMonHoc"
            JOIN "CongDong" cd ON cd."MaCongDong" = nh."MaCongDong"
            JOIN "NguoiDung" tn ON tn."MaNguoiDung" = nh."MaTruongNhom"
            {join_viewer}
            {where_sql}
            ORDER BY
                CASE nh."TrangThai"
                    WHEN 'DangTuyen' THEN 0
                    WHEN 'DaDay' THEN 1
                    ELSE 2
                END,
                nh."NgayTao" DESC,
                nh."MaNhomHoc" DESC
            LIMIT %s OFFSET %s
            """,
            query_params,
        )
        items = list(cur.fetchall())

    return {"items": items, "total": total}


def create_group_transaction(
    *,
    creator_id: int,
    ma_mon_hoc: int,
    ma_cong_dong: int,
    ten_nhom: str,
    muc_tieu: str,
    so_thanh_vien_toi_da: int,
) -> dict:
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                'SELECT "MaMonHoc", "TrangThai" FROM "MonHoc" WHERE "MaMonHoc" = %s',
                (ma_mon_hoc,),
            )
            subject = cur.fetchone()
            if not subject or subject["TrangThai"] != "DangMo":
                raise DomainError("SUBJECT_NOT_FOUND")

            cur.execute(
                'SELECT "MaCongDong", "TrangThai" FROM "CongDong" WHERE "MaCongDong" = %s',
                (ma_cong_dong,),
            )
            community = cur.fetchone()
            if not community or community["TrangThai"] != "DangHoatDong":
                raise DomainError("COMMUNITY_NOT_FOUND")

            cur.execute(
                """
                INSERT INTO "NhomHoc" (
                    "MaMonHoc", "MaCongDong", "MaTruongNhom",
                    "TenNhom", "MucTieu", "SoThanhVienHienTai", "SoThanhVienToiDa", "TrangThai"
                )
                VALUES (%s, %s, %s, %s, %s, 1, %s, 'DangTuyen')
                RETURNING "MaNhomHoc"
                """,
                (ma_mon_hoc, ma_cong_dong, creator_id, ten_nhom, muc_tieu, so_thanh_vien_toi_da),
            )
            group_id = int(cur.fetchone()["MaNhomHoc"])

            cur.execute(
                """
                INSERT INTO "ThanhVienNhom" ("MaNhomHoc", "MaNguoiDung", "VaiTro", "TrangThai", "LoiNhan")
                VALUES (%s, %s, 'TruongNhom', 'DaThamGia', NULL)
                """,
                (group_id, creator_id),
            )
            group = _fetch_group_row(cur, group_id, viewer_id=creator_id)
        conn.commit()
    return group


def join_group_transaction(*, group_id: int, user_id: int, loi_nhan: str | None) -> dict:
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT "MaNhomHoc", "MaTruongNhom", "TenNhom",
                       "SoThanhVienHienTai", "SoThanhVienToiDa", "TrangThai"
                FROM "NhomHoc"
                WHERE "MaNhomHoc" = %s
                FOR UPDATE
                """,
                (group_id,),
            )
            group = cur.fetchone()
            if not group:
                raise DomainError("GROUP_NOT_FOUND")
            if group["TrangThai"] in {"DaDong", "BiAn", "DaXoa"}:
                raise DomainError("GROUP_CLOSED")
            if group["TrangThai"] == "DaDay" or int(group["SoThanhVienHienTai"]) >= int(group["SoThanhVienToiDa"]):
                raise DomainError("GROUP_FULL")

            cur.execute(
                """
                SELECT "TrangThai"
                FROM "ThanhVienNhom"
                WHERE "MaNhomHoc" = %s AND "MaNguoiDung" = %s
                FOR UPDATE
                """,
                (group_id, user_id),
            )
            existing = cur.fetchone()
            if existing:
                if existing["TrangThai"] == "DaThamGia":
                    raise DomainError("ALREADY_MEMBER")
                if existing["TrangThai"] == "ChoDuyet":
                    raise DomainError("ALREADY_PENDING")
                cur.execute(
                    """
                    UPDATE "ThanhVienNhom"
                    SET "VaiTro" = 'ThanhVien',
                        "TrangThai" = 'ChoDuyet',
                        "LoiNhan" = %s,
                        "NgayThamGia" = NOW()
                    WHERE "MaNhomHoc" = %s AND "MaNguoiDung" = %s
                    RETURNING "MaNhomHoc", "MaNguoiDung", "VaiTro", "TrangThai", "LoiNhan", "NgayThamGia"
                    """,
                    (loi_nhan, group_id, user_id),
                )
            else:
                cur.execute(
                    """
                    INSERT INTO "ThanhVienNhom" ("MaNhomHoc", "MaNguoiDung", "VaiTro", "TrangThai", "LoiNhan")
                    VALUES (%s, %s, 'ThanhVien', 'ChoDuyet', %s)
                    RETURNING "MaNhomHoc", "MaNguoiDung", "VaiTro", "TrangThai", "LoiNhan", "NgayThamGia"
                    """,
                    (group_id, user_id, loi_nhan),
                )
            membership = dict(cur.fetchone())

            cur.execute('SELECT "HoTen" FROM "NguoiDung" WHERE "MaNguoiDung" = %s', (user_id,))
            applicant = cur.fetchone()
            applicant_name = applicant["HoTen"] if applicant else f"Sinh viên #{user_id}"

            notif = {
                "MaNguoiNhan": int(group["MaTruongNhom"]),
                "MaNguoiThucHien": user_id,
                "LoaiThongBao": "NhomHoc",
                "NoiDung": f"{applicant_name} đã gửi yêu cầu tham gia nhóm '{group['TenNhom']}'.",
                "LienKet": f"/groups/{group_id}",
            }
            _insert_notification(cur, notif)
        conn.commit()
    return {"membership": membership, "notification": notif}


def review_join_request_transaction(
    *,
    group_id: int,
    leader_id: int,
    target_user_id: int,
    decision: str,
) -> dict:
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT "MaNhomHoc", "MaTruongNhom", "TenNhom",
                       "SoThanhVienHienTai", "SoThanhVienToiDa", "TrangThai"
                FROM "NhomHoc"
                WHERE "MaNhomHoc" = %s
                FOR UPDATE
                """,
                (group_id,),
            )
            group = cur.fetchone()
            if not group:
                raise DomainError("GROUP_NOT_FOUND")
            if int(group["MaTruongNhom"]) != int(leader_id):
                raise DomainError("NOT_LEADER")
            if group["TrangThai"] in {"DaDong", "BiAn", "DaXoa"}:
                raise DomainError("GROUP_CLOSED")

            cur.execute(
                """
                SELECT "TrangThai"
                FROM "ThanhVienNhom"
                WHERE "MaNhomHoc" = %s AND "MaNguoiDung" = %s
                FOR UPDATE
                """,
                (group_id, target_user_id),
            )
            req_row = cur.fetchone()
            if not req_row:
                raise DomainError("REQUEST_NOT_FOUND")
            if req_row["TrangThai"] != "ChoDuyet":
                raise DomainError("REQUEST_NOT_PENDING")

            if decision == "DaThamGia":
                cur.execute(
                    """
                    SELECT COUNT(*)::int AS active_cnt
                    FROM "ThanhVienNhom"
                    WHERE "MaNhomHoc" = %s AND "TrangThai" = 'DaThamGia'
                    """,
                    (group_id,),
                )
                active_cnt = int(cur.fetchone()["active_cnt"])
                max_cap = int(group["SoThanhVienToiDa"])
                if active_cnt >= max_cap:
                    cur.execute(
                        'UPDATE "NhomHoc" SET "TrangThai" = \'DaDay\', "SoThanhVienHienTai" = %s WHERE "MaNhomHoc" = %s',
                        (active_cnt, group_id),
                    )
                    conn.commit()
                    raise DomainError("GROUP_FULL", current_count=active_cnt, max_capacity=max_cap)

                cur.execute(
                    """
                    UPDATE "ThanhVienNhom"
                    SET "VaiTro" = 'ThanhVien', "TrangThai" = 'DaThamGia', "NgayThamGia" = NOW()
                    WHERE "MaNhomHoc" = %s AND "MaNguoiDung" = %s
                    """,
                    (group_id, target_user_id),
                )
                new_count = active_cnt + 1
                new_status = "DaDay" if new_count >= max_cap else "DangTuyen"
                cur.execute(
                    """
                    UPDATE "NhomHoc"
                    SET "SoThanhVienHienTai" = %s, "TrangThai" = %s
                    WHERE "MaNhomHoc" = %s
                    """,
                    (new_count, new_status, group_id),
                )
                notif_msg = f"Yêu cầu tham gia nhóm '{group['TenNhom']}' của bạn đã được chấp nhận."
            else:
                cur.execute(
                    """
                    UPDATE "ThanhVienNhom"
                    SET "TrangThai" = 'TuChoi'
                    WHERE "MaNhomHoc" = %s AND "MaNguoiDung" = %s
                    """,
                    (group_id, target_user_id),
                )
                notif_msg = f"Yêu cầu tham gia nhóm '{group['TenNhom']}' của bạn đã bị từ chối."

            notif = {
                "MaNguoiNhan": int(target_user_id),
                "MaNguoiThucHien": int(leader_id),
                "LoaiThongBao": "NhomHoc",
                "NoiDung": notif_msg,
                "LienKet": f"/groups/{group_id}",
            }
            _insert_notification(cur, notif)
            updated_group = _fetch_group_row(cur, group_id, viewer_id=leader_id)
        conn.commit()
    return {"group": updated_group, "notification": notif}


def update_capacity_transaction(*, group_id: int, leader_id: int, new_max: int) -> dict:
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT "MaNhomHoc", "MaTruongNhom", "SoThanhVienHienTai", "SoThanhVienToiDa", "TrangThai"
                FROM "NhomHoc"
                WHERE "MaNhomHoc" = %s
                FOR UPDATE
                """,
                (group_id,),
            )
            group = cur.fetchone()
            if not group:
                raise DomainError("GROUP_NOT_FOUND")
            if int(group["MaTruongNhom"]) != int(leader_id):
                raise DomainError("NOT_LEADER")
            if group["TrangThai"] in {"DaDong", "BiAn", "DaXoa"}:
                raise DomainError("GROUP_CLOSED")

            cur.execute(
                """
                SELECT COUNT(*)::int AS active_cnt
                FROM "ThanhVienNhom"
                WHERE "MaNhomHoc" = %s AND "TrangThai" = 'DaThamGia'
                """,
                (group_id,),
            )
            active_cnt = int(cur.fetchone()["active_cnt"])
            if new_max < active_cnt:
                raise DomainError("CAPACITY_BELOW_CURRENT", current_count=active_cnt)

            new_status = "DaDay" if active_cnt >= new_max else "DangTuyen"
            cur.execute(
                """
                UPDATE "NhomHoc"
                SET "SoThanhVienHienTai" = %s,
                    "SoThanhVienToiDa" = %s,
                    "TrangThai" = %s
                WHERE "MaNhomHoc" = %s
                """,
                (active_cnt, new_max, new_status, group_id),
            )
            updated = _fetch_group_row(cur, group_id, viewer_id=leader_id)
        conn.commit()
    return updated


def transfer_and_leave_transaction(
    *,
    group_id: int,
    user_id: int,
    new_leader_id: int | None = None,
) -> dict:
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT "MaNhomHoc", "MaTruongNhom", "TenNhom",
                       "SoThanhVienHienTai", "SoThanhVienToiDa", "TrangThai"
                FROM "NhomHoc"
                WHERE "MaNhomHoc" = %s
                FOR UPDATE
                """,
                (group_id,),
            )
            group = cur.fetchone()
            if not group:
                raise DomainError("GROUP_NOT_FOUND")
            if group["TrangThai"] in {"DaDong", "BiAn", "DaXoa"}:
                raise DomainError("GROUP_CLOSED")

            cur.execute(
                """
                SELECT "MaNguoiDung", "VaiTro", "TrangThai"
                FROM "ThanhVienNhom"
                WHERE "MaNhomHoc" = %s AND "TrangThai" = 'DaThamGia'
                FOR UPDATE
                """,
                (group_id,),
            )
            active_rows = list(cur.fetchall())
            active_ids = {int(r["MaNguoiDung"]) for r in active_rows}
            if int(user_id) not in active_ids:
                raise DomainError("NOT_MEMBER")

            is_leader = int(group["MaTruongNhom"]) == int(user_id)
            other_ids = [uid for uid in active_ids if uid != int(user_id)]
            notif: dict | None = None

            if not is_leader:
                cur.execute(
                    'DELETE FROM "ThanhVienNhom" WHERE "MaNhomHoc" = %s AND "MaNguoiDung" = %s',
                    (group_id, user_id),
                )
                new_count = len(other_ids)
                new_status = (
                    "DangTuyen"
                    if group["TrangThai"] == "DaDay" and new_count < int(group["SoThanhVienToiDa"])
                    else group["TrangThai"]
                )
                cur.execute(
                    """
                    UPDATE "NhomHoc"
                    SET "SoThanhVienHienTai" = %s, "TrangThai" = %s
                    WHERE "MaNhomHoc" = %s
                    """,
                    (new_count, new_status, group_id),
                )
                action = "member_left"
            elif not other_ids:
                cur.execute(
                    'DELETE FROM "ThanhVienNhom" WHERE "MaNhomHoc" = %s AND "MaNguoiDung" = %s',
                    (group_id, user_id),
                )
                cur.execute(
                    """
                    UPDATE "ThanhVienNhom"
                    SET "TrangThai" = 'TuChoi'
                    WHERE "MaNhomHoc" = %s AND "TrangThai" = 'ChoDuyet'
                    """,
                    (group_id,),
                )
                cur.execute(
                    """
                    UPDATE "NhomHoc"
                    SET "SoThanhVienHienTai" = 0, "TrangThai" = 'DaDong'
                    WHERE "MaNhomHoc" = %s
                    """,
                    (group_id,),
                )
                action = "group_closed"
            else:
                if new_leader_id is None:
                    raise DomainError("NEW_LEADER_REQUIRED")
                if int(new_leader_id) == int(user_id) or int(new_leader_id) not in other_ids:
                    raise DomainError("INVALID_SUCCESSOR")

                cur.execute(
                    """
                    UPDATE "ThanhVienNhom"
                    SET "VaiTro" = 'TruongNhom'
                    WHERE "MaNhomHoc" = %s AND "MaNguoiDung" = %s
                    """,
                    (group_id, new_leader_id),
                )
                cur.execute(
                    'DELETE FROM "ThanhVienNhom" WHERE "MaNhomHoc" = %s AND "MaNguoiDung" = %s',
                    (group_id, user_id),
                )
                new_count = len(other_ids)
                new_status = (
                    "DangTuyen"
                    if group["TrangThai"] == "DaDay" and new_count < int(group["SoThanhVienToiDa"])
                    else group["TrangThai"]
                )
                cur.execute(
                    """
                    UPDATE "NhomHoc"
                    SET "MaTruongNhom" = %s,
                        "SoThanhVienHienTai" = %s,
                        "TrangThai" = %s
                    WHERE "MaNhomHoc" = %s
                    """,
                    (new_leader_id, new_count, new_status, group_id),
                )
                notif = {
                    "MaNguoiNhan": int(new_leader_id),
                    "MaNguoiThucHien": int(user_id),
                    "LoaiThongBao": "NhomHoc",
                    "NoiDung": f"Bạn đã được bàn giao làm Trưởng nhóm '{group['TenNhom']}'.",
                    "LienKet": f"/groups/{group_id}",
                }
                _insert_notification(cur, notif)
                action = "leader_transferred_and_left"

            updated_group = _fetch_group_row(cur, group_id, viewer_id=user_id)
        conn.commit()
    return {"action": action, "group": updated_group, "notification": notif}


def remove_member_transaction(
    *,
    group_id: int,
    leader_id: int,
    target_user_id: int,
) -> dict:
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT "MaNhomHoc", "MaTruongNhom", "TenNhom",
                       "SoThanhVienHienTai", "SoThanhVienToiDa", "TrangThai"
                FROM "NhomHoc"
                WHERE "MaNhomHoc" = %s
                FOR UPDATE
                """,
                (group_id,),
            )
            group = cur.fetchone()
            if not group:
                raise DomainError("GROUP_NOT_FOUND")
            if group["TrangThai"] in {"DaDong", "BiAn", "DaXoa"}:
                raise DomainError("GROUP_CLOSED")
            if int(group["MaTruongNhom"]) != int(leader_id):
                raise DomainError("NOT_LEADER")
            if int(target_user_id) == int(leader_id):
                raise DomainError("CANNOT_REMOVE_SELF")

            cur.execute(
                """
                SELECT "MaNguoiDung"
                FROM "ThanhVienNhom"
                WHERE "MaNhomHoc" = %s AND "TrangThai" = 'DaThamGia'
                FOR UPDATE
                """,
                (group_id,),
            )
            active_ids = {int(r["MaNguoiDung"]) for r in cur.fetchall()}
            if int(target_user_id) not in active_ids:
                raise DomainError("TARGET_NOT_MEMBER")

            cur.execute(
                'DELETE FROM "ThanhVienNhom" WHERE "MaNhomHoc" = %s AND "MaNguoiDung" = %s',
                (group_id, target_user_id),
            )
            new_count = max(0, len(active_ids) - 1)
            new_status = (
                "DangTuyen"
                if group["TrangThai"] == "DaDay" and new_count < int(group["SoThanhVienToiDa"])
                else group["TrangThai"]
            )
            cur.execute(
                """
                UPDATE "NhomHoc"
                SET "SoThanhVienHienTai" = %s, "TrangThai" = %s
                WHERE "MaNhomHoc" = %s
                """,
                (new_count, new_status, group_id),
            )
            notif = {
                "MaNguoiNhan": int(target_user_id),
                "MaNguoiThucHien": int(leader_id),
                "LoaiThongBao": "NhomHoc",
                "NoiDung": f"Bạn đã bị xóa khỏi nhóm học '{group['TenNhom']}' bởi Trưởng nhóm.",
                "LienKet": f"/groups/{group_id}",
            }
            _insert_notification(cur, notif)
            updated_group = _fetch_group_row(cur, group_id, viewer_id=leader_id)
        conn.commit()
    return {"group": updated_group, "notification": notif}


def disband_group_transaction(
    *,
    group_id: int,
    leader_id: int,
) -> dict:
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT "MaNhomHoc", "MaTruongNhom", "TenNhom",
                       "SoThanhVienHienTai", "SoThanhVienToiDa", "TrangThai"
                FROM "NhomHoc"
                WHERE "MaNhomHoc" = %s
                FOR UPDATE
                """,
                (group_id,),
            )
            group = cur.fetchone()
            if not group:
                raise DomainError("GROUP_NOT_FOUND")
            if group["TrangThai"] in {"DaDong", "BiAn", "DaXoa"}:
                raise DomainError("GROUP_CLOSED")
            if int(group["MaTruongNhom"]) != int(leader_id):
                raise DomainError("NOT_LEADER")

            cur.execute(
                """
                SELECT "MaNguoiDung"
                FROM "ThanhVienNhom"
                WHERE "MaNhomHoc" = %s AND "TrangThai" = 'DaThamGia'
                FOR UPDATE
                """,
                (group_id,),
            )
            other_ids = [int(r["MaNguoiDung"]) for r in cur.fetchall() if int(r["MaNguoiDung"]) != int(leader_id)]

            cur.execute(
                """
                UPDATE "ThanhVienNhom"
                SET "TrangThai" = 'TuChoi'
                WHERE "MaNhomHoc" = %s AND "TrangThai" = 'ChoDuyet'
                """,
                (group_id,),
            )
            cur.execute(
                """
                DELETE FROM "ThanhVienNhom"
                WHERE "MaNhomHoc" = %s AND "TrangThai" = 'DaThamGia'
                """,
                (group_id,),
            )
            cur.execute(
                """
                UPDATE "NhomHoc"
                SET "SoThanhVienHienTai" = 0, "TrangThai" = 'DaDong'
                WHERE "MaNhomHoc" = %s
                """,
                (group_id,),
            )
            notifications: list[dict] = []
            for uid in other_ids:
                notif = {
                    "MaNguoiNhan": uid,
                    "MaNguoiThucHien": int(leader_id),
                    "LoaiThongBao": "NhomHoc",
                    "NoiDung": f"Nhóm học '{group['TenNhom']}' đã được Trưởng nhóm giải tán/đóng.",
                    "LienKet": f"/groups/{group_id}",
                }
                _insert_notification(cur, notif)
                notifications.append(notif)
            updated_group = _fetch_group_row(cur, group_id, viewer_id=leader_id)
        conn.commit()
    return {"group": updated_group, "notifications": notifications}
