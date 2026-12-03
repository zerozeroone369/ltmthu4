"""Bộ ánh xạ yêu cầu nội bộ phía Client sang Gói tin lệnh TCP thuần `(module, action, payload)`.

Hoàn toàn không dùng `urllib`, `http.client` hay giao thức Web.
Mọi dữ liệu gửi trên đường truyền TCP chỉ gồm `(module, action, payload, token)` theo định dạng gói tin chuỗi `KIND_STR`.
"""
from __future__ import annotations

import re
from typing import Any

from src.Shared.tcp_protocol import DEFAULT_SERVER_ADDR


def _percent_decode(text: str) -> str:
    """Giải mã phần trăm UTF-8 thuần Python (thay thế urllib.parse.unquote)."""
    raw = text.replace("+", " ")
    out = bytearray()
    i = 0
    n = len(raw)
    while i < n:
        ch = raw[i]
        if ch == "%" and i + 2 < n:
            hex_part = raw[i + 1 : i + 3]
            try:
                out.append(int(hex_part, 16))
                i += 3
                continue
            except ValueError:
                pass
        out.extend(ch.encode("utf-8"))
        i += 1
    return out.decode("utf-8", errors="replace")


def parse_query_params(query_str: str) -> dict[str, Any]:
    """Tách chuỗi tham số `k1=v1&k2=v2` thành dict Python thuần."""
    params: dict[str, Any] = {}
    if not query_str:
        return params
    for pair in query_str.split("&"):
        if not pair:
            continue
        if "=" in pair:
            k, v = pair.split("=", 1)
            key = _percent_decode(k).strip()
            val = _percent_decode(v)
        else:
            key = _percent_decode(pair).strip()
            val = ""
        if key:
            params[key] = val
    return params


def split_target_and_route(raw_target: str) -> tuple[str, str]:
    """Tách chuỗi `127.0.0.1:9000/api/m01/auth/login?x=1` thành `('127.0.0.1:9000', '/api/m01/auth/login?x=1')`."""
    text = (raw_target or "").strip()
    if not text:
        return DEFAULT_SERVER_ADDR, "/health"
    low = text.lower()
    if low.startswith(("http://", "https://", "ws://", "wss://")):
        raise ValueError(
            "Ứng dụng Standalone TCP không sử dụng giao thức Web (HTTP/HTTPS). "
            "Hãy nhập IP:Port của TCP Server (vd: 127.0.0.1:9000)."
        )
    if low.startswith("tcp://"):
        text = text[6:]
    if "/" in text:
        addr, rest = text.split("/", 1)
        return addr.strip() or DEFAULT_SERVER_ADDR, "/" + rest
    return text.strip(), "/health"


