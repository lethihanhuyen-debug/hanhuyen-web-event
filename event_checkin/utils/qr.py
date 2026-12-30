"""Mã QR của đăng ký. Nội dung QR chỉ là "EVQR1:<token>" -- không có thông tin cá nhân. Ảnh tạo ở server bằng segno
(thuần Python)."""
import base64
import secrets
from io import BytesIO

import segno

QR_PREFIX = "EVQR1:"
QR_COLOR = "#14345f"   # xanh navy của giao diện (không dùng đen), đủ tương phản để máy quét đọc


def new_qr_token():
    return secrets.token_urlsafe(24)


def looks_like_qr(text):
    return (text or "").strip().upper().startswith("EVQR")


def parse_qr(text):
    """Token trong chuỗi "EVQR1:<token>", hoặc None nếu sai dạng (vd. bộ gõ tiếng Việt làm biến đổi ký tự).
    Tiền tố không phân biệt hoa thường (Caps Lock), token thì CÓ."""
    value = (text or "").strip()
    if value[:len(QR_PREFIX)].upper() != QR_PREFIX:
        return None
    token = value[len(QR_PREFIX):]
    if not token or len(token) > 64 or not token.isascii() or any(c.isspace() for c in token):
        return None
    return token


def qr_png(token):
    buffer = BytesIO()
    segno.make(QR_PREFIX + token, error="m").save(buffer, kind="png", scale=8, border=4, dark=QR_COLOR, light="#ffffff")
    return buffer.getvalue()


def png_data_url(png):
    return "data:image/png;base64," + base64.b64encode(png).decode("ascii")
