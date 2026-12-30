"""Nội dung mở rộng của trang chi tiết sự kiện: chương trình, câu hỏi thường gặp (FAQ) riêng và dùng chung.

4 bảng MỚI (không sửa bảng/cột nào của event), tạo bởi migration m011 hoặc tự tạo khi app khởi động (db.create_all):
- event_chuong_trinh : các dòng chương trình của từng sự kiện (ngày, giờ bắt đầu/kết thúc, nội dung, diễn giả)
- event_faq          : câu hỏi riêng của từng sự kiện
- faq_chung          : bộ câu hỏi dùng chung cho mọi sự kiện (quản trị ở /admin/faq)
- event_faq_setting  : công tắc "dùng bộ câu hỏi chung" của từng sự kiện (không có dòng = tắt)

Khóa ngoại về events đều ON DELETE CASCADE: xóa sự kiện thì nội dung đi theo. Chỉ mục (event_id, thu_tu) khai báo cùng
CREATE TABLE để khóa ngoại dùng luôn, không có chỉ mục trùng.
"""
from datetime import datetime

from sqlalchemy import Index

from event_checkin.models import db

# Giới hạn độ dài/số lượng (kiểm tra ở server, xem utils/event_content.py)
MAX_PROGRAM_ITEMS = 40
MAX_FAQ_ITEMS = 30
PROGRAM_CONTENT_MAX = 300
PROGRAM_SPEAKER_MAX = 150
FAQ_QUESTION_MAX = 300
FAQ_ANSWER_MAX = 2000

TABLES = ("event_chuong_trinh", "event_faq", "faq_chung", "event_faq_setting")


class EventChuongTrinh(db.Model):
    __tablename__ = "event_chuong_trinh"
    __table_args__ = (Index("ix_event_chuong_trinh_event_thu_tu", "event_id", "thu_tu"),)

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    event_id = db.Column(db.Integer, db.ForeignKey("events.id", ondelete="CASCADE"), nullable=False)
    thu_tu = db.Column(db.Integer, nullable=False, default=0)
    ngay = db.Column(db.Date)                       # chỉ dùng cho sự kiện nhiều ngày; NULL với sự kiện một ngày
    gio_bat_dau = db.Column(db.Time, nullable=False)
    gio_ket_thuc = db.Column(db.Time)
    noi_dung = db.Column(db.String(PROGRAM_CONTENT_MAX), nullable=False)
    dien_gia = db.Column(db.String(PROGRAM_SPEAKER_MAX))


class EventFaq(db.Model):
    __tablename__ = "event_faq"
    __table_args__ = (Index("ix_event_faq_event_thu_tu", "event_id", "thu_tu"),)

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    event_id = db.Column(db.Integer, db.ForeignKey("events.id", ondelete="CASCADE"), nullable=False)
    thu_tu = db.Column(db.Integer, nullable=False, default=0)
    cau_hoi = db.Column(db.String(FAQ_QUESTION_MAX), nullable=False)
    tra_loi = db.Column(db.Text, nullable=False)


class FaqChung(db.Model):
    __tablename__ = "faq_chung"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    thu_tu = db.Column(db.Integer, nullable=False, default=0)
    cau_hoi = db.Column(db.String(FAQ_QUESTION_MAX), nullable=False)
    tra_loi = db.Column(db.Text, nullable=False)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow)


class EventFaqSetting(db.Model):
    __tablename__ = "event_faq_setting"

    event_id = db.Column(db.Integer, db.ForeignKey("events.id", ondelete="CASCADE"), primary_key=True)
    dung_chung = db.Column(db.Boolean, nullable=False, default=False)
