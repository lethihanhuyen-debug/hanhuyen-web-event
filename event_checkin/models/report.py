"""Bảng của module Báo cáo thống kê (tiền tố bc_).

CỐ Ý dùng MetaData RIÊNG, không dùng db.Model / db.metadata: app.py gọi db.create_all() mỗi lần khởi động, nếu các bảng này
nằm trong db.metadata thì chúng sẽ tự được tạo và không còn "chưa chạy m010". Giờ chỉ migration m010 mới tạo chúng.
Vẫn dùng chung kết nối: truy vấn qua db.session như mọi model khác. File này KHÔNG được import trong models/__init__.py.

Không có khóa ngoại sang bảng của event (admins...): ghi lại tên người sửa dạng chữ để xóa tài khoản không ảnh hưởng.
"""
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, MetaData, Numeric, SmallInteger, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

TABLE_OPTIONS = {"mysql_charset": "utf8mb4", "mysql_engine": "InnoDB"}


class BcBase(DeclarativeBase):
    metadata = MetaData()


class BcNam(BcBase):
    """Một năm báo cáo N (01/10/N - 30/9/N+1). Khóa là số năm (2025), không phải "2025-2026"."""

    __tablename__ = "bc_nam"
    __table_args__ = (TABLE_OPTIONS,)

    nam: Mapped[int] = mapped_column(SmallInteger, primary_key=True, autoincrement=False)
    don_vi: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    truong: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    ngay_lap: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    nguoi_ky: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    # JSON dạng chữ (TEXT cho chạy được trên mọi bản MySQL/MariaDB): tên nhiệm vụ, mốc/chỉ tiêu kế hoạch, nhận xét
    noi_dung: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    # Khóa lạc quan: mỗi lần lưu +1; lưu với phien_ban cũ thì bị từ chối (xem utils/report_data.py)
    phien_ban: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow)  # giờ Việt Nam
    updated_by_name: Mapped[str] = mapped_column(String(100), nullable=False, default="")


class BcSoLieu(BcBase):
    """Một chỉ tiêu số của một năm. ma_chi_tieu là đường dẫn trong báo cáo, vd. "visits.0.value", "events"."""

    __tablename__ = "bc_so_lieu"
    __table_args__ = (TABLE_OPTIONS,)

    nam: Mapped[int] = mapped_column(
        SmallInteger, ForeignKey("bc_nam.nam", ondelete="CASCADE"), primary_key=True, autoincrement=False
    )
    ma_chi_tieu: Mapped[str] = mapped_column(String(60), primary_key=True)
    gia_tri: Mapped[object] = mapped_column(Numeric(18, 2), nullable=True)
    nguon: Mapped[str] = mapped_column(String(10), nullable=False, default="web")  # 'import' | 'web'
