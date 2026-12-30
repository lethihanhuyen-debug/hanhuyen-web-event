import os
from datetime import timedelta
from pathlib import Path
from urllib.parse import quote_plus

from dotenv import load_dotenv


load_dotenv()


class Config:
    APP_ENV = os.getenv("APP_ENV", "development")
    IS_PRODUCTION = APP_ENV == "production"

    SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret-key")
    BASE_DIR = Path(__file__).resolve().parent
    MYSQL_USER = os.getenv("MYSQL_USER", "root")
    MYSQL_PASSWORD = os.getenv("MYSQL_PASSWORD", "")
    MYSQL_HOST = os.getenv("MYSQL_HOST", "127.0.0.1")
    MYSQL_PORT = os.getenv("MYSQL_PORT", "3306")
    MYSQL_DATABASE = os.getenv("MYSQL_DATABASE", "checkin_event")
    # Username/password are percent-encoded before going into the URI -- special
    # characters like @, :, or / in a real password (e.g. "Admin@libtestDB123")
    # would otherwise be misread as URI delimiters (e.g. the "@" splitting into
    # a bogus extra host segment) and connect to the wrong place or fail outright.
    SQLALCHEMY_DATABASE_URI = (
        f"mysql+pymysql://{quote_plus(MYSQL_USER)}:{quote_plus(MYSQL_PASSWORD)}"
        f"@{MYSQL_HOST}:{MYSQL_PORT}/{MYSQL_DATABASE}?charset=utf8mb4"
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {
        "pool_pre_ping": True,
        "pool_recycle": 280,
        "pool_size": int(os.getenv("DB_POOL_SIZE", "10")),
        "max_overflow": int(os.getenv("DB_MAX_OVERFLOW", "20")),
    }

    # Behind the IIS reverse proxy in production, requests arrive over HTTPS but
    # are forwarded to waitress over plain HTTP -- ProxyFix (see app.py) restores
    # the original scheme/host from X-Forwarded-* headers so these settings are
    # evaluated correctly instead of always looking like an insecure HTTP request.
    SESSION_COOKIE_SECURE = IS_PRODUCTION
    PREFERRED_URL_SCHEME = "https" if IS_PRODUCTION else "http"
    MAIL_SERVER = os.getenv("MAIL_SERVER", "smtp.gmail.com")
    MAIL_PORT = int(os.getenv("MAIL_PORT", "587"))
    MAIL_USERNAME = os.getenv("MAIL_USERNAME", "")
    # Gmail app passwords are sometimes copied with spaces (e.g. xxxx xxxx xxxx xxxx)
    MAIL_PASSWORD = (os.getenv("MAIL_PASSWORD", "") or "").replace(" ", "")
    MAIL_USE_TLS = os.getenv("MAIL_USE_TLS", "true").lower() in {"1", "true", "yes", "on"}
    MAIL_USE_SSL = os.getenv("MAIL_USE_SSL", "false").lower() in {"1", "true", "yes", "on"}
    MAIL_SENDER = os.getenv("MAIL_SENDER", MAIL_USERNAME)
    MAIL_DEFAULT_SENDER = os.getenv("MAIL_DEFAULT_SENDER", MAIL_SENDER)
    ADMIN_DEFAULT_USERNAME = os.getenv("ADMIN_DEFAULT_USERNAME", "admin")
    ADMIN_DEFAULT_PASSWORD = os.getenv("ADMIN_DEFAULT_PASSWORD", "admin123")
    REMEMBER_LOGIN_DAYS = int(os.getenv("REMEMBER_LOGIN_DAYS", "30"))
    # Số giờ SAU giờ kết thúc sự kiện mà staff vẫn check-in được (quá mốc này chỉ admin thêm tay). Server kiểm tra
    # theo đúng mốc này và giao diện (nút Check-in, dòng nhắc) cũng dùng cùng mốc -- xem Event.checkin_state.
    CHECKIN_GRACE_HOURS = float(os.getenv("CHECKIN_GRACE_HOURS", "5"))
    # Nơi lưu file chứng chỉ đã tạo: NGOÀI thư mục static (không ai mở thẳng qua URL được), chỉ phục vụ qua route
    # có kiểm tra token/quyền. Mặc định instance/certificates (đã có trong .gitignore). Nhớ đưa thư mục này vào backup.
    CERTIFICATE_STORAGE_DIR = Path(os.getenv("CERTIFICATE_STORAGE_DIR") or (BASE_DIR / "instance" / "certificates"))
    # Số request tối đa mỗi phút cho MỖI IP vào các route chứng chỉ công khai (tải/xem/xác minh). Để cao vì cả
    # trường thường dùng chung 1 IP công cộng (Wi-Fi trường). Quá mức -> 429.
    CERT_PUBLIC_RATE_LIMIT = int(os.getenv("CERT_PUBLIC_RATE_LIMIT", "120"))
    # Số lần gửi form đăng ký tối đa mỗi phút cho MỖI IP (/register và /api/register, tính cả lần bị từ chối). Để 30
    # vì sinh viên dùng chung Wi-Fi trường (chung 1 IP công cộng). Quá mức -> 429 "Bạn thao tác quá nhanh...".
    REGISTER_RATE_LIMIT = int(os.getenv("REGISTER_RATE_LIMIT", "30"))
    # API KPI chỉ đọc (/api/kpi/tong-quan): khóa do super_admin tạo ở trang /admin/api-key (lưu băm trong DB).
    KPI_API_RATE_LIMIT = int(os.getenv("KPI_API_RATE_LIMIT", "60"))
    # API công khai "sự kiện gần nhất" + widget nhúng (/api/public/events...). EVENT_SITE_URL = tên miền trang event, KHÔNG có
    # "/" cuối (vd. https://TEN-MIEN-EVENT); dùng để dựng link trang sự kiện và ảnh trong JSON. Bỏ trống thì dùng địa chỉ đang
    # được gọi. Rate limit: mỗi IP mỗi phút, để cao vì cả trường dùng chung 1 IP và mỗi lượt xem trang nhúng gọi 2 request.
    EVENT_SITE_URL = (os.getenv("EVENT_SITE_URL") or "").strip().rstrip("/")
    PUBLIC_API_RATE_LIMIT = int(os.getenv("PUBLIC_API_RATE_LIMIT", "300"))
    # Chống CSRF cho route tạo/sửa sự kiện và bộ câu hỏi chung (xem utils/csrf.py). Chỉ tắt trong test.
    CSRF_ENABLED = True
    # Ảnh (banner) sự kiện: IIS/Flask phục vụ qua /static/events/... nên trên server PHẢI để mặc định. Biến môi trường
    # chỉ dùng khi chạy thử m008 trên một bản sao thư mục ảnh.
    EVENT_IMAGE_DIR = Path(os.getenv("EVENT_IMAGE_DIR") or (BASE_DIR / "event_checkin" / "static" / "events"))
    # Bản gốc của ảnh trước khi m008 thu nhỏ/xóa (giữ nguyên tên và đường dẫn, vd. events/event_1_image.png)
    EVENT_IMAGE_BACKUP_DIR = Path(os.getenv("EVENT_IMAGE_BACKUP_DIR") or (BASE_DIR / "instance" / "event_images_goc"))
    # Dung lượng tối đa của MỘT request (mọi chỗ tải file lên: ảnh sự kiện, mẫu chứng chỉ, font, Excel, ảnh nền quay
    # số). Quá mức -> 413 kèm thông báo tiếng Việt (app.py). IIS mặc định cho tới 30MB nên không cần chỉnh IIS.
    MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "15"))
    MAX_CONTENT_LENGTH = MAX_UPLOAD_MB * 1024 * 1024
    # Chống đăng nhập tự động/brute-force ở /api/admin/login. LOGIN_RATE_LIMIT: số request tối đa/phút MỖI IP
    # (chặn spam thô, đếm trong bộ nhớ, mất khi restart). LOGIN_FAIL_LIMIT lần sai trong LOGIN_FAIL_WINDOW_MINUTES
    # phút (theo TÀI KHOẢN hoặc theo IP, lấy số lớn hơn; đếm bằng nhật ký hoạt động nên không mất khi restart).
    LOGIN_RATE_LIMIT = int(os.getenv("LOGIN_RATE_LIMIT", "20"))
    LOGIN_FAIL_LIMIT = int(os.getenv("LOGIN_FAIL_LIMIT", "5"))
    LOGIN_FAIL_WINDOW_MINUTES = int(os.getenv("LOGIN_FAIL_WINDOW_MINUTES", "15"))
    # Google reCAPTCHA v2 ("Tôi không phải robot") ở trang đăng nhập admin. Để trống (mặc định) -> không hiện
    # widget, không xác thực gì thêm (đăng nhập vẫn hoạt động bình thường khi chưa có key thật). Điền cả 2 biến
    # môi trường này để bật: lấy ở https://www.google.com/recaptcha/admin (chọn reCAPTCHA v2 "Hộp kiểm").
    RECAPTCHA_SITE_KEY = os.getenv("RECAPTCHA_SITE_KEY", "")
    RECAPTCHA_SECRET_KEY = os.getenv("RECAPTCHA_SECRET_KEY", "")
    # Liên kết Facebook của CILM ở chân trang (mặc định là trang chính thức; đặt biến môi trường thành chuỗi rỗng thì ẩn dòng "Kết nối cùng CILM").
    CILM_FACEBOOK_URL = os.getenv("CILM_FACEBOOK_URL", "https://www.facebook.com/hcmussh.cilm")
    # "Sự kiện của tôi": đăng nhập Google của trường. OAuth Client ID loại "Web application"; bỏ trống thì ẩn tính năng.
    GOOGLE_CLIENT_ID = (os.getenv("GOOGLE_CLIENT_ID") or "").strip()
    MY_LOGIN_RATE_LIMIT = int(os.getenv("MY_LOGIN_RATE_LIMIT", "30"))
    PERMANENT_SESSION_LIFETIME = timedelta(days=REMEMBER_LOGIN_DAYS)
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
