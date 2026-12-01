"""
Máy chủ Python Server – Client (FastAPI + WebSocket + PostgreSQL) deploy lên Render.
Cung cấp:
  - /ws           : Kênh WebSocket hai chiều cho App Desktop Tkinter
  - /api/m01..m10 : Các Controller theo 10 Module MVC
  - /health       : Kiểm tra kết nối PostgreSQL 18 bảng & trạng thái Server cho Render
  - /             : Trang Giám sát trạng thái Server (dành cho giảng viên kiểm tra link Cloud)
  - /docs         : Tài liệu API Swagger của FastAPI
"""
import asyncio
from contextlib import asynccontextmanager
import json
import logging
import os

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse

from src.Shared.config.db import check_db_health, get_database_url
from src.Shared.middlewares.auth_middleware import decode_and_validate_token
from src.Shared.middlewares.realtime_helper import manager

logger = logging.getLogger(__name__)

from src.Modules.M01_Auth_TaiKhoan__TuAnh.Controllers.m01_controller import router as m01_router
from src.Modules.M02_CongDong_5Cap__Duy.Controllers.m02_controller import router as m02_router
from src.Modules.M03_BaiViet_KetBan__Duy.Controllers.m03_controller import router as m03_router
from src.Modules.M04_TaiLieu_TepTin__Huy.Controllers.m04_controller import router as m04_router
from src.Modules.M05_HoiDap_QA__Huy.Controllers.m05_controller import router as m05_router
from src.Modules.M06_NhomHoc__Bao.Controllers.m06_controller import router as m06_router
from src.Modules.M07_Campus__Bao.Controllers.m07_controller import router as m07_router
from src.Modules.M08_BangTin_RiengTu__Thai.Controllers.m08_controller import router as m08_router
from src.Modules.M09_Chat_ThongBao_Realtime__Thai.Controllers.m09_controller import (
    handle_websocket_message,
    router as m09_router,
)
from src.Modules.M10_QuanTri_KiemDuyet__TuAnh.Controllers.m10_controller import router as m10_router

load_dotenv()


DEFAULT_ADMIN_EMAIL = "admin@studentlife.edu.vn"
DEFAULT_ADMIN_PASSWORD = "Admin@123"
DEFAULT_ADMIN_NAME = "Quản trị viên StudentLife"


def _bootstrap_admin_if_configured() -> None:
    """Ensure a default QuanTriVien account exists on server startup (overridable via env vars)."""
    if os.getenv("BOOTSTRAP_ADMIN_DISABLED", "").strip().lower() in {"1", "true", "yes"}:
        return
    email = os.getenv("BOOTSTRAP_ADMIN_EMAIL", DEFAULT_ADMIN_EMAIL).strip().lower()
    password = os.getenv("BOOTSTRAP_ADMIN_PASSWORD", DEFAULT_ADMIN_PASSWORD).strip()
    full_name = os.getenv("BOOTSTRAP_ADMIN_NAME", DEFAULT_ADMIN_NAME).strip() or DEFAULT_ADMIN_NAME
    if not email or not password or not get_database_url():
        return
    try:
        from src.Modules.M01_Auth_TaiKhoan__TuAnh.Models import m01_model
        from src.Modules.M01_Auth_TaiKhoan__TuAnh.Services.m01_service import hash_password

        if m01_model.get_user_by_email(email):
            return
        m01_model.create_user(
            {
                "MaLop": None,
                "VaiTro": "QuanTriVien",
                "MaSinhVien": None,
                "Email": email,
                "MatKhauHash": hash_password(password),
                "HoTen": full_name,
                "SoDienThoai": None,
                "GioiThieu": "Tài khoản quản trị mặc định phục vụ kiểm thử và quản trị hệ thống StudentLife.",
            }
        )
        logger.info("Bootstrapped initial QuanTriVien account for %s", email)
    except Exception as exc:
        logger.warning("Admin bootstrap skipped: %s", exc)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    manager.set_event_loop(asyncio.get_running_loop())
    _bootstrap_admin_if_configured()
    yield


