"""PostgreSQL database connection helper using psycopg3."""
import os
from contextlib import contextmanager
from urllib.parse import urlsplit

import psycopg
from dotenv import load_dotenv
from psycopg.rows import dict_row

load_dotenv()
DATABASE_URL = os.getenv("DATABASE_URL", "")

CORE_TABLES: tuple[str, ...] = (
    "CongDong",
    "NguoiDung",
    "KetBan",
    "BaiViet",
    "BinhLuan",
    "TuongTac",
    "TinNhan",
    "MonHoc",
    "TaiLieu",
    "DanhGiaTaiLieu",
    "CauHoi",
    "CauTraLoi",
    "BinhChonCauTraLoi",
    "NhomHoc",
    "ThanhVienNhom",
    "TinTruong",
    "ThongBao",
    "BaoCaoViPham",
)


def _normalize_database_url(url: str) -> str:
    """Append sslmode=require for non-local PostgreSQL URLs when sslmode is omitted."""
    cleaned = url.strip()
    if not cleaned or "://" not in cleaned or "sslmode=" in cleaned.lower():
        return cleaned
    parsed = urlsplit(cleaned)
    hostname = (parsed.hostname or "").lower()
    if hostname and hostname not in {"localhost", "127.0.0.1", "::1"}:
        sep = "&" if "?" in cleaned else "?"
        return f"{cleaned}{sep}sslmode=require"
    return cleaned


def get_database_url() -> str:
    """Resolve DATABASE_URL dynamically so .env or runtime env updates take effect."""
    raw = os.getenv("DATABASE_URL", "") or DATABASE_URL
    return _normalize_database_url(raw)


@contextmanager
def get_conn():
    url = get_database_url()
    if not url:
        raise RuntimeError("Chưa cấu hình biến môi trường DATABASE_URL cho PostgreSQL.")
    conn = psycopg.connect(url, row_factory=dict_row, connect_timeout=10)
    try:
        yield conn
    finally:
        conn.close()


def check_db_health() -> dict:
    url = get_database_url()
    if not url:
        return {"connected": False, "detail": "Chưa gắn DATABASE_URL"}
    try:
        with get_conn() as conn, conn.cursor() as cur:
            cur.execute(
                """
                SELECT table_name
                FROM information_schema.tables
                WHERE table_schema = %s AND table_type = 'BASE TABLE'
                """,
                ("public",),
            )
            existing = {row["table_name"] for row in cur.fetchall()}
            missing = [table for table in CORE_TABLES if table not in existing]
            return {
                "connected": True,
                "tables": len(existing),
                "core_tables": len(CORE_TABLES) - len(missing),
                "schema_ready": not missing,
                "missing_tables": missing,
            }
    except (psycopg.Error, OSError, RuntimeError) as exc:
        return {"connected": False, "detail": str(exc)}
