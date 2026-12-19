"""Số liệu tổng hợp cho API KPI: số sự kiện và lượt đăng ký của một năm báo cáo. Đếm TRỰC TIẾP từ events/registrations.

Năm báo cáo N chạy từ 01/10/(N-1) đến hết 30/9/N (vd 2026 = 01/10/2025 – 30/9/2026).
Quy tắc đếm (thống nhất với trang thống kê):
- Lọc theo events.ngay_bat_dau (đã là giờ Việt Nam, không đổi múi giờ). Sự kiện nhiều ngày tính vào ngày bắt đầu.
- Chỉ đếm sự kiện ĐÃ BẮT ĐẦU (ngay_bat_dau <= giờ hiện tại, giờ Việt Nam). Chưa bắt đầu thì không tính.
- Không đếm sự kiện hủy/nháp (events.trang_thai thuộc EXCLUDED_STATUSES) và đăng ký của chúng.
- Chỉ đếm đăng ký trang_thai = 'active'. Một người đăng ký 3 sự kiện = 3 lượt; trong CÙNG một sự kiện chỉ 1 lượt.
KHÔNG đọc họ tên, email, mã CB/SV của người đăng ký -- chỉ đếm."""
from datetime import date, datetime, time, timedelta

from sqlalchemy import distinct, func

from event_checkin.models import db
from event_checkin.models.event import Event
from event_checkin.models.past_event import PastEvent
from event_checkin.models.registration import STATUS_ACTIVE, Registration
from event_checkin.utils.timezone import now_vn_naive

EXCLUDED_STATUSES = ("cancelled", "canceled", "draft", "da_huy", "huy", "nhap")
MIN_YEAR = 2000
MAX_YEAR = 2100


def current_report_year(today=None):
    """Năm báo cáo đang chạy: từ 01/10 trở đi thuộc năm báo cáo của năm sau."""
    today = today or now_vn_naive().date()
    return today.year + 1 if today.month >= 10 else today.year


def year_range(year):
    return date(year - 1, 10, 1), date(year, 9, 30)


def year_totals(year, now=None):
    """(số sự kiện, lượt đăng ký) của năm báo cáo `year`: đếm trên hệ thống + sự kiện nhập bổ sung (su_kien_bo_sung)."""
    now = now or now_vn_naive()
    events, registrations = system_totals(year, now)
    start, end = year_range(year)
    extra_events, extra_registrations = db.session.query(
        func.count(PastEvent.id), func.coalesce(func.sum(PastEvent.so_dang_ky), 0)
    ).filter(PastEvent.ngay >= start, PastEvent.ngay <= end, PastEvent.ngay <= now.date()).one()
    return events + int(extra_events), registrations + int(extra_registrations)


def system_totals(year, now=None):
    """(số sự kiện, lượt đăng ký) đếm TỰ ĐỘNG từ hệ thống của năm báo cáo `year`, tính đến `now` (giờ Việt Nam)."""
    now = (now or now_vn_naive()).replace(microsecond=0)
    start, end = year_range(year)
    conditions = (
        Event.ngay_bat_dau >= datetime.combine(start, time.min),
        Event.ngay_bat_dau < datetime.combine(end + timedelta(days=1), time.min),
        Event.ngay_bat_dau <= now,
        func.lower(func.coalesce(Event.trang_thai, "")).notin_(EXCLUDED_STATUSES),
    )
    event_count = db.session.query(func.count(Event.id)).filter(*conditions).scalar() or 0
    registration_count = (
        db.session.query(func.count(distinct(func.concat(Registration.event_id, "-", Registration.ma_cbsv))))
        .join(Event, Event.id == Registration.event_id)
        .filter(*conditions, Registration.trang_thai == STATUS_ACTIVE)
        .scalar() or 0
    )
    return int(event_count), int(registration_count)
