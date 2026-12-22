"""Năm báo cáo. Quy ước: năm báo cáo N chạy từ 01/10/N-1 đến hết 30/9/N (kỳ KẾT THÚC năm N; "2026" = 01/10/2025 – 30/9/2026), ghi bằng MỘT số ("2026"), luôn kèm khoảng ngày."""
import re
from datetime import date

# Từ năm báo cáo này trở đi, số sự kiện và lượt đăng ký lấy tự động từ hệ thống sự kiện (không nhập tay).
AUTO_FROM_YEAR = 2026
MIN_YEAR = 2000
MAX_YEAR = 2100

_LEGACY = re.compile(r"^(\d{4})\s*[-–]\s*(\d{4})$")


def parse_year(value):
    """"2025" / 2025 -> 2025. Khóa cũ "2025-2026" -> 2026, tức năm kết thúc (chỉ khi năm sau = năm trước + 1). Không hợp lệ -> None."""
    text = str(value).strip() if value is not None else ""
    match = _LEGACY.match(text)
    if match:
        first, second = int(match.group(1)), int(match.group(2))
        year = second if second == first + 1 else None
    elif re.fullmatch(r"\d{4}", text):
        year = int(text)
    else:
        year = None
    return year if year is not None and MIN_YEAR <= year <= MAX_YEAR else None


def year_range(year):
    """(ngày đầu, ngày cuối) của năm báo cáo, cả hai đều thuộc năm."""
    return date(year - 1, 10, 1), date(year, 9, 30)


def period_text(year):
    return f"01/10/{year - 1} – 30/9/{year}"


def year_label(year):
    return f"Năm {year} ({period_text(year)})"


def is_auto_year(year):
    return year >= AUTO_FROM_YEAR
