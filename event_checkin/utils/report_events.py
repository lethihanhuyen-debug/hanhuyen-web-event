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
from datetime import date, datetime, time, timedelta

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font
from openpyxl.utils import get_column_letter
from sqlalchemy import and_, distinct, func

from event_checkin.models import db
from event_checkin.models.event import Event
from event_checkin.models.registration import STATUS_ACTIVE, Registration
from event_checkin.utils.report_year import year_range
from event_checkin.utils.timezone import now_vn_naive

MAX_MONTHS = 60
# Trạng thái sự kiện KHÔNG được đếm (so sánh không phân biệt hoa thường). Hệ thống hiện chưa có các trạng thái này.
EXCLUDED_STATUSES = ("cancelled", "canceled", "draft", "da_huy", "huy", "nhap")


class RangeError(ValueError):
    """Khoảng ngày không hợp lệ; str(error) là câu báo lỗi tiếng Việt trả cho người dùng."""


def _parse_date(text, name):
    if not text:
        raise RangeError(f"Thiếu ngày '{name}'. Dùng định dạng YYYY-MM-DD, ví dụ 2026-10-01.")
    try:
        if len(text) != 10:
            raise ValueError
        return datetime.strptime(text, "%Y-%m-%d").date()
    except ValueError:
        raise RangeError(f"Ngày '{name}' không đúng định dạng. Dùng YYYY-MM-DD, ví dụ 2026-10-01.") from None


def parse_range(from_text, to_text):
    start = _parse_date((from_text or "").strip(), "from")
    end = _parse_date((to_text or "").strip(), "to")
    if start > end:
        raise RangeError("Ngày bắt đầu (from) không được sau ngày kết thúc (to).")
    if (end.year - start.year) * 12 + end.month - start.month + 1 > MAX_MONTHS:
        raise RangeError(f"Khoảng ngày tối đa {MAX_MONTHS // 12} năm.")
    return start, end


def _months(start, end):
    year, month = start.year, start.month
    while (year, month) <= (end.year, end.month):
        yield year, month
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)


def _counted(start, end, now):
    """Điều kiện chọn sự kiện được đếm: trong [start, end], đã bắt đầu (<= now), không hủy/nháp."""
    lower = datetime.combine(start, time.min)
    upper = datetime.combine(end + timedelta(days=1), time.min)
    return (Event.ngay_bat_dau >= lower, Event.ngay_bat_dau < upper, Event.ngay_bat_dau <= now,
            func.lower(func.coalesce(Event.trang_thai, "")).notin_(EXCLUDED_STATUSES))


def event_stats(start, end, now=None):
    """Số liệu trong [start, end] (hai đầu đều tính, theo ngày bắt đầu của sự kiện), tính đến `now` (giờ Việt Nam)."""
    now = (now or now_vn_naive()).replace(microsecond=0)
    rows = (
        db.session.query(Event.id, Event.ten_su_kien, Event.ngay_bat_dau,
                         func.count(distinct(Registration.ma_cbsv)))
        .outerjoin(Registration, and_(Registration.event_id == Event.id, Registration.trang_thai == STATUS_ACTIVE))
        .filter(*_counted(start, end, now))
        .group_by(Event.id, Event.ten_su_kien, Event.ngay_bat_dau)
        .order_by(Event.ngay_bat_dau, Event.id)
        .all()
    )
    months = {key: [0, 0] for key in _months(start, end)}
    events = []
    for event_id, name, begins, count in rows:
        months[(begins.year, begins.month)][0] += 1
        months[(begins.year, begins.month)][1] += count
        events.append({"id": event_id, "ten_su_kien": name, "ngay_bat_dau": begins.strftime("%Y-%m-%d %H:%M"),
                       "luot_dang_ky": count})
    return {
        "from": start.isoformat(),
        "to": end.isoformat(),
        "tinh_den": now.strftime("%d/%m/%Y %H:%M"),
        "tinh_den_iso": now.isoformat(),
        "total_events": len(events),
        "total_registrations": sum(item["luot_dang_ky"] for item in events),
        "months": [
            {"month": f"{y}-{m:02d}", "label": f"Tháng {m}/{y}", "events": value[0], "registrations": value[1]}
            for (y, m), value in months.items()
        ],
        "events": events,
    }


def year_totals(year, now=None):
    """(số sự kiện, lượt đăng ký) của năm báo cáo `year`, tính đến `now`. Cùng quy tắc với event_stats."""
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


def _text_cell(cell, text):
    """Ghi chuỗi thuần: tên sự kiện bắt đầu bằng "=", "+", "-", "@" không bị Excel hiểu là công thức."""
    cell.value = text
    cell.data_type = "s"
    cell.alignment = Alignment(wrap_text=True, vertical="top")


def build_workbook(stats, exported_at):
    """Excel theo kỳ đang lọc. Ghi rõ khoảng ngày và thời điểm xuất (giờ Việt Nam). Không có thông tin người đăng ký."""
    fmt = lambda iso: date.fromisoformat(iso).strftime("%d/%m/%Y")  # noqa: E731
    workbook = Workbook()
    summary = workbook.active
    summary.title = "Tổng hợp"
    bold = Font(bold=True)
    summary.append(["Thống kê sự kiện và lượt đăng ký tham dự"])
    summary["A1"].font = Font(bold=True, size=14)
    summary.append([f"Khoảng ngày (theo ngày bắt đầu sự kiện): {fmt(stats['from'])} – {fmt(stats['to'])}"])
    summary.append([f"Số liệu tính đến: {stats['tinh_den']} (giờ Việt Nam)"])
    summary.append([f"Xuất lúc: {exported_at.strftime('%d/%m/%Y %H:%M')} (giờ Việt Nam)"])
    summary.append([])
    summary.append(["Số sự kiện", stats["total_events"]])
    summary.append(["Số lượt đăng ký tham dự", stats["total_registrations"]])
    summary.append(["Ghi chú", "Chỉ tính sự kiện đã bắt đầu, không hủy/nháp; chỉ tính đăng ký còn hiệu lực; một người đăng ký 3 sự kiện tính là 3 lượt, trong cùng một sự kiện chỉ 1 lượt."])
    for row in (6, 7, 8):
        summary.cell(row=row, column=1).font = bold
    summary.append([])
    summary.append(["Tháng", "Số sự kiện", "Số lượt đăng ký"])
    for cell in summary[summary.max_row]:
        cell.font = bold
    for month in stats["months"]:
        summary.append([month["label"], month["events"], month["registrations"]])
    summary.column_dimensions["A"].width = 34
    summary.column_dimensions["B"].width = 16
    summary.column_dimensions["C"].width = 18

    sheet = workbook.create_sheet("Danh sách sự kiện")
    sheet.append(["STT", "Tên sự kiện", "Ngày diễn ra (bắt đầu)", "Số lượt đăng ký"])
    for cell in sheet[1]:
        cell.font = bold
    for index, item in enumerate(stats["events"], start=1):
        sheet.append([index, None, None, item["luot_dang_ky"]])
        _text_cell(sheet.cell(row=index + 1, column=2), item["ten_su_kien"])
        begins = datetime.strptime(item["ngay_bat_dau"], "%Y-%m-%d %H:%M")
        sheet.cell(row=index + 1, column=3).value = begins.strftime("%d/%m/%Y %H:%M")
    for column, width in enumerate((6, 60, 22, 16), start=1):
        sheet.column_dimensions[get_column_letter(column)].width = width
    return workbook
