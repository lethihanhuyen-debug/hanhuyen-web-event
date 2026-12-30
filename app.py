import logging
from logging.handlers import RotatingFileHandler

from flask import Flask, abort, jsonify, request
from sqlalchemy import inspect, text
from werkzeug.exceptions import RequestEntityTooLarge
from werkzeug.middleware.proxy_fix import ProxyFix
from werkzeug.security import generate_password_hash

from config import Config
from event_checkin.access import init_access
from event_checkin.controllers.account_controller import account_bp
from event_checkin.controllers.admin_controller import admin_bp
from event_checkin.controllers.certificate_controller import certificate_bp
from event_checkin.controllers.checkin_controller import checkin_bp
from event_checkin.controllers.effect_controller import effect_bp
from event_checkin.controllers.event_content_controller import event_content_bp
from event_checkin.controllers.home_banner_controller import home_banner_bp
from event_checkin.controllers.kpi_controller import kpi_bp
from event_checkin.controllers.lucky_draw_controller import lucky_bp
from event_checkin.controllers.my_controller import my_bp
from event_checkin.controllers.password_controller import password_bp
from event_checkin.controllers.public_api_controller import public_api_bp
from event_checkin.controllers.register_controller import register_bp
from event_checkin.controllers.report_controller import report_bp
from event_checkin.controllers.staff_controller import staff_bp
from event_checkin.extensions import mail
from event_checkin.models import db
from event_checkin.models.admin import Admin
from event_checkin.models.event import Event
from event_checkin.startup_checks import admin_password_problem, secret_key_problem
from event_checkin.schema_status import init_schema_status, record_pending_migrations
from event_checkin.utils.csrf import csrf_token
from event_checkin.utils.event_image import init_event_images


LOOPBACK_ADDRESSES = {"127.0.0.1", "::1", "::ffff:127.0.0.1"}


class TrustedLocalProxyFix:
    """ProxyFix (x_for=1, x_proto=1, x_host=1) chỉ áp dụng khi kết nối đến từ loopback, tức IIS trên cùng máy."""

    def __init__(self, wsgi_app):
        self.direct = wsgi_app
        self.proxied = ProxyFix(wsgi_app, x_for=1, x_proto=1, x_host=1)

    def __call__(self, environ, start_response):
        if environ.get("REMOTE_ADDR") in LOOPBACK_ADDRESSES:
            return self.proxied(environ, start_response)
        return self.direct(environ, start_response)


def _indexed_columns(inspector, table_name):
    columns = set()
    for index in inspector.get_indexes(table_name):
        columns.update(index["column_names"])
    return columns


def ensure_schema_upgrades():
    """Additive, idempotent column/index fixes only (safe to run on every
    startup). Larger structural changes (new tables, data migrations) ship as
    explicit scripts under event_checkin/migrations/ and must be run by hand
    per DEPLOYMENT.md -- they are NOT run automatically here."""
    inspector = inspect(db.engine)
    if "events" not in inspector.get_table_names():
        return
    event_columns = {column["name"] for column in inspector.get_columns("events")}
    with db.engine.begin() as connection:
        if "certificate_enabled" not in event_columns:
            connection.execute(text("ALTER TABLE events ADD COLUMN certificate_enabled BOOLEAN NOT NULL DEFAULT TRUE"))
        if "certificate_template" not in event_columns:
            connection.execute(text("ALTER TABLE events ADD COLUMN certificate_template VARCHAR(255)"))
        if "certificate_layout" not in event_columns:
            connection.execute(text("ALTER TABLE events ADD COLUMN certificate_layout TEXT"))
        if "co_so" not in event_columns:
            connection.execute(text("ALTER TABLE events ADD COLUMN co_so VARCHAR(50)"))
        if "so_luong_toi_da" not in event_columns:
            connection.execute(text("ALTER TABLE events ADD COLUMN so_luong_toi_da INT"))
        if "certificate_seq" not in event_columns:
            # Bộ đếm số thứ tự mã chứng chỉ của sự kiện (chỉ tăng, không dùng lại mã đã cấp) -- xem service._next_certificate_code
            connection.execute(text("ALTER TABLE events ADD COLUMN certificate_seq INT NOT NULL DEFAULT 0"))

        if "don_vi" in inspector.get_table_names() and "is_active" not in _indexed_columns(inspector, "don_vi"):
            connection.execute(text("CREATE INDEX ix_don_vi_is_active ON don_vi (is_active)"))
        if "email_logs" in inspector.get_table_names():
            email_log_indexes = {index["name"] for index in inspector.get_indexes("email_logs")}
            if "ix_email_logs_lookup" not in email_log_indexes:
                connection.execute(
                    text("CREATE INDEX ix_email_logs_lookup ON email_logs (ma_cbsv, event_id, email_type, sent_at)")
                )


