from event_checkin.models import db


class EventManualCount(db.Model):
    """Số người đăng ký NHẬP TAY cho sự kiện đã tổ chức (không đăng ký qua web). Có dòng ở bảng này nghĩa là sự kiện
    được nhập bổ sung. Bảng riêng (tự tạo khi app khởi động), không đổi bảng events; xóa sự kiện thì dòng tự xóa theo."""

    __tablename__ = "event_so_dang_ky_nhap_tay"

    event_id = db.Column(db.Integer, db.ForeignKey("events.id", ondelete="CASCADE"), primary_key=True, autoincrement=False)
    so_dang_ky = db.Column(db.Integer, nullable=False, default=0)
