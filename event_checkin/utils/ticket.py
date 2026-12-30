"""Phiếu đăng ký (thông tin + mã QR) và email xác nhận gửi ở nền.

Phiếu chỉ được trả cho chính người vừa đăng ký (phản hồi của POST /register) hoặc người đã đăng nhập Google ở trang
"Sự kiện của tôi" -- không có URL công khai."""
import logging
from concurrent.futures import ThreadPoolExecutor

from event_checkin.utils.email_service import send_registration_email
from event_checkin.utils.qr import png_data_url, qr_png

logger = logging.getLogger(__name__)

_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="registration-mailer")


def event_time_text(event):
    start, end = event.ngay_bat_dau, event.ngay_ket_thuc
    if start.date() == end.date():
        return f"{start:%H:%M} - {end:%H:%M}, ngày {start:%d/%m/%Y}"
    return f"{start:%H:%M %d/%m/%Y} - {end:%H:%M %d/%m/%Y}"


def build_ticket(registration):
    """(phiếu dạng dict, ảnh PNG của mã QR). Đăng ký chưa có token thì người gọi phải ensure_qr_token() + commit trước."""
    user, event = registration.user, registration.event
    png = qr_png(registration.qr_token)
    place = ", ".join(part for part in (event.dia_diem, event.co_so) if part and part != "Khác")
    return {
        "ho_ten": user.ho_ten,
        "ma_cbsv": registration.ma_cbsv,
        "email": registration.email or "",
        "don_vi": user.ten_don_vi,
        "ten_su_kien": event.ten_su_kien,
        "thoi_gian": event_time_text(event),
        "dia_diem": place,
        "qr": png_data_url(png),
    }, png


def queue_confirmation_email(app, ticket, png):
    """Đưa email xác nhận vào hàng đợi nền, trả về ngay. Lỗi chỉ ghi log, không ảnh hưởng đăng ký."""
    data = {key: ticket[key] for key in ("ho_ten", "email", "ten_su_kien", "thoi_gian", "dia_diem")}

    def run():
        try:
            with app.app_context():
                send_registration_email(png=png, **data)
        except Exception:  # noqa: BLE001
            logger.exception("Không gửi được email xác nhận đăng ký")

    _executor.submit(run)


def wait_for_pending_emails(timeout=30):
    """Chờ hàng đợi gửi xong (dùng trong test)."""
    _executor.submit(lambda: None).result(timeout)
