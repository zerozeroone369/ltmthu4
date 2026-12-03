"""Xác thực phiên JWT & kiểm tra tài khoản NguoiDung thuần Python (không phụ thuộc Web/HTTP)."""
from __future__ import annotations

from datetime import UTC, datetime, timedelta
import os
from threading import Lock
import time
import uuid

from dotenv import load_dotenv
import jwt

from src.Shared.config.db import get_conn, get_database_url
from src.Shared.errors import AppError

load_dotenv()

_DEFAULT_DEV_SECRET = "dev-secret-change-in-env"
JWT_SECRET = os.getenv("JWT_SECRET", _DEFAULT_DEV_SECRET)
JWT_ALG = "HS256"


def _parse_expire_minutes(raw: str | None, default: int = 1440) -> int:
    try:
        val = int((raw or "").strip())
        return val if val > 0 else default
    except (TypeError, ValueError):
        return default


JWT_EXPIRE_MINUTES = _parse_expire_minutes(os.getenv("JWT_EXPIRE_MINUTES"))

_REVOKED_LOCK = Lock()
_REVOKED_TOKENS: dict[str, float] = {}
_USER_TOKEN_GENERATION: dict[int, int] = {}

_AUTH_CACHE_LOCK = Lock()
_AUTH_STATE_CACHE: dict[int, tuple[dict | None, float]] = {}
_AUTH_CACHE_TTL_SECONDS = 15.0


def invalidate_user_auth_cache(user_id: int | None = None) -> None:
    """Xóa bộ nhớ đệm trạng thái tài khoản NguoiDung (khi khóa/đổi vai trò/cập nhật hồ sơ)."""
    with _AUTH_CACHE_LOCK:
        if user_id is None:
            _AUTH_STATE_CACHE.clear()
        else:
            _AUTH_STATE_CACHE.pop(int(user_id), None)


def is_production_mode() -> bool:
    return os.getenv("ENV_MODE", "").strip().lower() == "production"


def get_jwt_secret() -> str:
    env_secret = os.getenv("JWT_SECRET", "").strip()
    if is_production_mode():
        secret = env_secret or ("" if JWT_SECRET == _DEFAULT_DEV_SECRET else JWT_SECRET.strip())
        if not secret or secret == _DEFAULT_DEV_SECRET:
            raise RuntimeError("ENV_MODE=production yêu cầu JWT_SECRET riêng, không dùng khóa mặc định.")
        return secret
    return env_secret or JWT_SECRET


def _prune_revoked_locked(now_ts: float) -> None:
    expired = [jti for jti, exp_ts in _REVOKED_TOKENS.items() if exp_ts <= now_ts]
    for jti in expired:
        _REVOKED_TOKENS.pop(jti, None)


def revoke_token(payload: dict) -> None:
    """Đánh dấu JTI của phiên đăng nhập đã đăng xuất cho tới lúc hết hạn."""
    jti = payload.get("jti")
    if not jti:
        return
    now_ts = datetime.now(UTC).timestamp()
    exp_val = payload.get("exp")
    exp_ts = float(exp_val) if exp_val is not None else now_ts + JWT_EXPIRE_MINUTES * 60
    with _REVOKED_LOCK:
        _prune_revoked_locked(now_ts)
        _REVOKED_TOKENS[str(jti)] = exp_ts


def revoke_user_tokens(user_id: int) -> None:
    """Vô hiệu hóa toàn bộ phiên cũ của người dùng (khi đổi mật khẩu, quên mật khẩu hoặc bị khóa)."""
    with _REVOKED_LOCK:
        _USER_TOKEN_GENERATION[int(user_id)] = _USER_TOKEN_GENERATION.get(int(user_id), 0) + 1
    invalidate_user_auth_cache(user_id)


def is_token_revoked(payload: dict) -> bool:
    jti = payload.get("jti")
    now_ts = datetime.now(UTC).timestamp()
    with _REVOKED_LOCK:
        _prune_revoked_locked(now_ts)
        if jti and str(jti) in _REVOKED_TOKENS:
            return True
        sub = payload.get("sub")
        if sub is not None:
            try:
                uid = int(sub)
                min_gen = _USER_TOKEN_GENERATION.get(uid, 0)
                if min_gen > int(payload.get("tver", 0)):
                    return True
            except (TypeError, ValueError):
                pass
        return False


def clear_revoked_tokens() -> None:
    with _REVOKED_LOCK:
        _REVOKED_TOKENS.clear()
        _USER_TOKEN_GENERATION.clear()
    invalidate_user_auth_cache(None)