def ensure_default_records():
    from datetime import datetime, timedelta

    from flask import current_app

    production = current_app.config["IS_PRODUCTION"]
    admin_username = Config.ADMIN_DEFAULT_USERNAME
    admin_password = Config.ADMIN_DEFAULT_PASSWORD
    admin = Admin.query.filter_by(username=admin_username).first()

    if production and Admin.query.filter_by(role="super_admin", is_active=True).first():
        # Đã có super_admin đang hoạt động: không tự tạo lại tài khoản mặc định, không cần ADMIN_DEFAULT_PASSWORD.
        pass
    else:
        if production:
            problem = admin_password_problem(admin_password)
            if problem:
                raise RuntimeError("Từ chối khởi động (APP_ENV=production): " + problem)
        if not admin:
            admin = Admin(
                username=admin_username,
                password_hash=generate_password_hash(admin_password),
                role="super_admin",
                is_active=True,
                created_at=datetime.utcnow(),
            )
            db.session.add(admin)
            db.session.flush()
        elif admin.password_hash == "not-used":
            admin.password_hash = generate_password_hash(admin_password)

    if production:
        # Chạy thật: không tạo sự kiện mẫu (sẽ lẫn vào số liệu báo cáo)
        db.session.commit()
        return

    if not Event.query.first():
        now = datetime.utcnow()
        db.session.add(
            Event(
                ten_su_kien="Su kien mac dinh",
                mo_ta="Su kien mac dinh cho luong dang ky va check-in hien tai.",
                dia_diem="USSH",
                ngay_bat_dau=now,
                ngay_ket_thuc=now + timedelta(hours=4),
                thang=now.month,
                nam=now.year,
                thoi_gian_mo_dang_ky=now - timedelta(days=30),
                thoi_gian_dong_dang_ky=now + timedelta(days=30),
                trang_thai="ongoing",
                created_by=admin.id,
                created_at=now,
            )
        )

    db.session.commit()


