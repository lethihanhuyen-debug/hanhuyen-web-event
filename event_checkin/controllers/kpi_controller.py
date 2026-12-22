"""API chỉ đọc cho hệ thống KPI/thống kê bên ngoài: số sự kiện và lượt đăng ký theo năm báo cáo.

Bảo vệ bằng khóa API, KHÔNG dùng phiên đăng nhập. Khóa do quản trị cao cấp (super_admin) tạo ở trang "Khóa API"
(/admin/api-key); DB chỉ lưu băm sha256 nên khóa chỉ hiện một lần. Chưa có khóa nào còn hiệu lực thì API TẮT (404).
Chỉ trả số tổng hợp, không có dữ liệu cá nhân."""
import hashlib
import hmac
import re
import secrets
from datetime import datetime

from flask import Blueprint, current_app, jsonify, render_template, request

from event_checkin import permissions as perm
from event_checkin.access import access, get_current_admin
from event_checkin.audit import client_ip, log_action
from event_checkin.models import db
from event_checkin.models.api_key import ApiKey
from event_checkin.utils.kpi_totals import MAX_YEAR, MIN_YEAR, current_report_year, year_range, year_totals
from event_checkin.utils.rate_limit import PerIpRateLimiter
from event_checkin.utils.timezone import format_utc_as_vn, now_vn_naive

kpi_bp = Blueprint("kpi", __name__)
kpi_limiter = PerIpRateLimiter()
KEY_PREFIX = "kpi_"


def _hash(key):
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def _reply(payload, status):
    response = jsonify(payload)
    response.status_code = status
    response.headers["Cache-Control"] = "no-store"
    return response


def _presented_key():
    header = request.headers.get("Authorization", "")
    if header.lower().startswith("bearer "):
        return header[7:].strip()
    return request.headers.get("X-API-Key", "").strip()


def _active_key():
    return ApiKey.query.filter(ApiKey.revoked_at.is_(None)).order_by(ApiKey.id.desc()).first()


@kpi_bp.get("/api/kpi/tong-quan")
@access(perm.PUBLIC)  # không dùng phiên đăng nhập: được bảo vệ bằng khóa API ngay trong hàm
def overview():
    # Đếm MỌI lần gọi (cả khóa sai, cả khi chưa có khóa) theo IP thật để chặn dò khóa.
    if not kpi_limiter.allow(client_ip() or "?", current_app.config["KPI_API_RATE_LIMIT"]):
        return _reply({"success": False, "message": "Quá nhiều yêu cầu, thử lại sau 1 phút"}, 429)
    stored = _active_key()
    if stored is None:
        return _reply({"success": False, "message": "Not found"}, 404)  # chưa tạo khóa: API tắt
    presented = _presented_key()
    if not presented or not hmac.compare_digest(_hash(presented), stored.key_hash):
        return _reply({"success": False, "message": "Khóa API không hợp lệ"}, 401)

    raw = request.args.get("nam", "").strip()
    if raw:
        if not re.fullmatch(r"\d{4}", raw) or not MIN_YEAR <= int(raw) <= MAX_YEAR:
            return _reply({"success": False, "message": "Tham số nam không hợp lệ (ví dụ 2026)"}, 400)
        year = int(raw)
    else:
        year = current_report_year()

    now = now_vn_naive().replace(microsecond=0)
    events, registrations = year_totals(year, now)
    stored.last_used_at = datetime.utcnow()
    db.session.commit()
    start, end = year_range(year)
    return _reply({
        "success": True,
        "nam": year,
        "ky": {"tu": start.isoformat(), "den": end.isoformat()},
        "so_su_kien": events,
        "luot_dang_ky": registrations,
        "tinh_den": now.isoformat(),  # giờ Việt Nam
    }, 200)


# ---- Quản lý khóa (chỉ super_admin: dùng quyền account.manage) ----

def _key_info(key):
    if key is None:
        return None
    return {
        "prefix": key.key_prefix,
        "created_by": key.created_by or "",
        "created_at": format_utc_as_vn(key.created_at) if key.created_at else "",
        "last_used_at": format_utc_as_vn(key.last_used_at) if key.last_used_at else "",
    }


@kpi_bp.get("/admin/api-key")
@access(perm.ACCOUNT_MANAGE)
def api_key_page():
    return render_template("admin/api_key.html")


@kpi_bp.get("/admin/api-key/iframe")
@access(perm.ACCOUNT_MANAGE)
def iframe_page():
    """Mã nhúng "sự kiện gần nhất" (iframe / thẻ script) + xem thử, cho super_admin copy dán vào website khác.
    Địa chỉ trang event lấy từ EVENT_SITE_URL, chưa đặt thì dùng địa chỉ đang mở trang này."""
    configured = (current_app.config.get("EVENT_SITE_URL") or "").strip().rstrip("/")
    return render_template("admin/iframe_embed.html", site_url=configured or request.url_root.rstrip("/"))


@kpi_bp.get("/api/admin/api-key")
@access(perm.ACCOUNT_MANAGE)
def api_key_status():
    return jsonify({"success": True, "data": _key_info(_active_key())})


@kpi_bp.post("/api/admin/api-key")
@access(perm.ACCOUNT_MANAGE)
def api_key_create():
    """Tạo khóa mới và thu hồi khóa cũ. Khóa gốc chỉ có trong phản hồi này, không lưu ở đâu cả."""
    admin = get_current_admin()
    key = KEY_PREFIX + secrets.token_urlsafe(32)
    now = datetime.utcnow()
    ApiKey.query.filter(ApiKey.revoked_at.is_(None)).update({"revoked_at": now}, synchronize_session=False)
    row = ApiKey(key_hash=_hash(key), key_prefix=key[:8], created_by=admin.username)
    db.session.add(row)
    db.session.commit()
    log_action("apikey.create", "api_key", row.id, {"prefix": row.key_prefix})
    response = jsonify({"success": True, "message": "Đã tạo khóa mới. Khóa cũ (nếu có) đã bị thu hồi.",
                        "key": key, "data": _key_info(row)})
    response.headers["Cache-Control"] = "no-store"
    return response


@kpi_bp.post("/api/admin/api-key/revoke")
@access(perm.ACCOUNT_MANAGE)
def api_key_revoke():
    row = _active_key()
    if row is None:
        return jsonify({"success": False, "message": "Hiện không có khóa nào đang hoạt động."}), 409
    row.revoked_at = datetime.utcnow()
    db.session.commit()
    log_action("apikey.revoke", "api_key", row.id, {"prefix": row.key_prefix})
    return jsonify({"success": True, "message": "Đã thu hồi khóa. API KPI đã tắt cho đến khi tạo khóa mới."})
