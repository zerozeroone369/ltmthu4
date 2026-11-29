"""Lưu trữ phân công quản trị theo từng chuyên mục M7 (không chỉnh sửa schema 18 bảng SQL)."""
from __future__ import annotations

import json
import os
import threading
from pathlib import Path

CAMPUS_CATEGORIES = ("SuKien", "HocBong", "ThucTap", "CLB", "ThongBao")
PERMISSIONS_FILE = Path(__file__).resolve().parent.parent / "category_permissions.json"
_LOCK = threading.Lock()


def _normalize_categories(categories: list[str] | tuple[str, ...]) -> list[str]:
    selected = {str(c).strip() for c in categories if str(c).strip()}
    return [cat for cat in CAMPUS_CATEGORIES if cat in selected]


def _read_raw_locked() -> dict[str, list[str]]:
    if not PERMISSIONS_FILE.exists():
        return {}
    try:
        raw = json.loads(PERMISSIONS_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    assignments = raw.get("assignments") if isinstance(raw, dict) else None
    if not isinstance(assignments, dict):
        return {}
    cleaned: dict[str, list[str]] = {}
    for k, v in assignments.items():
        if isinstance(v, list):
            cats = _normalize_categories(v)
            if cats:
                cleaned[str(k)] = cats
    return cleaned


def _write_raw_locked(assignments: dict[str, list[str]]) -> None:
    PERMISSIONS_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = PERMISSIONS_FILE.with_suffix(".json.tmp")
    payload = {"assignments": assignments}
    tmp_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp_path, PERMISSIONS_FILE)


def get_user_categories(user_id: int) -> list[str]:
    with _LOCK:
        return list(_read_raw_locked().get(str(int(user_id)), []))


def list_all_assignments() -> dict[int, list[str]]:
    with _LOCK:
        data = _read_raw_locked()
    result: dict[int, list[str]] = {}
    for k, v in data.items():
        try:
            result[int(k)] = list(v)
        except ValueError:
            continue
    return result


def set_user_categories(user_id: int, categories: list[str]) -> list[str]:
    normalized = _normalize_categories(categories)
    uid_key = str(int(user_id))
    with _LOCK:
        data = _read_raw_locked()
        if normalized:
            data[uid_key] = normalized
        else:
            data.pop(uid_key, None)
        _write_raw_locked(data)
    return list(normalized)
