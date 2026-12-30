"""Migration 011: nội dung trang chi tiết sự kiện (chương trình, câu hỏi thường gặp).

Chạy tại thư mục gốc của app (nơi có app.py), bằng python của venv, SAU m001..m010:

    python -m event_checkin.migrations.m011_noi_dung_su_kien --dry-run   # chỉ xem sẽ làm gì
    python -m event_checkin.migrations.m011_noi_dung_su_kien             # thực hiện
    python -m event_checkin.migrations.m011_noi_dung_su_kien --check     # kiểm tra (mã thoát 0 + "OK" là đạt)

Chỉ TẠO MỚI 4 bảng, không đụng bảng/cột/dữ liệu nào của event:
- event_chuong_trinh (event_id -> events.id CASCADE, thu_tu, ngay, gio_bat_dau, gio_ket_thuc, noi_dung, dien_gia)
- event_faq          (event_id -> events.id CASCADE, thu_tu, cau_hoi, tra_loi)
- faq_chung          (thu_tu, cau_hoi, tra_loi, updated_at)
- event_faq_setting  (event_id PK -> events.id CASCADE, dung_chung)
Chỉ mục (event_id, thu_tu) của 2 bảng đầu nằm ngay trong CREATE TABLE (khóa ngoại dùng luôn, không có chỉ mục trùng).

- App tự tạo các bảng này khi khởi động (db.create_all) nên bảng có thể đã tồn tại: chạy lại nhiều lần vẫn an toàn,
  bảng nào có rồi thì bỏ qua (thiếu cột/chỉ mục/khóa ngoại thì BÁO, KHÔNG tự sửa). Chỉ thiếu chỉ mục (event_id, thu_tu)
  trên bảng mới của chính migration này thì mới tự bổ sung.
- Không import app.py (xem _standalone_app).
"""
import sys

from sqlalchemy import inspect, text

TABLES = ("event_chuong_trinh", "event_faq", "faq_chung", "event_faq_setting")
# Bảng có chỉ mục (event_id, thu_tu)
INDEXED = {"event_chuong_trinh": "ix_event_chuong_trinh_event_thu_tu", "event_faq": "ix_event_faq_event_thu_tu"}
# Bảng có khóa ngoại events.id ON DELETE CASCADE
FK_TABLES = ("event_chuong_trinh", "event_faq", "event_faq_setting")


def _tables():
    from event_checkin.models import db

    return [db.metadata.tables[name] for name in TABLES]


def _has_index(inspector, name):
    for index in inspector.get_indexes(name):
        if list(index["column_names"]) == ["event_id", "thu_tu"]:
            return True
    return False


def schema_problems():
    """Bảng/cột/chỉ mục/khóa ngoại còn thiếu (rỗng = đạt). Cần app context."""
    from event_checkin.models import db

    inspector = inspect(db.engine)
    existing = set(inspector.get_table_names())
    problems = []
    for table in _tables():
        name = table.name
        if name not in existing:
            problems.append(f"thiếu bảng {name}")
            continue
        have = {column["name"] for column in inspector.get_columns(name)}
        for column in table.columns:
            if column.name not in have:
                problems.append(f"thiếu cột {name}.{column.name}")
        if name in INDEXED and not _has_index(inspector, name):
            problems.append(f"thiếu chỉ mục (event_id, thu_tu) của {name}")
        if name in FK_TABLES:
            ok = False
            for fk in inspector.get_foreign_keys(name):
                if (
                    fk["referred_table"] == "events"
                    and fk["constrained_columns"] == ["event_id"]
                    and (fk.get("options") or {}).get("ondelete", "").upper() == "CASCADE"
                ):
                    ok = True
            if not ok:
                problems.append(f"thiếu khóa ngoại {name}.event_id -> events.id (ON DELETE CASCADE)")
    return problems


def problems():
    return schema_problems()


def migrate(dry_run=False):
    from event_checkin.models import db

    inspector = inspect(db.engine)
    existing = set(inspector.get_table_names())
    lines = []
    missing = [table for table in _tables() if table.name not in existing]
    for table in missing:
        lines.append(("[xem trước] " if dry_run else "") + f"tạo bảng {table.name}")
    if missing and not dry_run:
        db.metadata.create_all(db.engine, tables=missing, checkfirst=True)
    # Bảng đã có (do app tự tạo hoặc chạy trước) nhưng thiếu chỉ mục (event_id, thu_tu): bổ sung (chỉ bảng mới của m011)
    for name, index_name in INDEXED.items():
        if name in existing and not _has_index(inspector, name):
            lines.append(("[xem trước] " if dry_run else "") + f"thêm chỉ mục {index_name} trên {name}")
            if not dry_run:
                with db.engine.begin() as conn:
                    conn.execute(text(f"CREATE INDEX {index_name} ON {name} (event_id, thu_tu)"))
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
                print("CHƯA ĐỦ: " + "; ".join(found) + ". Hãy chạy m011 (không kèm --check).")
                return 1
            print("OK: m011 đã chạy (đủ 4 bảng nội dung sự kiện, chỉ mục và khóa ngoại).")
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
