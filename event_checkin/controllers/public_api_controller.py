"""API công khai chỉ đọc "sự kiện gần nhất" + widget nhúng lên website khác.

  GET /api/public/events?limit=4        JSON { "events": [ {id, title, start, end, location, image, url, status} ] }
  GET /api/public/events/widget.js      script nhúng: tự tìm <div data-cilm-events data-limit="4"></div>
  GET /api/public/events/embed          trang HTML cho iframe (phòng khi CMS xóa thẻ script)

Nguyên tắc:
- Không cần đăng nhập (@access PUBLIC), chỉ SELECT đúng 6 cột sự kiện cần dùng -- không đụng bảng đăng ký, check-in,
  tài khoản. Giống trang chủ: mọi sự kiện đều công khai (không có cột nháp/ẩn).
- CORS "*" (không cookie) và cho nhúng iframe CHỈ áp cho 3 route này, không nới gì cho phần còn lại của app.
- Giờ sự kiện trong DB là giờ Việt Nam không kèm múi giờ -> ghép "+07:00", không đổi giờ.
"""
import threading
import time
from pathlib import Path
from urllib.parse import quote

from flask import Blueprint, Response, current_app, jsonify, request

from event_checkin import permissions as perm
from event_checkin.access import access
from event_checkin.audit import client_ip
from event_checkin.models import db
from event_checkin.models.event import Event
from event_checkin.utils.rate_limit import PerIpRateLimiter
from event_checkin.utils.timezone import now_vn_naive

public_api_bp = Blueprint("public_api", __name__)

DEFAULT_LIMIT, MIN_LIMIT, MAX_LIMIT = 4, 1, 10
CACHE_SECONDS = 60
VN_OFFSET = "+07:00"
ASSET_DIR = Path(__file__).resolve().parent.parent / "public_embed"
GENERIC_ERROR = "Không tải được danh sách sự kiện. Vui lòng thử lại sau."
RATE_LIMITED = "Quá nhiều yêu cầu, vui lòng thử lại sau."

public_api_limiter = PerIpRateLimiter()
_cache = {}                      # limit -> (hết hạn theo time.monotonic, bytes JSON)
_cache_lock = threading.Lock()


def _parse_limit(raw):
    """Thiếu hoặc sai (chữ, 0, âm, quá lớn) -> mặc định 4. Đúng số nguyên 1..10 -> dùng."""
    try:
        value = int(str(raw).strip())
    except (TypeError, ValueError):
        return DEFAULT_LIMIT
    return value if MIN_LIMIT <= value <= MAX_LIMIT else DEFAULT_LIMIT


def _site_url():
    """Tên miền trang event, không có "/" cuối. Không đặt EVENT_SITE_URL thì dùng chính địa chỉ đang được gọi."""
    configured = (current_app.config.get("EVENT_SITE_URL") or "").strip().rstrip("/")
    return configured or request.url_root.rstrip("/")


def _iso(moment):
    return moment.strftime("%Y-%m-%dT%H:%M:%S") + VN_OFFSET if moment else None


def _status(start, end, now):
    # Cùng quy tắc với Event.computed_status (chưa bắt đầu / đang diễn ra tới hết giờ kết thúc / đã kết thúc)
    if now < start:
        return "upcoming"
    if now <= end:
        return "ongoing"
    return "ended"


def _select_events(limit, now):
    """Đang/sắp diễn ra trước (giờ bắt đầu tăng dần), chưa đủ thì bù sự kiện đã kết thúc (mới nhất trước)."""
    columns = (Event.id, Event.ten_su_kien, Event.ngay_bat_dau, Event.ngay_ket_thuc, Event.dia_diem, Event.hinh)
    rows = (
        db.session.query(*columns)
        .filter(Event.ngay_ket_thuc >= now)
        .order_by(Event.ngay_bat_dau.asc(), Event.id.asc())
        .limit(limit)
        .all()
    )
    if len(rows) < limit:
        rows += (
            db.session.query(*columns)
            .filter(Event.ngay_ket_thuc < now)
            .order_by(Event.ngay_bat_dau.desc(), Event.id.desc())
            .limit(limit - len(rows))
            .all()
        )
    return rows


