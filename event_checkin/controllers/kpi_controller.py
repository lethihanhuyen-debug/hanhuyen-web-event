"""API chỉ đọc cho hệ thống KPI/thống kê bên ngoài: số sự kiện và lượt đăng ký theo năm báo cáo.

Bảo vệ bằng khóa API (KPI_API_KEY trong .env), KHÔNG dùng phiên đăng nhập. Chưa đặt khóa (hoặc khóa quá ngắn) thì
API TẮT (trả 404 như chưa tồn tại). Chỉ trả số tổng hợp, không có dữ liệu cá nhân."""
import hmac
import re

from flask import Blueprint, current_app, jsonify, request

from event_checkin import permissions as perm
from event_checkin.access import access
from event_checkin.audit import client_ip
from event_checkin.utils.kpi_totals import MAX_YEAR, MIN_YEAR, current_report_year, year_range, year_totals
from event_checkin.utils.rate_limit import PerIpRateLimiter
from event_checkin.utils.timezone import now_vn_naive

kpi_bp = Blueprint("kpi", __name__)
kpi_limiter = PerIpRateLimiter()
MIN_KEY_LENGTH = 24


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


@kpi_bp.get("/api/kpi/tong-quan")
@access(perm.PUBLIC)  # không dùng phiên đăng nhập: được bảo vệ bằng khóa API ngay trong hàm
def overview():
    key = current_app.config.get("KPI_API_KEY") or ""
    if len(key) < MIN_KEY_LENGTH:
        return _reply({"success": False, "message": "Not found"}, 404)
    # Đếm MỌI lần gọi (cả khóa sai) theo IP thật để chặn dò khóa.
    if not kpi_limiter.allow(client_ip() or "?", current_app.config["KPI_API_RATE_LIMIT"]):
        return _reply({"success": False, "message": "Quá nhiều yêu cầu, thử lại sau 1 phút"}, 429)
    if not hmac.compare_digest(_presented_key().encode("utf-8"), key.encode("utf-8")):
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
    start, end = year_range(year)
    return _reply({
        "success": True,
        "nam": year,
        "ky": {"tu": start.isoformat(), "den": end.isoformat()},
        "so_su_kien": events,
        "luot_dang_ky": registrations,
        "tinh_den": now.isoformat(),  # giờ Việt Nam
    }, 200)
