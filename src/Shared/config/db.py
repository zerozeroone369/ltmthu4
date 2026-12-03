"""PostgreSQL database connection helper with a lightweight persistent TCP connection pool (psycopg3)."""
from __future__ import annotations

from contextlib import contextmanager
import os
import queue
import threading
import time

import psycopg
from dotenv import load_dotenv
from psycopg.pq import TransactionStatus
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

POOL_MAX_SIZE = 8
POOL_MAX_IDLE_SECONDS = 120.0

_pool_lock = threading.Lock()
_pool_url: str = ""
_pool_idle: list[tuple[psycopg.Connection, float]] = []
_recycle_queue: queue.Queue[tuple[str, psycopg.Connection]] = queue.Queue()
_recycler_started = False


def _extract_pg_hostname(url: str) -> str:
    after_scheme = url.split("://", 1)[1]
    authority = after_scheme.split("/", 1)[0].split("?", 1)[0]
    hostport = authority.rsplit("@", 1)[-1]
    return hostport.rsplit(":", 1)[0].strip("[]").lower()


def _normalize_database_url(url: str) -> str:
    """Append sslmode=require for non-local PostgreSQL URLs when sslmode is omitted."""
    cleaned = url.strip()
    if not cleaned or "://" not in cleaned or "sslmode=" in cleaned.lower():
        return cleaned
    hostname = _extract_pg_hostname(cleaned)
    if hostname and hostname not in {"localhost", "127.0.0.1", "::1"}:
        sep = "&" if "?" in cleaned else "?"
        return f"{cleaned}{sep}sslmode=require"
    return cleaned


def get_database_url() -> str:
    """Resolve DATABASE_URL dynamically so .env or runtime env updates take effect."""
    raw = os.getenv("DATABASE_URL", "") or DATABASE_URL
    return _normalize_database_url(raw)


def _safe_close(conn: psycopg.Connection | None) -> None:
    if conn is None:
        return
    try:
        conn.close()
    except Exception:
        pass


def _open_new_conn(url: str) -> psycopg.Connection:
    return psycopg.connect(
        url,
        row_factory=dict_row,
        connect_timeout=10,
        keepalives=1,
        keepalives_idle=30,
        keepalives_interval=10,
        keepalives_count=3,
    )


def _ensure_recycler_started() -> None:
    global _recycler_started
    if _recycler_started:
        return
    with _pool_lock:
        if _recycler_started:
            return
        _recycler_started = True
        threading.Thread(target=_recycler_loop, name="pg-pool-recycler", daemon=True).start()


def _recycler_loop() -> None:
    """Reset open read transactions asynchronously so caller threads never wait an extra RTT."""
    while True:
        url, conn = _recycle_queue.get()
        try:
            if conn.closed or conn.broken:
                _safe_close(conn)
                continue
            if conn.info.transaction_status != TransactionStatus.IDLE:
                conn.rollback()
            if conn.closed or conn.broken:
                _safe_close(conn)
                continue
            _put_idle_conn(url, conn)
        except Exception:
            _safe_close(conn)


def _put_idle_conn(url: str, conn: psycopg.Connection) -> None:
    to_close: psycopg.Connection | None = None
    with _pool_lock:
        if _pool_url != url or len(_pool_idle) >= POOL_MAX_SIZE:
            to_close = conn
        else:
            _pool_idle.append((conn, time.monotonic()))
    if to_close is not None:
        _safe_close(to_close)


def _acquire_conn(url: str) -> psycopg.Connection:
    stale: list[psycopg.Connection] = []
    chosen: psycopg.Connection | None = None
    now = time.monotonic()

    with _pool_lock:
        global _pool_url
        if _pool_url != url:
            stale.extend(c for c, _ in _pool_idle)
            _pool_idle.clear()
            _pool_url = url
        else:
            while _pool_idle:
                conn, ts = _pool_idle.pop()
                if conn.closed or conn.broken or (now - ts) > POOL_MAX_IDLE_SECONDS:
                    stale.append(conn)
                    continue
                chosen = conn
                break

    for c in stale:
        _safe_close(c)

    if chosen is not None:
        return chosen
    return _open_new_conn(url)


def _release_conn(url: str, conn: psycopg.Connection, *, broken: bool = False) -> None:
    if broken or conn.closed or conn.broken:
        _safe_close(conn)
        return
    try:
        tx_status = conn.info.transaction_status
    except Exception:
        _safe_close(conn)
        return
    if tx_status == TransactionStatus.IDLE:
        _put_idle_conn(url, conn)
        return
    _ensure_recycler_started()
    _recycle_queue.put((url, conn))


def close_pool() -> None:
    """Close all idle PostgreSQL connections in the pool."""
    with _pool_lock:
        conns = [c for c, _ in _pool_idle]
        _pool_idle.clear()
    for c in conns:
        _safe_close(c)


def warmup_pool(count: int = 3) -> None:
    """Pre-establish warm PostgreSQL TCP+SSL connections in background threads on Server start."""
    url = get_database_url()
    if not url:
        return
    target = max(1, min(int(count), POOL_MAX_SIZE))

    def _one() -> None:
        try:
            with _pool_lock:
                global _pool_url
                if _pool_url != url:
                    old = [c for c, _ in _pool_idle]
                    _pool_idle.clear()
                    _pool_url = url
                else:
                    old = []
                if len(_pool_idle) >= target:
                    return
            for c in old:
                _safe_close(c)
            conn = _open_new_conn(url)
            _put_idle_conn(url, conn)
        except Exception:
            pass

    for idx in range(target):
        threading.Thread(target=_one, name=f"pg-warmup-{idx + 1}", daemon=True).start()


@contextmanager
def get_conn():
    url = get_database_url()
    if not url:
        raise RuntimeError("Chưa cấu hình biến môi trường DATABASE_URL cho PostgreSQL.")
    conn = _acquire_conn(url)
    broken = False
    try:
        yield conn
    except BaseException:
        broken = conn.closed or conn.broken
        if not broken:
            try:
                conn.rollback()
            except Exception:
                broken = True
        raise
    finally:
        _release_conn(url, conn, broken=broken)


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
