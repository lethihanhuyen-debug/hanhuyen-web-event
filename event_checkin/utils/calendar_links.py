"""Liên kết "Thêm vào Google Calendar", địa chỉ tuyệt đối của trang sự kiện cho Open Graph.

Một chỗ duy nhất quyết định sự kiện nào được công khai (`event_is_public`) và sự kiện nào cho thêm vào lịch
(`calendar_available`).
"""
import urllib.parse
from datetime import timedelta

from flask import current_app, request, url_for

TZ_NAME = "Asia/Ho_Chi_Minh"


def event_is_public(event):
    """Trang chi tiết hiện công khai mọi sự kiện (chưa có trạng thái nháp/ẩn). Nếu sau này thêm cờ ẩn thì chỉ sửa ở đây."""
    return event is not None


def calendar_available(event):
    """Cho thêm vào lịch khi sự kiện công khai và chưa kết thúc."""
    return event_is_public(event) and event.computed_status != "ended"


def site_base_url():
    """EVENT_SITE_URL (nếu cấu hình) hoặc địa chỉ đang được gọi; không có '/' ở cuối."""
    configured = (current_app.config.get("EVENT_SITE_URL") or "").strip().rstrip("/")
    return configured or request.host_url.rstrip("/")


def absolute_url(path):
    return site_base_url() + path


def event_page_url(event):
    return absolute_url(url_for("register.event_register", event_id=event.id))


def location_text(event):
    parts = [(event.dia_diem or "").strip(), (event.co_so or "").strip()]
    parts = [p for p in parts if p]
    return ", ".join(dict.fromkeys(parts))


def _end_of(event):
    end = event.ngay_ket_thuc
    if end is None or end <= event.ngay_bat_dau:
        end = event.ngay_bat_dau + timedelta(hours=1)
    return end


def _stamp(value):
    return value.strftime("%Y%m%dT%H%M%S")


def _description(event):
    text = (event.mo_ta or "").strip()
    link = event_page_url(event)
    return f"{text}\n\n{link}" if text else link


def google_calendar_url(event):
    params = {
        "action": "TEMPLATE",
        "text": event.ten_su_kien,
        "dates": f"{_stamp(event.ngay_bat_dau)}/{_stamp(_end_of(event))}",
        "ctz": TZ_NAME,
        "details": _description(event),
    }
    place = location_text(event)
    if place:
        params["location"] = place
    return "https://calendar.google.com/calendar/render?" + urllib.parse.urlencode(params, quote_via=urllib.parse.quote)
