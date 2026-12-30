"""Chống CSRF cho các route ghi dữ liệu của trang sự kiện (tạo/sửa sự kiện, FAQ chung).

Cách hoạt động: mã ngẫu nhiên lưu trong session (`session["csrf_token"]`); trang admin in mã vào
`<meta name="csrf-token">`, JS (`apiFetch` trong main.js) gửi lại ở header `X-CSRF-Token` cho mọi request ghi.
Route gắn `@csrf_protect` sẽ từ chối (403) khi thiếu/sai mã, KHÔNG làm mất dữ liệu form (trang không bị tải lại).

Chỉ trang admin cần mã mới gọi `csrf_token()` nên khách ẩn danh không bị tạo cookie phiên.
Cờ `CSRF_ENABLED` (mặc định bật) chỉ để các bài test cũ không phải gửi mã; test CSRF bật lại cờ này.
"""
import hmac
import secrets
from functools import wraps

from flask import current_app, jsonify, request, session

CSRF_HEADER = "X-CSRF-Token"
CSRF_SESSION_KEY = "csrf_token"
CSRF_MESSAGE = "Phiên làm việc đã cũ, vui lòng tải lại trang"


def csrf_token():
    """Mã của phiên hiện tại (tạo nếu chưa có)."""
    token = session.get(CSRF_SESSION_KEY)
    if not token:
        token = secrets.token_urlsafe(32)
        session[CSRF_SESSION_KEY] = token
    return token


def csrf_protect(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if current_app.config.get("CSRF_ENABLED", True):
            expected = session.get(CSRF_SESSION_KEY) or ""
            sent = request.headers.get(CSRF_HEADER) or ""
            if not expected or not hmac.compare_digest(str(expected), str(sent)):
                return jsonify({"success": False, "message": CSRF_MESSAGE}), 403
        return view(*args, **kwargs)

    return wrapper