def _build_payload(limit):
    now = now_vn_naive()
    site = _site_url()
    events = []
    for event_id, title, start, end, location, hinh in _select_events(limit, now):
        events.append({
            "id": event_id,
            "title": title,
            "start": _iso(start),
            "end": _iso(end),
            "location": location or None,
            # quote(): tên file có dấu tiếng Việt / khoảng trắng vẫn thành URL hợp lệ ("/" giữ nguyên)
            "image": f"{site}/static/{quote(hinh, safe='/')}" if hinh else None,
            "url": f"{site}/events/{event_id}/register",
            "status": _status(start, end, now),
        })
    return {"events": events}


def _cached_json(limit):
    """JSON (bytes) cache 60 giây theo từng limit, có khóa vì app chạy nhiều luồng. Lỗi thì ném ra, KHÔNG cache."""
    key = (limit, _site_url())
    now = time.monotonic()
    with _cache_lock:
        hit = _cache.get(key)
        if hit and hit[0] > now:
            return hit[1]
    # Truy vấn ngoài khóa để không chặn các luồng khác; 2 luồng cùng lúc có thể cùng truy vấn 1 lần, vô hại
    import json
    body = json.dumps(_build_payload(limit), ensure_ascii=False).encode("utf-8")
    with _cache_lock:
        _cache[key] = (time.monotonic() + CACHE_SECONDS, body)
    return body


def clear_cache():
    with _cache_lock:
        _cache.clear()


def _open_headers(response):
    """CORS cho phép mọi website đọc (GET), không kèm cookie: không đặt Allow-Credentials."""
    response.headers["Access-Control-Allow-Origin"] = "*"
    response.headers["Access-Control-Allow-Methods"] = "GET, OPTIONS"
    response.headers["Access-Control-Max-Age"] = "86400"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@public_api_bp.before_request
def _rate_limit():
    # Cả trường thường dùng chung 1 IP -> mức cao hơn nhiều so với form đăng ký (30/phút)
    if not public_api_limiter.allow(client_ip() or "?", current_app.config["PUBLIC_API_RATE_LIMIT"]):
        response = jsonify({"error": RATE_LIMITED})
        response.status_code = 429
        response.headers["Retry-After"] = "60"
        response.headers["Cache-Control"] = "no-store"
        return _open_headers(response)
    return None


@public_api_bp.after_request
def _after(response):
    return _open_headers(response)


@public_api_bp.get("/api/public/events")
@access(perm.PUBLIC)
def public_events():
    limit = _parse_limit(request.args.get("limit"))
    try:
        body = _cached_json(limit)
    except Exception:                                    # chi tiết chỉ ghi log server, khách chỉ thấy thông báo chung
        db.session.rollback()
        current_app.logger.exception("Lỗi /api/public/events")
        response = jsonify({"error": GENERIC_ERROR})
        response.status_code = 500
        response.headers["Cache-Control"] = "no-store"
        return response
    response = Response(body, mimetype="application/json")
    response.headers["Cache-Control"] = f"public, max-age={CACHE_SECONDS}"
    return response


def _asset(name, mimetype, max_age):
    response = Response((ASSET_DIR / name).read_bytes(), mimetype=mimetype)
    response.headers["Cache-Control"] = f"public, max-age={max_age}"
    return response


@public_api_bp.get("/api/public/events/widget.js")
@access(perm.PUBLIC)
def widget_js():
    response = _asset("widget.js", "application/javascript", 300)
    response.headers["Content-Type"] = "application/javascript; charset=utf-8"
    return response


@public_api_bp.get("/api/public/events/embed")
@access(perm.PUBLIC)
def embed():
    # Chỉ trang này cho website khác nhúng iframe (không đặt X-Frame-Options; frame-ancestors * nói rõ ý đó)
    response = _asset("embed.html", "text/html", 300)
    response.headers["Content-Type"] = "text/html; charset=utf-8"
    response.headers["Content-Security-Policy"] = "frame-ancestors *"
    return response