app = FastAPI(
    title="MXH Sinh Viên — Server Python (Lập trình mạng Server–Client)",
    version="1.0.0",
    lifespan=lifespan,
)

for r in (
    m01_router, m02_router, m03_router, m04_router, m05_router,
    m06_router, m07_router, m08_router, m09_router, m10_router,
):
    app.include_router(r)

MODULES_SUMMARY = [{"id": "M1", "code": "m01", "name": "Tài khoản, Hồ sơ & Quên mật khẩu (OTP)", "owner": "Nguyễn Ngô Tú Anh", "tables": ["NguoiDung"]}, {"id": "M2", "code": "m02", "name": "Cây Cộng đồng 5 Cấp (Trường → Lớp)", "owner": "Duy", "tables": ["CongDong"]}, {"id": "M3", "code": "m03", "name": "Bài viết, Tương tác & Kết bạn", "owner": "Duy", "tables": ["BaiViet", "BinhLuan", "TuongTac", "KetBan"]}, {"id": "M4", "code": "m04", "name": "Tài liệu Học tập & Truyền tệp", "owner": "Huy", "tables": ["MonHoc", "TaiLieu", "DanhGiaTaiLieu"]}, {"id": "M5", "code": "m05", "name": "Hỏi đáp Học thuật (Q&A & Upvote)", "owner": "Huy", "tables": ["CauHoi", "CauTraLoi", "BinhChonCauTraLoi"]}, {"id": "M6", "code": "m06", "name": "Nhóm học Tập (Study Groups)", "owner": "Bảo", "tables": ["NhomHoc", "ThanhVienNhom"]}, {"id": "M7", "code": "m07", "name": "Campus (Tin tức, Học bổng, Sự kiện)", "owner": "Bảo", "tables": ["TinTruong"]}, {"id": "M8", "code": "m08", "name": "Khung Tkinter Chung, Bảng tin & Riêng tư", "owner": "Thái", "tables": ["NguoiDung", "KetBan"]}, {"id": "M9", "code": "m09", "name": "Nhắn tin Realtime & Thông báo", "owner": "Thái", "tables": ["TinNhan", "ThongBao"]}, {"id": "M10", "code": "m10", "name": "Quản trị Hệ thống & Kiểm duyệt (Admin)", "owner": "Nguyễn Ngô Tú Anh", "tables": ["BaoCaoViPham", "NguoiDung"]}]


@app.api_route("/health", methods=["GET", "HEAD"])
def health_check():
    db_info = check_db_health()
    return {
        "status": "ok",
        "language": "Python 3 (FastAPI + WebSocket Server / Tkinter Desktop Client)",
        "database": "PostgreSQL 18 core tables",
        "cloud": "Render",
        "online_clients": len(manager.active_clients),
        "db_status": db_info,
    }


@app.api_route("/api/version", methods=["GET", "HEAD"])
def app_version_info():
    """Return latest Desktop Client version metadata for in-app update checks."""
    from client_updater import APP_CHANGELOG, APP_VERSION, GITHUB_BRANCH, GITHUB_REPO, GITHUB_ZIP_URL

    return {
        "ok": True,
        "version": APP_VERSION,
        "changelog": APP_CHANGELOG,
        "repo": GITHUB_REPO,
        "branch": GITHUB_BRANCH,
        "zip_url": GITHUB_ZIP_URL,
    }


def _extract_ws_token(websocket: WebSocket) -> str:
    auth_header = websocket.headers.get("authorization", "")
    if auth_header.lower().startswith("bearer "):
        return auth_header[7:].strip()
    return (websocket.query_params.get("token") or "").strip()