def _configure_logging(app):
    if not app.config["IS_PRODUCTION"]:
        return
    log_dir = app.config["BASE_DIR"] / "logs"
    log_dir.mkdir(exist_ok=True)
    handler = RotatingFileHandler(log_dir / "app.log", maxBytes=5 * 1024 * 1024, backupCount=5, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s [%(name)s] %(message)s"))
    handler.setLevel(logging.INFO)
    # Attach to the root logger (not just app.logger/werkzeug) so module-level
    # loggers elsewhere in the codebase -- e.g. event_checkin.utils.email_service's
    # logging.getLogger(__name__) -- propagate into this file too instead of
    # going nowhere.
    root_logger = logging.getLogger()
    root_logger.addHandler(handler)
    root_logger.setLevel(logging.INFO)


def _log_report_migration(app):
    """m010 (module Báo cáo thống kê) thiếu thì CHỈ module đó bảo trì -- nên không đưa vào schema_status.CHECKS (sẽ hiện
    banner đỏ và chặn cả hệ thống); ở đây chỉ ghi log để người vận hành biết."""
    from event_checkin.migrations import m010_bao_cao_thong_ke

    try:
        found = m010_bao_cao_thong_ke.schema_problems()
    except Exception as error:  # noqa: BLE001
        found = [f"không kiểm tra được ({error.__class__.__name__})"]
    if found:
        app.logger.error("Chưa chạy migration m010 (module Báo cáo thống kê tạm bảo trì), xem DEPLOYMENT.md (%s).", "; ".join(found))


def create_app():
    app = Flask(
        __name__,
        template_folder="event_checkin/views",
        static_folder="event_checkin/static",
        static_url_path="/static",
    )
    app.config.from_object(Config)

    if app.config["IS_PRODUCTION"]:
        problem = secret_key_problem(app.config.get("SECRET_KEY"))
        if problem:
            raise RuntimeError("Từ chối khởi động (APP_ENV=production): " + problem)
        # IIS terminates TLS and forwards to waitress over plain HTTP on
        # localhost -- restore the original scheme/host/client IP from the
        # X-Forwarded-* headers IIS's ARR reverse proxy sets, one hop deep.
        # Chỉ tin các header này khi request đến từ chính máy này (IIS cùng máy): ai gọi thẳng vào waitress từ máy
        # khác (nếu lỡ mở port 8000) cũng không giả được IP bằng X-Forwarded-For.
        app.wsgi_app = TrustedLocalProxyFix(app.wsgi_app)

    @app.before_request
    def block_legacy_certificate_files():
        # Chứng chỉ cũ từng nằm trong static/certificates/generated (ai đoán tên file là tải được). File mới đã
        # chuyển ra ngoài static; chặn hẳn đường dẫn cũ phòng khi thư mục cũ còn sót file.
        if request.path.startswith("/static/certificates/generated/"):
            abort(404)

    _configure_logging(app)

    db.init_app(app)
    mail.init_app(app)

    @app.after_request
    def add_no_cache_headers(response):
        # Templates and APIs are served same-origin (no separate cross-origin
        # frontend is deployed), so no CORS headers are needed here. Only
        # keep admin pages from being cached by the browser/back button.
        if request.path.startswith(("/admin", "/staff")):
            response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
            response.headers["Pragma"] = "no-cache"
            response.headers["Expires"] = "0"
        return response

    @app.errorhandler(RequestEntityTooLarge)
    def upload_too_large(_error):
        # MAX_CONTENT_LENGTH (config.py) áp cho mọi chỗ tải file lên; mặc định Flask trả trang 413 tiếng Anh trống trơn
        message = f"File quá lớn. Mỗi lần tải lên tối đa {app.config['MAX_UPLOAD_MB']}MB, vui lòng chọn file nhỏ hơn."
        if request.path.startswith("/api/") or request.method not in ("GET", "HEAD"):
            return jsonify({"success": False, "code": "file_too_large", "message": message}), 413
        return message, 413

    init_event_images(app)

    # Thiếu migration (m006/m007) -> trang bảo trì + banner thay cho lỗi 500; phải đăng ký TRƯỚC init_access
    init_schema_status(app)

    # Kiểm tra quyền cho MỌI route (route chưa khai báo @access thì bị từ chối) -- xem event_checkin/access.py
    app.add_template_global(csrf_token, "csrf_token")   # chỉ trang admin cần mã mới gọi (không tạo cookie cho khách)
    init_access(app)

    app.register_blueprint(register_bp)
    app.register_blueprint(public_api_bp)
    app.register_blueprint(checkin_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(certificate_bp)
    app.register_blueprint(lucky_bp)
    app.register_blueprint(staff_bp)
    app.register_blueprint(password_bp)
    app.register_blueprint(kpi_bp)
    app.register_blueprint(account_bp)
    app.register_blueprint(report_bp)
    app.register_blueprint(effect_bp)
    app.register_blueprint(event_content_bp)
    app.register_blueprint(home_banner_bp)
    app.register_blueprint(my_bp)

    @app.context_processor
    def footer_context():
        """Năm ở chân trang tự cập nhật theo giờ Việt Nam; liên kết Facebook lấy từ cấu hình (trống thì ẩn dòng đó)."""
        from event_checkin.utils.timezone import now_vn_naive
        return {"footer_year": now_vn_naive().year, "footer_facebook_url": (app.config.get("CILM_FACEBOOK_URL") or "").strip()}

    with app.app_context():
        db.create_all()
        ensure_schema_upgrades()
        pending = record_pending_migrations(app)
        _log_report_migration(app)
        if "m006" in pending:
            # ensure_default_records đọc bảng admins (cần các cột của m006) -> bỏ qua để app vẫn khởi động được
            app.logger.error("Bỏ qua tạo tài khoản/sự kiện mặc định vì chưa chạy m006.")
        else:
            ensure_default_records()

    return app


app = create_app()


if __name__ == "__main__":
    app.run(debug=True)
