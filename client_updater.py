"""
In-App Auto-Updater cho StudentLife Desktop Client.
Hỗ trợ kiểm tra bản mới (GitHub commits/main + Server /api/version) và cập nhật 1 chạm
cho cả máy cài qua `git clone` lẫn máy tải `Download ZIP` (tự bảo vệ .env, .venv, uploads).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from typing import Callable
import urllib.error
import urllib.request
import zipfile

APP_VERSION = "1.3.0"
APP_CHANGELOG = (
    "Tách biệt rõ giao diện Sinh viên & Quản trị viên, nâng cấp Cây Cộng đồng 5 cấp "
    "(thêm nút xóa vĩnh viễn), hồ sơ Quản trị riêng và tính năng tự cập nhật ngay trong app."
)
GITHUB_REPO = os.getenv("STUDENTLIFE_GITHUB_REPO", "zerozeroone369/ltmthu4")
GITHUB_BRANCH = os.getenv("STUDENTLIFE_GITHUB_BRANCH", "main")
GITHUB_COMMIT_API = f"https://api.github.com/repos/{GITHUB_REPO}/commits/{GITHUB_BRANCH}"
GITHUB_ZIP_URL = f"https://github.com/{GITHUB_REPO}/archive/refs/heads/{GITHUB_BRANCH}.zip"
STATE_FILENAME = ".studentlife_update.json"

_PROTECTED_TOP_NAMES = {
    ".env",
    ".venv",
    "venv",
    ".git",
    "uploads",
    "__pycache__",
    ".pytest_cache",
    STATE_FILENAME,
    ".DS_Store",
}
_MAX_ZIP_BYTES = 50 * 1024 * 1024  # 50 MB safety cap


@dataclass
class UpdateInfo:
    has_update: bool
    current_version: str
    remote_version: str
    current_sha: str
    remote_sha: str
    summary: str
    updated_at: str
    install_mode: str  # "git" | "zip"
    zip_url: str
    source: str
    error: str = ""

    @property
    def short_remote_sha(self) -> str:
        return self.remote_sha[:7] if self.remote_sha else ""

    @property
    def short_current_sha(self) -> str:
        return self.current_sha[:7] if self.current_sha else ""


@dataclass
class UpdateApplyResult:
    ok: bool
    updated: bool
    needs_restart: bool
    requirements_installed: bool
    message: str


def parse_version_tuple(version: str) -> tuple[int, ...]:
    parts: list[int] = []
    for raw in (version or "").strip().lstrip("vV").split("."):
        digits = "".join(ch for ch in raw if ch.isdigit())
        parts.append(int(digits) if digits else 0)
    return tuple(parts) if parts else (0,)


def _sha256_file(path: Path) -> str:
    if not path.is_file():
        return ""
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _run_git(app_dir: Path, *args: str, timeout: float = 20.0) -> tuple[int, str, str]:
    try:
        proc = subprocess.run(
            ["git", *args],
            cwd=str(app_dir),
            capture_output=True,
            text=True,
            timeout=timeout,
            encoding="utf-8",
            errors="replace",
        )
        return proc.returncode, proc.stdout.strip(), proc.stderr.strip()
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 1, "", str(exc)


def detect_install_mode(app_dir: Path) -> str:
    """Return 'git' when app_dir is a git checkout and git CLI is available; otherwise 'zip'."""
    if (app_dir / ".git").exists() and shutil.which("git"):
        rc, _, _ = _run_git(app_dir, "rev-parse", "--is-inside-work-tree", timeout=5.0)
        if rc == 0:
            return "git"
    return "zip"


def _read_zip_state(app_dir: Path) -> dict:
    path = app_dir / STATE_FILENAME
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _write_zip_state(app_dir: Path, *, sha: str, version: str) -> None:
    path = app_dir / STATE_FILENAME
    payload = {
        "sha": sha,
        "version": version,
        "updated_at": datetime.now(UTC).isoformat(),
    }
    try:
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError:
        pass


def _http_get_json(url: str, timeout: float = 8.0) -> dict | None:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": f"StudentLife-Desktop/{APP_VERSION}",
            "Accept": "application/json",
        },
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            data = json.loads(raw)
            return data if isinstance(data, dict) else None
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        return None


def _is_git_ancestor(app_dir: Path, older_sha: str, newer_ref: str = "HEAD") -> bool:
    if not older_sha:
        return False
    rc, _, _ = _run_git(app_dir, "merge-base", "--is-ancestor", older_sha, newer_ref, timeout=5.0)
    return rc == 0


def check_for_update(
    app_dir: Path | str | None = None,
    *,
    server_url: str = "",
    timeout: float = 8.0,
) -> UpdateInfo:
    """Check GitHub main branch (and optional server /api/version) for newer app updates."""
    base_dir = Path(app_dir) if app_dir is not None else Path(__file__).resolve().parent
    install_mode = detect_install_mode(base_dir)

    current_sha = ""
    if install_mode == "git":
        rc, out, _ = _run_git(base_dir, "rev-parse", "HEAD", timeout=5.0)
        if rc == 0:
            current_sha = out.strip()
    else:
        state = _read_zip_state(base_dir)
        current_sha = str(state.get("sha") or "").strip()

    remote_sha = ""
    remote_version = APP_VERSION
    summary = ""
    updated_at = ""
    zip_url = GITHUB_ZIP_URL
    source = ""

    # 1. Query GitHub main commit (authoritative for latest pushed code)
    gh_data = _http_get_json(GITHUB_COMMIT_API, timeout=timeout)
    if gh_data and gh_data.get("sha"):
        remote_sha = str(gh_data["sha"]).strip()
        commit_obj = gh_data.get("commit") if isinstance(gh_data.get("commit"), dict) else {}
        raw_msg = str(commit_obj.get("message") or "").strip()
        summary = raw_msg.splitlines()[0].strip() if raw_msg else "Cập nhật mới trên nhánh main"
        committer = commit_obj.get("committer") if isinstance(commit_obj.get("committer"), dict) else {}
        updated_at = str(committer.get("date") or "").strip()
        source = "github"

    # 2. Query Render / local server /api/version (provides semantic APP_VERSION & fallback)
    clean_server = (server_url or "").strip().rstrip("/")
    if clean_server:
        sv_data = _http_get_json(f"{clean_server}/api/version", timeout=min(timeout, 6.0))
        if sv_data and sv_data.get("version"):
            remote_version = str(sv_data["version"]).strip()
            if sv_data.get("zip_url"):
                zip_url = str(sv_data["zip_url"]).strip()
            if not summary and sv_data.get("changelog"):
                summary = str(sv_data["changelog"]).strip()
            if not source:
                source = "server"

    if not source:
        return UpdateInfo(
            has_update=False,
            current_version=APP_VERSION,
            remote_version=APP_VERSION,
            current_sha=current_sha,
            remote_sha="",
            summary="",
            updated_at="",
            install_mode=install_mode,
            zip_url=zip_url,
            source="none",
            error="Không thể kết nối tới GitHub hoặc máy chủ để kiểm tra bản cập nhật.",
        )

    version_newer = parse_version_tuple(remote_version) > parse_version_tuple(APP_VERSION)
    has_update = False

    if install_mode == "git":
        if remote_sha and current_sha:
            if remote_sha == current_sha:
                has_update = False
            elif _is_git_ancestor(base_dir, remote_sha, "HEAD"):
                # Local developer checkout already contains origin/main
                has_update = False
            else:
                has_update = True
        else:
            has_update = version_newer
    else:
        if version_newer:
            has_update = True
        elif current_sha and remote_sha and remote_sha != current_sha:
            has_update = True
        elif not current_sha and remote_sha:
            # First run from a fresh ZIP download at matching APP_VERSION: record baseline SHA
            _write_zip_state(base_dir, sha=remote_sha, version=APP_VERSION)
            current_sha = remote_sha
            has_update = False

    return UpdateInfo(
        has_update=has_update,
        current_version=APP_VERSION,
        remote_version=remote_version,
        current_sha=current_sha,
        remote_sha=remote_sha,
        summary=summary or "Có bản cập nhật mới từ GitHub.",
        updated_at=updated_at,
        install_mode=install_mode,
        zip_url=zip_url,
        source=source,
    )


def _safe_extract_zip(zip_path: Path, dest_dir: Path) -> None:
    dest_resolved = dest_dir.resolve()
    with zipfile.ZipFile(zip_path, "r") as zf:
        for member in zf.infolist():
            member_path = (dest_dir / member.filename).resolve()
            if not str(member_path).startswith(str(dest_resolved) + os.sep) and member_path != dest_resolved:
                raise ValueError(f"Đường dẫn không hợp lệ trong tệp ZIP: {member.filename}")
        zf.extractall(dest_dir)


def _sync_extracted_tree(src_root: Path, app_dir: Path) -> int:
    """Copy updated project files from extracted archive into app_dir while preserving protected paths."""
    copied = 0
    for item in src_root.iterdir():
        if item.name in _PROTECTED_TOP_NAMES:
            continue
        dst = app_dir / item.name
        if item.is_dir():
            for root, dirs, files in os.walk(item):
                rel = Path(root).relative_to(item)
                dirs[:] = [d for d in dirs if d not in {"__pycache__", ".pytest_cache", ".git"}]
                target_dir = dst / rel
                target_dir.mkdir(parents=True, exist_ok=True)
                for fname in files:
                    if fname.endswith((".pyc", ".pyo")) or fname == ".DS_Store":
                        continue
                    shutil.copy2(Path(root) / fname, target_dir / fname)
                    copied += 1
        elif item.is_file():
            shutil.copy2(item, dst)
            copied += 1
    return copied


def _apply_git_update(
    app_dir: Path,
    on_progress: Callable[[str], None],
) -> tuple[bool, str]:
    rc_st, out_st, _ = _run_git(app_dir, "status", "--porcelain", timeout=10.0)
    if rc_st != 0:
        return False, "Không thể kiểm tra trạng thái Git của thư mục dự án."
    if out_st.strip():
        return (
            False,
            "Thư mục dự án đang có chỉnh sửa cục bộ chưa commit. Hãy commit hoặc lưu tạm trước khi tự cập nhật để tránh mất dữ liệu.",
        )

    rc_br, branch, _ = _run_git(app_dir, "rev-parse", "--abbrev-ref", "HEAD", timeout=5.0)
    if rc_br != 0:
        return False, "Không xác định được nhánh Git hiện tại."
    if branch != GITHUB_BRANCH:
        return (
            False,
            f"Bạn đang ở nhánh '{branch}' (không phải '{GITHUB_BRANCH}'). Hãy chuyển về nhánh '{GITHUB_BRANCH}' để cập nhật tự động.",
        )

    on_progress(f"Đang tải bản cập nhật từ origin/{GITHUB_BRANCH}...")
    rc_fetch, _, err_fetch = _run_git(app_dir, "fetch", "origin", GITHUB_BRANCH, timeout=30.0)
    if rc_fetch != 0:
        return False, f"Không tải được dữ liệu từ GitHub: {err_fetch or 'lỗi kết nối'}"

    on_progress("Đang áp dụng mã nguồn mới (fast-forward)...")
    rc_merge, out_merge, err_merge = _run_git(
        app_dir, "merge", "--ff-only", f"origin/{GITHUB_BRANCH}", timeout=20.0
    )
    if rc_merge != 0:
        return (
            False,
            f"Không thể gộp tự động (nhánh cục bộ đã rẽ nhánh). Chi tiết: {err_merge or out_merge}",
        )
    return True, "Đã cập nhật mã nguồn qua Git thành công."


def _apply_zip_update(
    app_dir: Path,
    update_info: UpdateInfo,
    on_progress: Callable[[str], None],
) -> tuple[bool, str]:
    zip_url = update_info.zip_url or GITHUB_ZIP_URL
    if not zip_url.startswith("https://"):
        return False, "URL gói cập nhật phải sử dụng HTTPS."

    with tempfile.TemporaryDirectory(prefix="studentlife_upd_") as tmp:
        tmp_path = Path(tmp)
        archive_path = tmp_path / "update.zip"
        extract_dir = tmp_path / "extracted"
        extract_dir.mkdir(parents=True, exist_ok=True)

        on_progress("Đang tải gói cập nhật mới nhất từ GitHub...")
        req = urllib.request.Request(
            zip_url,
            headers={"User-Agent": f"StudentLife-Desktop/{APP_VERSION}"},
            method="GET",
        )
        try:
            total = 0
            with urllib.request.urlopen(req, timeout=45.0) as resp, archive_path.open("wb") as out_fh:
                while True:
                    chunk = resp.read(65536)
                    if not chunk:
                        break
                    total += len(chunk)
                    if total > _MAX_ZIP_BYTES:
                        return False, "Gói cập nhật vượt quá giới hạn dung lượng an toàn."
                    out_fh.write(chunk)
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            return False, f"Lỗi khi tải gói cập nhật: {exc}"

        on_progress("Đang giải nén và kiểm tra tính toàn vẹn...")
        try:
            _safe_extract_zip(archive_path, extract_dir)
        except (zipfile.BadZipFile, ValueError, OSError) as exc:
            return False, f"Tệp cập nhật không hợp lệ: {exc}"

        candidates = [p for p in extract_dir.iterdir() if p.is_dir() and (p / "client_app.py").is_file()]
        if not candidates:
            if (extract_dir / "client_app.py").is_file():
                src_root = extract_dir
            else:
                return False, "Gói cập nhật không chứa client_app.py hợp lệ."
        else:
            src_root = candidates[0]

        on_progress("Đang cập nhật tệp ứng dụng (giữ nguyên .env & .venv)...")
        try:
            copied = _sync_extracted_tree(src_root, app_dir)
        except OSError as exc:
            return False, f"Không thể ghi đè tệp cập nhật: {exc}"

        _write_zip_state(
            app_dir,
            sha=update_info.remote_sha,
            version=update_info.remote_version or APP_VERSION,
        )
        return True, f"Đã cập nhật {copied} tệp ứng dụng từ gói GitHub."


def apply_update(
    app_dir: Path | str | None,
    update_info: UpdateInfo,
    on_progress: Callable[[str], None] | None = None,
) -> UpdateApplyResult:
    """Apply an available update via git fast-forward or safe ZIP overlay, plus pip sync if needed."""
    progress = on_progress or (lambda _msg: None)
    base_dir = Path(app_dir) if app_dir is not None else Path(__file__).resolve().parent
    req_path = base_dir / "requirements.txt"
    req_before = _sha256_file(req_path)

    if update_info.install_mode == "git":
        ok, msg = _apply_git_update(base_dir, progress)
    else:
        ok, msg = _apply_zip_update(base_dir, update_info, progress)

    if not ok:
        return UpdateApplyResult(
            ok=False,
            updated=False,
            needs_restart=False,
            requirements_installed=False,
            message=msg,
        )

    req_after = _sha256_file(req_path)
    pip_ran = False
    if req_after and req_after != req_before:
        progress("Phát hiện thư viện mới — đang cài đặt requirements.txt...")
        try:
            proc = subprocess.run(
                [sys.executable, "-m", "pip", "install", "-r", str(req_path)],
                cwd=str(base_dir),
                capture_output=True,
                text=True,
                timeout=180.0,
                encoding="utf-8",
                errors="replace",
            )
            if proc.returncode != 0:
                tail = (proc.stderr or proc.stdout or "").strip().splitlines()[-1:]
                return UpdateApplyResult(
                    ok=False,
                    updated=True,
                    needs_restart=True,
                    requirements_installed=False,
                    message=f"Đã tải code mới nhưng cài thư viện thất bại: {' '.join(tail)}",
                )
            pip_ran = True
        except (OSError, subprocess.TimeoutExpired) as exc:
            return UpdateApplyResult(
                ok=False,
                updated=True,
                needs_restart=True,
                requirements_installed=False,
                message=f"Đã tải code mới nhưng gặp lỗi khi cài thư viện: {exc}",
            )

    progress("Cập nhật hoàn tất! Sẵn sàng khởi động lại ứng dụng.")
    return UpdateApplyResult(
        ok=True,
        updated=True,
        needs_restart=True,
        requirements_installed=pip_ran,
        message=msg + (" Đã đồng bộ thêm thư viện mới." if pip_ran else ""),
    )


def launch_restarted_client(app_dir: Path | str | None = None) -> None:
    """Spawn a fresh Desktop Client process using the current Python interpreter."""
    base_dir = Path(app_dir) if app_dir is not None else Path(__file__).resolve().parent
    entry = base_dir / "client_app.py"
    subprocess.Popen([sys.executable, str(entry)], cwd=str(base_dir))
