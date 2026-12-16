"""Số sự kiện và lượt đăng ký cho báo cáo thống kê. Đếm TRỰC TIẾP từ events/registrations, không lưu bản sao.

Quy tắc (đã thống nhất):
- Lọc theo events.ngay_bat_dau (đã là giờ Việt Nam, KHÔNG đổi múi giờ): từ 00:00 ngày `from` đến trước 00:00 ngày sau `to`.
  Sự kiện nhiều ngày tính vào ngày bắt đầu.
- Không lọc theo events.trang_thai (sự kiện không có trạng thái nháp/hủy); sự kiện chưa diễn ra vẫn tính.
- Chỉ đếm đăng ký trang_thai = 'active'; sự kiện 0 đăng ký vẫn tính (lượt = 0).
- Một người đăng ký 3 sự kiện = 3 lượt.
KHÔNG đọc họ tên, email, mã CB/SV của người đăng ký.
"""
from datetime import date, datetime, time, timedelta

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font
from openpyxl.utils import get_column_letter
from sqlalchemy import and_, func

from event_checkin.models import db
from event_checkin.models.event import Event
from event_checkin.models.registration import STATUS_ACTIVE, Registration
from event_checkin.utils.report_year import year_range

MAX_MONTHS = 60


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


def event_stats(start, end):
    """Số liệu trong [start, end] (hai đầu đều tính, theo ngày bắt đầu của sự kiện)."""
    lower = datetime.combine(start, time.min)
    upper = datetime.combine(end + timedelta(days=1), time.min)
    rows = (
        db.session.query(Event.id, Event.ten_su_kien, Event.ngay_bat_dau, func.count(Registration.id))
        .outerjoin(Registration, and_(Registration.event_id == Event.id, Registration.trang_thai == STATUS_ACTIVE))
        .filter(Event.ngay_bat_dau >= lower, Event.ngay_bat_dau < upper)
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
        "total_events": len(events),
        "total_registrations": sum(item["luot_dang_ky"] for item in events),
        "months": [
            {"month": f"{y}-{m:02d}", "label": f"Tháng {m}/{y}", "events": value[0], "registrations": value[1]}
            for (y, m), value in months.items()
        ],
        "events": events,
    }


def year_totals(year):
    """(số sự kiện, lượt đăng ký) của năm báo cáo `year`."""
    start, end = year_range(year)
    lower = datetime.combine(start, time.min)
    upper = datetime.combine(end + timedelta(days=1), time.min)
    event_count = db.session.query(func.count(Event.id)).filter(
        Event.ngay_bat_dau >= lower, Event.ngay_bat_dau < upper).scalar() or 0
    registration_count = (
        db.session.query(func.count(Registration.id))
        .join(Event, Event.id == Registration.event_id)
        .filter(Event.ngay_bat_dau >= lower, Event.ngay_bat_dau < upper, Registration.trang_thai == STATUS_ACTIVE)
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
    summary.append([f"Xuất lúc: {exported_at.strftime('%d/%m/%Y %H:%M')} (giờ Việt Nam)"])
    summary.append([])
    summary.append(["Số sự kiện", stats["total_events"]])
    summary.append(["Số lượt đăng ký tham dự", stats["total_registrations"]])
    summary.append(["Ghi chú", "Một người đăng ký 3 sự kiện tính là 3 lượt; chỉ tính đăng ký còn hiệu lực."])
    for row in (5, 6, 7):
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
