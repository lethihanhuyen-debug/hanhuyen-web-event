"""Migration 010: bảng của module Báo cáo thống kê (tiền tố bc_).

Chạy tại thư mục gốc của app (nơi có app.py), bằng python của venv, SAU m001..m009:

    python -m event_checkin.migrations.m010_bao_cao_thong_ke --dry-run   # chỉ xem sẽ làm gì
    python -m event_checkin.migrations.m010_bao_cao_thong_ke             # thực hiện
    python -m event_checkin.migrations.m010_bao_cao_thong_ke --check     # kiểm tra (mã thoát 0 + "OK" là đạt)

Chỉ TẠO MỚI 2 bảng, không đụng bảng/cột/dữ liệu nào của event:
- bc_nam       (nam PK, don_vi, truong, ngay_lap, nguoi_ky, noi_dung, phien_ban, created_at, updated_at, updated_by_name)
- bc_so_lieu   (nam + ma_chi_tieu PK, gia_tri DECIMAL(18,2), nguon), khóa ngoại -> bc_nam.nam (xóa năm thì xóa số liệu)

- Chạy lại nhiều lần vẫn an toàn: bảng nào có rồi thì bỏ qua (nếu có bảng nhưng thiếu cột thì báo, KHÔNG tự sửa).
- Quên chạy: chỉ module báo cáo báo bảo trì (503), các trang khác vẫn chạy bình thường (xem controllers/report_controller.py).
  Chạy xong KHÔNG cần khởi động lại app (trang báo cáo tự kiểm tra lại sau tối đa 30 giây).
- Không import app.py (xem _standalone_app). Số liệu cũ nhập bằng scripts/nhap_bao_cao_cu.py (chạy SAU m010).
"""
import sys

from sqlalchemy import inspect

TABLES = ("bc_nam", "bc_so_lieu")


def _metadata():
    from event_checkin.models.report import BcBase

    return BcBase.metadata


def schema_problems():
    """Bảng/cột còn thiếu (rỗng = đạt). Cần app context."""
    from event_checkin.models import db

    inspector = inspect(db.engine)
    existing = set(inspector.get_table_names())
    problems = []
    for name in TABLES:
        if name not in existing:
            problems.append(f"thiếu bảng {name}")
            continue
        have = {column["name"] for column in inspector.get_columns(name)}
        for column in _metadata().tables[name].columns:
            if column.name not in have:
                problems.append(f"thiếu cột {name}.{column.name}")
    return problems


def problems():
    return schema_problems()


def migrate(dry_run=False):
    from event_checkin.models import db

    existing = set(inspect(db.engine).get_table_names())
    lines = []
    for name in TABLES:
        if name in existing:
            continue
        lines.append(("[xem trước] " if dry_run else "") + f"tạo bảng {name}")
    if lines and not dry_run:
        _metadata().create_all(db.engine, checkfirst=True)     # bc_nam trước bc_so_lieu (theo khóa ngoại)
    return lines


def _standalone_app():
    """Ứng dụng Flask tối thiểu (chỉ cấu hình + db). KHÔNG import app.py."""
    from flask import Flask

    from config import Config
    from event_checkin.models import db

    app = Flask(__name__)
    app.config.from_object(Config)
    db.init_app(app)
    return app


def main(argv=None, app=None):
    argv = sys.argv[1:] if argv is None else argv
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    app = app or _standalone_app()
    with app.app_context():
        if "--check" in argv:
            found = problems()
            if found:
                print("CHƯA ĐỦ: " + "; ".join(found) + ". Hãy chạy m010 (không kèm --check).")
                return 1
            print("OK: m010 đã chạy (đủ bảng bc_nam, bc_so_lieu).")
            return 0
        dry_run = "--dry-run" in argv
        lines = migrate(dry_run=dry_run)
        print("\n".join(lines) if lines else "Mọi thứ đã có sẵn, không cần làm gì.")
        if dry_run:
            return 0
        found = problems()
    if found:
        print("CẢNH BÁO: " + "; ".join(found))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
