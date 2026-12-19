"""Cài đặt "Hiệu ứng theo mùa". 2 bảng MỚI, tự tạo khi app khởi động (db.create_all) -- không đụng bảng cũ.

Chưa lưu gì thì TẮT TẤT CẢ (admin phải tự bật); lịch điền sẵn lấy từ static/hieu-ung/<tên>.json."""
from datetime import datetime

from event_checkin.models import db


class SeasonalEffectConfig(db.Model):
    """Chế độ chung: đúng 1 dòng (id = 1)."""

    __tablename__ = "seasonal_effect_config"

    id = db.Column(db.Integer, primary_key=True, autoincrement=False)
    mode = db.Column(db.String(10), nullable=False, default="off")    # off | auto | fixed
    fixed_key = db.Column(db.String(40))                             # hiệu ứng được chọn khi mode = fixed
    updated_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)


class SeasonalEffect(db.Model):
    """Cài đặt riêng của 1 hiệu ứng (key = tên file JSON)."""

    __tablename__ = "seasonal_effects"

    key = db.Column(db.String(40), primary_key=True)
    enabled = db.Column(db.Boolean, nullable=False, default=True)
    start_md = db.Column(db.String(5))       # "DD/MM" -- hiệu ứng lặp hằng năm
    end_md = db.Column(db.String(5))
    start_date = db.Column(db.Date)          # ngày cụ thể -- hiệu ứng theo_ngay_cu_the (Tết)
    end_date = db.Column(db.Date)
    updated_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)
