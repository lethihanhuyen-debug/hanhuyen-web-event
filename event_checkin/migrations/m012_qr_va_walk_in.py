"""Migration 012: mã QR khi đăng ký, email theo từng đăng ký, loại check-in (đăng ký trước / tại chỗ).

Chạy tại thư mục gốc của app (nơi có app.py), bằng python của venv, SAU m001..m011:

    python -m event_checkin.migrations.m012_qr_va_walk_in --dry-run   # chỉ xem sẽ làm gì
    python -m event_checkin.migrations.m012_qr_va_walk_in             # thực hiện
    python -m event_checkin.migrations.m012_qr_va_walk_in --check     # kiểm tra (mã thoát 0 + "OK" là đạt)

Thêm (không xóa/sửa dữ liệu cũ):
- registrations.qr_token      VARCHAR(64) ascii_bin NULL, UNIQUE  (collation PHÂN BIỆT hoa thường)
- registrations.email         VARCHAR(255) NULL  (email của riêng lượt đăng ký này)
- checkin_records.checkin_type VARCHAR(20) NOT NULL DEFAULT 'pre_registered'  ('pre_registered' | 'walk_in')
Điền bù: token cho đăng ký chưa có (không gửi email), email lấy từ users.email.

- Chạy lại nhiều lần vẫn an toàn: phần nào có rồi thì bỏ qua.
- PHẢI chạy trước khi khởi động lại app với code mới. Quên chạy thì mọi trang báo bảo trì (xem schema_status.py).
- Không import app.py (xem _standalone_app).
"""
import secrets
import sys

from sqlalchemy import inspect, text

TOKEN_COLLATION = "ascii_bin"
TOKEN_TYPE_MYSQL = f"VARCHAR(64) CHARACTER SET ascii COLLATE {TOKEN_COLLATION} NULL"
INDEX_NAME = "uq_registrations_qr_token"
INDEX_SQL = f"CREATE UNIQUE INDEX {INDEX_NAME} ON registrations (qr_token)"

# (bảng, cột, câu ALTER cho MySQL/MariaDB, câu ALTER cho SQLite)
COLUMNS = (
    ("registrations", "qr_token", f"ALTER TABLE registrations ADD COLUMN qr_token {TOKEN_TYPE_MYSQL}",
     "ALTER TABLE registrations ADD COLUMN qr_token VARCHAR(64) NULL"),
    ("registrations", "email", "ALTER TABLE registrations ADD COLUMN email VARCHAR(255) NULL", None),
    ("checkin_records", "checkin_type",
     "ALTER TABLE checkin_records ADD COLUMN checkin_type VARCHAR(20) NOT NULL DEFAULT 'pre_registered'", None),
)


def _db():
    from event_checkin.models import db

    return db


def _is_mysql():
    return _db().engine.dialect.name in ("mysql", "mariadb")


def _columns(table):
    return {item["name"] for item in inspect(_db().engine).get_columns(table)}


def _has_index():
    return any(item["name"] == INDEX_NAME for item in inspect(_db().engine).get_indexes("registrations"))


def _token_collation():
    with _db().engine.connect() as connection:
        return connection.execute(text(
            "SELECT COLLATION_NAME FROM information_schema.COLUMNS WHERE TABLE_SCHEMA = DATABASE() "
            "AND TABLE_NAME = 'registrations' AND COLUMN_NAME = 'qr_token'"
        )).scalar()


def schema_problems():
    """Phần cấu trúc còn thiếu (rỗng = đạt). app.py gọi lúc khởi động (xem schema_status.py)."""
    result = [f"thiếu cột {table}.{name}" for table, name, *_rest in COLUMNS if name not in _columns(table)]
    if result:
        return result
    if _is_mysql() and _token_collation() != TOKEN_COLLATION:
        result.append(f"cột registrations.qr_token chưa dùng collation {TOKEN_COLLATION}")
    if not _has_index():
        result.append(f"thiếu chỉ mục {INDEX_NAME}")
    return result


def _count(sql):
    with _db().engine.connect() as connection:
        return connection.execute(text(sql)).scalar() or 0


def _missing_data():
    """(số đăng ký chưa có token, số đăng ký chưa có email mà users.email có giá trị)."""
    columns = _columns("registrations")
    tokens = _count("SELECT COUNT(*) FROM registrations" + (" WHERE qr_token IS NULL" if "qr_token" in columns else ""))
    emails = _count(
        "SELECT COUNT(*) FROM registrations r JOIN users u ON u.ma_cbsv = r.ma_cbsv "
        "WHERE u.email IS NOT NULL AND u.email <> ''" + (" AND r.email IS NULL" if "email" in columns else "")
    )
    return tokens, emails


def problems():
    found = schema_problems()
    if not found:
        tokens, _emails = _missing_data()
        if tokens:
            found.append(f"{tokens} đăng ký chưa có mã QR")
    return found


def migrate(dry_run=False):
    db = _db()
    lines = []
    prefix = "[xem trước] " if dry_run else ""
    is_mysql = _is_mysql()
    for table, column, mysql_sql, sqlite_sql in COLUMNS:
        if column in _columns(table):
            continue
        lines.append(f"{prefix}thêm cột {table}.{column}")
        if not dry_run:
            with db.engine.begin() as connection:
                connection.execute(text(mysql_sql if (is_mysql or not sqlite_sql) else sqlite_sql))
    if is_mysql and "qr_token" in _columns("registrations") and _token_collation() != TOKEN_COLLATION:
        lines.append(f"{prefix}đổi collation của registrations.qr_token sang {TOKEN_COLLATION}")
        if not dry_run:
            with db.engine.begin() as connection:
                connection.execute(text(f"ALTER TABLE registrations MODIFY qr_token {TOKEN_TYPE_MYSQL}"))

    tokens, emails = _missing_data()
    if tokens:
        lines.append(f"{prefix}sinh mã QR cho {tokens} đăng ký (không gửi email)")
    if emails:
        lines.append(f"{prefix}điền email từ users cho {emails} đăng ký")
    if not dry_run and (tokens or emails):
        with db.engine.begin() as connection:
            ids = [row[0] for row in connection.execute(text("SELECT id FROM registrations WHERE qr_token IS NULL"))]
            for registration_id in ids:
                connection.execute(text("UPDATE registrations SET qr_token = :token WHERE id = :id"),
                                   {"token": secrets.token_urlsafe(24), "id": registration_id})
            connection.execute(text(
                "UPDATE registrations SET email = (SELECT NULLIF(u.email, '') FROM users u "
                "WHERE u.ma_cbsv = registrations.ma_cbsv) WHERE email IS NULL"
            ))

    if not _has_index():
        lines.append(f"{prefix}tạo chỉ mục duy nhất {INDEX_NAME}")
        if not dry_run:
            with db.engine.begin() as connection:
                connection.execute(text(INDEX_SQL))
    return lines


def _standalone_app():
    """Ứng dụng Flask tối thiểu (chỉ cấu hình + db). KHÔNG import app.py."""
    from flask import Flask

    from config import Config

    app = Flask(__name__)
    app.config.from_object(Config)
    _db().init_app(app)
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
                print("CHƯA ĐỦ: " + "; ".join(found) + ". Hãy chạy m012 (không kèm --check).")
                return 1
            print("OK: m012 đã chạy (mã QR, email đăng ký, loại check-in).")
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
