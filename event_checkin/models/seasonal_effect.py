"""Cài đặt "Hiệu ứng theo mùa". Bảng MỚI, tự tạo khi app khởi động (db.create_all) -- không đụng bảng cũ."""
from datetime import datetime

from event_checkin.models import db


class SeasonalEffectState(db.Model):
    """Hiệu ứng đang bật ở trang chủ: đúng 1 dòng (id = 1). Chưa có dòng hoặc active_key rỗng = không hiệu ứng nào."""

    __tablename__ = "seasonal_effect_state"

    id = db.Column(db.Integer, primary_key=True, autoincrement=False)
    active_key = db.Column(db.String(40))          # tên file JSON trong static/hieu-ung
    updated_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)
