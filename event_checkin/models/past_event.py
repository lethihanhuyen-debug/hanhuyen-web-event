from datetime import datetime

from event_checkin.models import db


class PastEvent(db.Model):
    """Sự kiện ĐÃ TỔ CHỨC nhưng không đăng ký qua hệ thống (vd. trước khi có web), nhập bổ sung để đủ số liệu.

    Bảng riêng, chỉ dùng cho số liệu thống kê/KPI: không xuất hiện ở trang chủ, không có người đăng ký, check-in hay
    chứng chỉ, và KHÔNG đụng bảng events/registrations. Số người đăng ký do người nhập tự ghi.
    Bảng mới, tự tạo khi app khởi động (db.create_all)."""

    __tablename__ = "su_kien_bo_sung"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    ten_su_kien = db.Column(db.String(255), nullable=False)
    ngay = db.Column(db.Date, nullable=False)
    co_so = db.Column(db.String(50))
    so_dang_ky = db.Column(db.Integer, nullable=False, default=0)
    ghi_chu = db.Column(db.String(500))
    created_by = db.Column(db.String(50))
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
