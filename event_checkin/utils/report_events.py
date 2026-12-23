"""Số sự kiện và lượt đăng ký cho báo cáo thống kê. Đếm TRỰC TIẾP từ events/registrations, không lưu bản sao.

Quy tắc (đã thống nhất):
- Lọc theo events.ngay_bat_dau (đã là giờ Việt Nam, KHÔNG đổi múi giờ): từ 00:00 ngày `from` đến trước 00:00 ngày sau `to`.
  Sự kiện nhiều ngày tính vào ngày bắt đầu.
- Chỉ đếm sự kiện ĐÃ BẮT ĐẦU: ngay_bat_dau <= giờ hiện tại (giờ Việt Nam). Đang diễn ra và đã kết thúc đều tính;
  sự kiện chưa bắt đầu không tính (số liệu có mốc "tính đến" = thời điểm gọi).
- Không đếm sự kiện đã hủy / nháp (events.trang_thai thuộc EXCLUDED_STATUSES) và đăng ký của chúng. Hiện hệ thống
  chưa có trạng thái này (chỉ upcoming/ongoing/ended) nên quy tắc chưa loại gì; giữ sẵn để không phải sửa khi có.
- Chỉ đếm đăng ký trang_thai = 'active'; sự kiện 0 đăng ký vẫn tính (lượt = 0).
- Một người đăng ký 3 sự kiện = 3 lượt; một người trong CÙNG một sự kiện chỉ 1 lượt (đếm DISTINCT ma_cbsv; bảng còn có
  unique (ma_cbsv, event_id) nên thực tế không thể trùng).
KHÔNG đọc họ tên, email, mã CB/SV của người đăng ký.
"""
from datetime import datetime, time, timedelta

from sqlalchemy import distinct, func

from event_checkin.models import db
from event_checkin.models.event import Event
from event_checkin.models.registration import STATUS_ACTIVE, Registration
from event_checkin.utils.report_year import year_range
from event_checkin.utils.timezone import now_vn_naive

# Trạng thái sự kiện KHÔNG được đếm (so sánh không phân biệt hoa thường). Hệ thống hiện chưa có các trạng thái này.
EXCLUDED_STATUSES = ("cancelled", "canceled", "draft", "da_huy", "huy", "nhap")


def _counted(start, end, now):
    """Điều kiện chọn sự kiện được đếm: trong [start, end], đã bắt đầu (<= now), không hủy/nháp."""
    lower = datetime.combine(start, time.min)
    upper = datetime.combine(end + timedelta(days=1), time.min)
    return (Event.ngay_bat_dau >= lower, Event.ngay_bat_dau < upper, Event.ngay_bat_dau <= now,
            func.lower(func.coalesce(Event.trang_thai, "")).notin_(EXCLUDED_STATUSES))


def year_totals(year, now=None):
    """(số sự kiện, lượt đăng ký) của năm báo cáo `year`, tính đến `now`. Quy tắc ở đầu file."""
    now = (now or now_vn_naive()).replace(microsecond=0)
    start, end = year_range(year)
    conditions = _counted(start, end, now)
    event_count = db.session.query(func.count(Event.id)).filter(*conditions).scalar() or 0
    registration_count = (
        db.session.query(func.count(distinct(func.concat(Registration.event_id, "-", Registration.ma_cbsv))))
        .join(Event, Event.id == Registration.event_id)
        .filter(*conditions, Registration.trang_thai == STATUS_ACTIVE)
        .scalar() or 0
    )
    return int(event_count), int(registration_count)
