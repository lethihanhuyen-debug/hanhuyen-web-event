"""Quy tắc email theo đối tượng, dùng chung cho form đăng ký và form check-in tại chỗ.

Cán bộ / Sinh viên bắt buộc email của trường; Ngoài trường dùng email hợp lệ bất kỳ. Đăng ký cũ không bị kiểm tra lại."""
import re

EMAIL_PATTERN = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
SCHOOL_EMAIL_DOMAIN = "@hcmussh.edu.vn"
SCHOOL_GROUPS = ("Cán bộ", "Sinh viên")


def is_school_email(email):
    return (email or "").strip().lower().endswith(SCHOOL_EMAIL_DOMAIN)


def school_email_error(chuc_vu, email):
    """Câu báo lỗi nếu email không đúng quy tắc của đối tượng, ngược lại None."""
    if chuc_vu in SCHOOL_GROUPS and not is_school_email(email):
        return f"Đối tượng {chuc_vu} phải dùng email trường (đuôi {SCHOOL_EMAIL_DOMAIN})."
    return None