def create_access_token(
    user_id: int,
    email: str,
    role: str,
    expires_minutes: int | None = None,
) -> tuple[str, int]:
    """Tạo chuỗi token phiên HS256 và trả về `(token, expires_in_seconds)`."""
    ttl_minutes = expires_minutes if expires_minutes is not None else JWT_EXPIRE_MINUTES
    now = datetime.now(UTC)
    exp = now + timedelta(minutes=ttl_minutes)
    with _REVOKED_LOCK:
        token_gen = _USER_TOKEN_GENERATION.get(int(user_id), 0)
    payload = {
        "sub": str(user_id),
        "email": email,
        "role": role,
        "jti": uuid.uuid4().hex,
        "tver": token_gen,
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
    }
    token = jwt.encode(payload, get_jwt_secret(), algorithm=JWT_ALG)
    return token, ttl_minutes * 60


def fetch_active_user_auth_state(user_id: int) -> dict | None:
    """Đọc trạng thái hoạt động và vai trò hiện tại từ bảng NguoiDung (có đệm TTL ngắn trong RAM)."""
    if not get_database_url():
        if is_production_mode():
            raise RuntimeError("ENV_MODE=production yêu cầu cấu hình DATABASE_URL để xác thực người dùng.")
        return {"_db_disabled": True}

    uid = int(user_id)
    now = time.monotonic()
    with _AUTH_CACHE_LOCK:
        cached = _AUTH_STATE_CACHE.get(uid)
        if cached is not None and (now - cached[1]) < _AUTH_CACHE_TTL_SECONDS:
            return dict(cached[0]) if isinstance(cached[0], dict) else cached[0]

    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT "MaNguoiDung", "TrangThai", "VaiTro", "Email", "HoTen", "MaLop"
            FROM "NguoiDung"
            WHERE "MaNguoiDung" = %s
            """,
            (uid,),
        )
        row = cur.fetchone()

    with _AUTH_CACHE_LOCK:
        _AUTH_STATE_CACHE[uid] = (dict(row) if isinstance(row, dict) else row, time.monotonic())
    return row


def decode_and_validate_token(token: str) -> dict:
    """Giải mã JWT, kiểm tra thu hồi phiên và đối chiếu trạng thái tài khoản trên NguoiDung."""
    cleaned = (token or "").strip()
    if cleaned[:7].lower() == "bearer ":
        cleaned = cleaned[7:].strip()
    if not cleaned:
        raise AppError(401, "Thiếu mã phiên xác thực (Token).")

    try:
        secret = get_jwt_secret()
    except RuntimeError as exc:
        raise AppError(500, str(exc)) from exc
    try:
        payload = jwt.decode(cleaned, secret, algorithms=[JWT_ALG])
    except Exception as exc:
        raise AppError(401, f"Token không hợp lệ hoặc đã hết hạn: {exc}") from exc

    sub = payload.get("sub")
    if not sub:
        raise AppError(401, "Token thiếu thông tin người dùng.")
    try:
        user_id = int(sub)
    except (TypeError, ValueError) as exc:
        raise AppError(401, "Định dạng mã người dùng trong token không hợp lệ.") from exc

    if is_token_revoked(payload):
        raise AppError(401, "Phiên đăng nhập đã đăng xuất, vui lòng đăng nhập lại.")

    payload["user_id"] = user_id
    try:
        state = fetch_active_user_auth_state(user_id)
    except RuntimeError as exc:
        raise AppError(503, str(exc)) from exc
    if state and state.get("_db_disabled"):
        if is_production_mode():
            raise AppError(503, "Không thể bỏ qua kiểm tra CSDL trong ENV_MODE=production.")
        return payload
    if not state or state.get("TrangThai") != "HoatDong":
        raise AppError(401, "Tài khoản không hoạt động hoặc đã bị khóa.")

    payload["role"] = state["VaiTro"]
    payload["email"] = state["Email"]
    payload["full_name"] = state["HoTen"]
    payload["class_id"] = state.get("MaLop")
    return payload


def verify_token(token: str = "") -> dict:
    """Xác thực chuỗi token phiên gửi kèm trong gói tin TCP."""
    return decode_and_validate_token(token)


def optional_user(token: str = "") -> dict | None:
    """Giải mã token nếu Client có gửi kèm; cho phép khách vãng lai nếu rỗng."""
    cleaned = (token or "").strip()
    if not cleaned:
        return None
    return decode_and_validate_token(cleaned)


def require_admin(user: dict) -> dict:
    """Kiểm tra quyền Quản trị viên (QuanTriVien)."""
    if user.get("role") != "QuanTriVien":
        raise AppError(403, "Chỉ Quản trị viên (QuanTriVien) được phép thực hiện.")
    return user
