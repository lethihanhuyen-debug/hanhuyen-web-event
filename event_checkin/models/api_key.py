from datetime import datetime

from event_checkin.models import db


class ApiKey(db.Model):
    """Khóa API cho hệ thống bên ngoài (hiện dùng cho /api/kpi/tong-quan). Chỉ lưu BĂM (sha256) của khóa, không lưu khóa
    gốc: khóa chỉ hiện MỘT LẦN lúc tạo, lộ DB cũng không dùng lại được. Cùng lúc chỉ một khóa còn hiệu lực
    (tạo khóa mới thì khóa cũ bị thu hồi). Bảng mới, tự tạo khi app khởi động (db.create_all) -- không đụng bảng cũ."""

    __tablename__ = "api_keys"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    key_hash = db.Column(db.String(64), nullable=False, unique=True)
    key_prefix = db.Column(db.String(8), nullable=False)          # 8 ký tự đầu, để nhận ra khóa nào (không đủ để dùng)
    created_by = db.Column(db.String(50))                          # tên đăng nhập người tạo
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    revoked_at = db.Column(db.DateTime)
    last_used_at = db.Column(db.DateTime)