async def _send_ws_json(websocket: WebSocket, data: dict) -> None:
    payload = json.dumps(data, ensure_ascii=False, default=str)
    await websocket.send_text(payload)


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    token = _extract_ws_token(websocket)
    if not token:
        await websocket.close(code=1008)
        return
    try:
        user = decode_and_validate_token(token)
        user_id = int(user["user_id"])
    except Exception:
        await websocket.close(code=1008)
        return

    manager.set_event_loop(asyncio.get_running_loop())
    await manager.connect(str(user_id), websocket)
    try:
        await _send_ws_json(websocket, {"event": "connected", "payload": {"user_id": user_id}})
        while True:
            try:
                data = await websocket.receive_json()
            except WebSocketDisconnect:
                break
            except ValueError:
                await _send_ws_json(websocket, {"event": "error", "payload": {"detail": "Dữ liệu WebSocket JSON không hợp lệ."}})
                continue

            try:
                decode_and_validate_token(token)
            except HTTPException as exc:
                await _send_ws_json(websocket, {"event": "error", "payload": {"detail": exc.detail}})
                await websocket.close(code=4003)
                break

            try:
                msg = await handle_websocket_message(user_id, data)
                await _send_ws_json(websocket, {"event": "ack", "payload": msg})
            except HTTPException as exc:
                await _send_ws_json(websocket, {"event": "error", "payload": {"detail": exc.detail}})
    except WebSocketDisconnect:
        pass
    except Exception as exc:
        logger.debug("WebSocket session ended for user %s: %s", user_id, exc)
    finally:
        manager.disconnect(str(user_id), websocket)


@app.get("/", response_class=HTMLResponse)
def server_status_dashboard():
    db_info = check_db_health()
    db_badge = (
        f"PostgreSQL: Đã kết nối ({db_info['tables']} bảng)"
        if db_info.get("connected")
        else f"PostgreSQL: {db_info.get('detail')}"
    )
    badge_bg = "#dcfce7" if db_info.get("connected") else "#fef3c7"
    badge_fg = "#15803d" if db_info.get("connected") else "#92400e"

    cards_html = "".join(
        f"""
        <div style="background:#fff;border:1px solid #e2e8f0;border-radius:10px;padding:14px;">
          <div style="font-size:12px;font-weight:700;color:#2563eb;">{m["id"]} · {m["owner"]}</div>
          <div style="font-size:15px;font-weight:700;margin:4px 0;">{m["name"]}</div>
          <div style="font-size:12px;color:#475569;margin-bottom:8px;">Bảng SQL: {", ".join(m["tables"])}</div>
          <a href="/api/{m['code']}/status" style="font-size:12px;color:#1d4ed8;text-decoration:none;font-weight:600;">/api/{m["code"]}/status →</a>
        </div>"""
        for m in MODULES_SUMMARY
    )

    return f"""<!DOCTYPE html>
<html lang="vi">
<head><meta charset="UTF-8"><title>Server Monitor — MXH Sinh Viên (Python + Render)</title></head>
<body style="font-family:system-ui,sans-serif;background:#f1f5f9;color:#0f172a;margin:0;padding:28px;">
  <div style="max-width:1080px;margin:auto;">
    <div style="background:#fff;border:1px solid #e2e8f0;border-radius:12px;padding:20px;margin-bottom:18px;display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:12px;">
      <div>
        <h1 style="margin:0;font-size:20px;">Server Giám Sát — Mạng Xã Hội Sinh Viên (Python Server–Client)</h1>
        <p style="margin:4px 0 0;color:#475569;font-size:13px;">Ngôn ngữ: <b>Python 3 (FastAPI + WebSocket / Tkinter Client)</b> • CSDL: <b>PostgreSQL (18 bảng)</b> • Cloud: <b>Render</b></p>
      </div>
      <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;">
        <span style="padding:6px 10px;border-radius:999px;font-size:12px;font-weight:700;background:{badge_bg};color:{badge_fg};">{db_badge}</span>
        <span style="padding:6px 10px;border-radius:999px;font-size:12px;font-weight:700;background:#eff6ff;color:#1d4ed8;">WebSocket Online: {len(manager.active_clients)} Client</span>
        <a href="/health" style="padding:7px 12px;background:#2563eb;color:#fff;text-decoration:none;border-radius:8px;font-size:12.5px;font-weight:600;">Health JSON (/health)</a>
        <a href="/docs" style="padding:7px 12px;background:#fff;border:1px solid #cbd5e1;color:#0f172a;text-decoration:none;border-radius:8px;font-size:12.5px;font-weight:600;">API Docs (/docs)</a>
      </div>
    </div>
    <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:14px;">{cards_html}</div>
  </div>
</body>
</html>"""