_ROUTE_PATTERNS: list[tuple[str, re.Pattern[str], str, str]] = [
    # SYS
    ("GET", re.compile(r"^/health$"), "SYS", "HEALTH"),
    ("HEAD", re.compile(r"^/health$"), "SYS", "HEALTH"),
    ("GET", re.compile(r"^/modules$"), "SYS", "MODULES"),
    # M01
    ("GET", re.compile(r"^/api/m01/status$"), "M01", "STATUS"),
    ("GET", re.compile(r"^/api/m01/communities/children$"), "M01", "COMMUNITIES_CHILDREN"),
    ("GET", re.compile(r"^/api/m01/communities/chain/(?P<lop_id>\d+)$"), "M01", "COMMUNITIES_CHAIN"),
    ("POST", re.compile(r"^/api/m01/auth/register$"), "M01", "AUTH_REGISTER"),
    ("POST", re.compile(r"^/api/m01/auth/login$"), "M01", "AUTH_LOGIN"),
    ("POST", re.compile(r"^/api/m01/auth/logout$"), "M01", "AUTH_LOGOUT"),
    ("GET", re.compile(r"^/api/m01/users/me$"), "M01", "USER_ME"),
    ("PUT", re.compile(r"^/api/m01/users/password$"), "M01", "USER_PASSWORD"),
    ("POST", re.compile(r"^/api/m01/auth/forgot-otp$"), "M01", "AUTH_FORGOT_OTP"),
    ("POST", re.compile(r"^/api/m01/auth/reset-pw$"), "M01", "AUTH_RESET_PW"),
    ("PUT", re.compile(r"^/api/m01/users/profile$"), "M01", "USER_PROFILE_UPDATE"),
    ("PUT", re.compile(r"^/api/m01/users/privacy$"), "M01", "USER_PRIVACY_UPDATE"),
    # M02
    ("GET", re.compile(r"^/api/m02/status$"), "M02", "STATUS"),
    ("GET", re.compile(r"^/api/m02/communities/roots$"), "M02", "COMMUNITIES_ROOTS"),
    ("GET", re.compile(r"^/api/m02/communities/tree$"), "M02", "COMMUNITIES_TREE"),
    ("GET", re.compile(r"^/api/m02/communities/chain/(?P<lop_id>\d+)$"), "M02", "COMMUNITIES_CHAIN"),
    ("GET", re.compile(r"^/api/m02/communities/(?P<parent_id>\d+)/children$"), "M02", "COMMUNITIES_CHILDREN"),
    ("GET", re.compile(r"^/api/m02/communities/(?P<community_id>\d+)/descendants$"), "M02", "COMMUNITIES_DESCENDANTS"),
    ("GET", re.compile(r"^/api/m02/admin/communities$"), "M02", "ADMIN_LIST"),
    ("POST", re.compile(r"^/api/m02/admin/communities$"), "M02", "ADMIN_CREATE"),
    ("PUT", re.compile(r"^/api/m02/admin/communities/(?P<community_id>\d+)$"), "M02", "ADMIN_UPDATE"),
    ("DELETE", re.compile(r"^/api/m02/admin/communities/(?P<community_id>\d+)$"), "M02", "ADMIN_DELETE"),
    # M03
    ("GET", re.compile(r"^/api/m03/status$"), "M03", "STATUS"),
    ("GET", re.compile(r"^/api/m03/posts$"), "M03", "POST_LIST"),
    ("POST", re.compile(r"^/api/m03/posts$"), "M03", "POST_CREATE"),
    ("GET", re.compile(r"^/api/m03/posts/(?P<post_id>\d+)$"), "M03", "POST_DETAIL"),
    ("PUT", re.compile(r"^/api/m03/posts/(?P<post_id>\d+)$"), "M03", "POST_UPDATE"),
    ("DELETE", re.compile(r"^/api/m03/posts/(?P<post_id>\d+)$"), "M03", "POST_DELETE"),
    ("GET", re.compile(r"^/api/m03/posts/(?P<post_id>\d+)/comments$"), "M03", "COMMENT_LIST"),
    ("POST", re.compile(r"^/api/m03/posts/(?P<post_id>\d+)/comments$"), "M03", "COMMENT_CREATE"),
    ("DELETE", re.compile(r"^/api/m03/posts/(?P<post_id>\d+)/comments/(?P<comment_id>\d+)$"), "M03", "COMMENT_DELETE"),
    ("POST", re.compile(r"^/api/m03/posts/(?P<post_id>\d+)/like$"), "M03", "POST_LIKE"),
    ("GET", re.compile(r"^/api/m03/friends/search$"), "M03", "FRIEND_SEARCH"),
    ("GET", re.compile(r"^/api/m03/friends$"), "M03", "FRIEND_LIST"),
    ("POST", re.compile(r"^/api/m03/friends/request$"), "M03", "FRIEND_REQUEST"),
    ("PUT", re.compile(r"^/api/m03/friends/(?P<friendship_id>\d+)/respond$"), "M03", "FRIEND_RESPOND"),
    ("DELETE", re.compile(r"^/api/m03/friends/(?P<friendship_id>\d+)$"), "M03", "FRIEND_REMOVE"),
    # M04
    ("GET", re.compile(r"^/api/m04/status$"), "M04", "STATUS"),
    ("GET", re.compile(r"^/api/m04/subjects$"), "M04", "SUBJECT_LIST"),
    ("POST", re.compile(r"^/api/m04/subjects$"), "M04", "SUBJECT_CREATE"),
    ("GET", re.compile(r"^/api/m04/documents/search$"), "M04", "DOC_SEARCH"),
    ("GET", re.compile(r"^/api/m04/documents$"), "M04", "DOC_SEARCH"),
    ("GET", re.compile(r"^/api/m04/documents/(?P<document_id>\d+)$"), "M04", "DOC_DETAIL"),
    ("DELETE", re.compile(r"^/api/m04/documents/(?P<document_id>\d+)$"), "M04", "DOC_DELETE"),
    ("POST", re.compile(r"^/api/m04/documents/(?P<document_id>\d+)/rate$"), "M04", "DOC_RATE"),
    # M05
    ("GET", re.compile(r"^/api/m05/status$"), "M05", "STATUS"),
    ("GET", re.compile(r"^/api/m05/questions$"), "M05", "QUESTION_LIST"),
    ("POST", re.compile(r"^/api/m05/questions$"), "M05", "QUESTION_CREATE"),
    ("GET", re.compile(r"^/api/m05/questions/(?P<question_id>\d+)$"), "M05", "QUESTION_DETAIL"),
    ("POST", re.compile(r"^/api/m05/questions/(?P<question_id>\d+)/answers$"), "M05", "ANSWER_CREATE"),
    ("POST", re.compile(r"^/api/m05/answers/(?P<answer_id>\d+)/upvote$"), "M05", "ANSWER_UPVOTE"),
    ("PUT", re.compile(r"^/api/m05/answers/(?P<answer_id>\d+)/correct$"), "M05", "ANSWER_MARK_CORRECT"),
    # M06
    ("GET", re.compile(r"^/api/m06/status$"), "M06", "STATUS"),
    ("GET", re.compile(r"^/api/m06/meta$"), "M06", "META"),
    ("POST", re.compile(r"^/api/m06/groups$"), "M06", "GROUP_CREATE"),
    ("GET", re.compile(r"^/api/m06/groups/search$"), "M06", "GROUP_SEARCH"),
    ("GET", re.compile(r"^/api/m06/groups/(?P<group_id>\d+)$"), "M06", "GROUP_DETAIL"),
    ("POST", re.compile(r"^/api/m06/groups/(?P<group_id>\d+)/join$"), "M06", "GROUP_JOIN"),
    ("PUT", re.compile(r"^/api/m06/groups/(?P<group_id>\d+)/requests/(?P<uid>\d+)$"), "M06", "GROUP_REVIEW_REQUEST"),
    ("PUT", re.compile(r"^/api/m06/groups/(?P<group_id>\d+)/capacity$"), "M06", "GROUP_UPDATE_CAPACITY"),
    ("POST", re.compile(r"^/api/m06/groups/(?P<group_id>\d+)/transfer-leave$"), "M06", "GROUP_TRANSFER_LEAVE"),
    ("DELETE", re.compile(r"^/api/m06/groups/(?P<group_id>\d+)/members/(?P<member_id>\d+)$"), "M06", "GROUP_REMOVE_MEMBER"),
    ("DELETE", re.compile(r"^/api/m06/groups/(?P<group_id>\d+)$"), "M06", "GROUP_DISBAND"),
    # M07
    ("GET", re.compile(r"^/api/m07/status$"), "M07", "STATUS"),
    ("GET", re.compile(r"^/api/m07/meta$"), "M07", "META"),
    ("GET", re.compile(r"^/api/m07/my-permissions$"), "M07", "MY_PERMISSIONS"),
    ("GET", re.compile(r"^/api/m07/campus$"), "M07", "CAMPUS_LIST"),
    ("GET", re.compile(r"^/api/m07/admin/campus$"), "M07", "ADMIN_CAMPUS_LIST"),
    ("POST", re.compile(r"^/api/m07/admin/campus$"), "M07", "ADMIN_CAMPUS_CREATE"),
    ("PUT", re.compile(r"^/api/m07/admin/campus/(?P<news_id>\d+)$"), "M07", "ADMIN_CAMPUS_UPDATE"),
    ("DELETE", re.compile(r"^/api/m07/admin/campus/(?P<news_id>\d+)$"), "M07", "ADMIN_CAMPUS_DELETE"),
    ("GET", re.compile(r"^/api/m07/admin/permissions$"), "M07", "ADMIN_PERMISSIONS_LIST"),
    ("PUT", re.compile(r"^/api/m07/admin/permissions/(?P<user_id>\d+)$"), "M07", "ADMIN_PERMISSIONS_ASSIGN"),
    # M08
    ("GET", re.compile(r"^/api/m08/status$"), "M08", "STATUS"),
    ("GET", re.compile(r"^/api/m08/feed$"), "M08", "FEED"),
    ("GET", re.compile(r"^/api/m08/privacy$"), "M08", "PRIVACY_GET"),
    ("PUT", re.compile(r"^/api/m08/privacy$"), "M08", "PRIVACY_UPDATE"),
    ("GET", re.compile(r"^/api/m08/users/(?P<target_id>\d+)/profile$"), "M08", "USER_PROFILE"),
    ("GET", re.compile(r"^/api/m08/blocks$"), "M08", "BLOCK_LIST"),
    ("POST", re.compile(r"^/api/m08/block/(?P<target_id>\d+)$"), "M08", "BLOCK_ADD"),
    ("DELETE", re.compile(r"^/api/m08/block/(?P<target_id>\d+)$"), "M08", "BLOCK_REMOVE"),
    # M09
    ("GET", re.compile(r"^/api/m09/status$"), "M09", "STATUS"),
    ("GET", re.compile(r"^/api/m09/chat/history$"), "M09", "CHAT_HISTORY"),
    ("POST", re.compile(r"^/api/m09/chat/send$"), "M09", "CHAT_SEND"),
    ("GET", re.compile(r"^/api/m09/notifications$"), "M09", "NOTIF_LIST"),
    ("PUT", re.compile(r"^/api/m09/notifications/(?P<notification_id>\d+)/read$"), "M09", "NOTIF_READ"),
    # M10
    ("GET", re.compile(r"^/api/m10/status$"), "M10", "STATUS"),
    ("POST", re.compile(r"^/api/m10/reports$"), "M10", "REPORT_CREATE"),
    ("GET", re.compile(r"^/api/m10/admin/users$"), "M10", "ADMIN_USERS_LIST"),
    ("PUT", re.compile(r"^/api/m10/admin/users/(?P<user_id>\d+)/lock$"), "M10", "ADMIN_USER_LOCK"),
    ("PUT", re.compile(r"^/api/m10/admin/users/(?P<user_id>\d+)/role$"), "M10", "ADMIN_USER_ROLE"),
    ("GET", re.compile(r"^/api/m10/admin/reports$"), "M10", "ADMIN_REPORTS_LIST"),
    ("PUT", re.compile(r"^/api/m10/admin/reports/(?P<report_id>\d+)$"), "M10", "ADMIN_REPORT_MODERATE"),
]


def resolve_tcp_command(
    method: str,
    route_with_query: str,
    body: dict[str, Any] | None = None,
) -> tuple[str, str, dict[str, Any]]:
    """Chuyển đổi `(method, route, body)` sang gói tin lệnh TCP `(module, action, payload)`."""
    verb = (method or "GET").strip().upper()
    path_only, _, query_str = route_with_query.partition("?")
    path_clean = path_only.rstrip("/") or "/"
    params = parse_query_params(query_str)

    for expected_verb, pattern, module, action in _ROUTE_PATTERNS:
        if expected_verb != verb:
            continue
        match = pattern.match(path_clean)
        if not match:
            continue
        merged: dict[str, Any] = {}
        merged.update(params)
        for k, v in match.groupdict().items():
            merged[k] = int(v) if v.isdigit() else v
        if isinstance(body, dict):
            merged.update(body)
        return module, action, merged

    raise ValueError(f"Không có lệnh TCP tương ứng cho yêu cầu: {verb} {path_clean}")
