"""Kiểm tra bảo mật TRƯỚC khi cập nhật server -- CHỈ ĐỌC, chỉ báo ĐẠT / KHÔNG ĐẠT, không in giá trị bí mật.

Chạy trên server, trong thư mục dự án (đọc .env cùng cách app đọc; biến môi trường đã đặt sẵn thì ưu tiên hơn .env):

    .venv\\Scripts\\python scripts\\kiem_tra_truoc_cap_nhat.py

Kiểm tra:
  1. APP_ENV có phải production không.
  2. SECRET_KEY có đạt không (không trống, không phải "dev-secret-key").
  3. Có ít nhất một super_admin đang hoạt động không.
  4. Có tài khoản quản trị nào vẫn dùng mật khẩu "admin123" không.

Chỉ chạy lệnh SELECT trên bảng admins (phiên đặt READ ONLY); không ghi gì, không đụng bảng nào khác, không import app
(nên không tự tạo bảng/tài khoản). Mã thoát: 0 = đạt cả 4, 1 = có mục không đạt hoặc không kiểm tra được.
Script độc lập (chỉ cần python-dotenv, PyMySQL, Werkzeug đã có trong venv) nên có thể chép riêng file này lên server.
"""
import os
import sys
from pathlib import Path

DEV_SECRET_KEY = "dev-secret-key"
DEFAULT_ADMIN_PASSWORD = "admin123"


def secret_key_ok(value):
    value = (value or "").strip()
    return bool(value) and value != DEV_SECRET_KEY


def report(ok, text):
    print(("[ĐẠT]       " if ok else "[KHÔNG ĐẠT] ") + text)
    return ok


def load_env():
    try:
        from dotenv import load_dotenv
    except ImportError:
        return
    load_dotenv(Path(__file__).resolve().parent.parent / ".env")


def read_admins():
    """Trả về [(username, role, is_active, password_hash)] bằng đúng một câu SELECT, phiên chỉ đọc."""
    import pymysql

    connection = pymysql.connect(
        host=os.getenv("MYSQL_HOST", "127.0.0.1"), port=int(os.getenv("MYSQL_PORT", "3306")),
        user=os.getenv("MYSQL_USER", "root"), password=os.getenv("MYSQL_PASSWORD", ""),
        database=os.getenv("MYSQL_DATABASE", "checkin_event"), charset="utf8mb4", connect_timeout=10)
    try:
        with connection.cursor() as cursor:
            cursor.execute("SET SESSION TRANSACTION READ ONLY")
            cursor.execute("SELECT username, role, is_active, password_hash FROM admins")
            return list(cursor.fetchall())
    finally:
        connection.close()


def uses_default_password(password_hash):
    from werkzeug.security import check_password_hash

    try:
        return bool(check_password_hash(password_hash or "", DEFAULT_ADMIN_PASSWORD))
    except Exception:  # noqa: BLE001  (hash lạ như "not-used" -> không phải mật khẩu admin123)
        return False


def main():
    load_env()
    results = []
    app_env = os.getenv("APP_ENV", "development")
    results.append(report(app_env == "production", "APP_ENV là production" if app_env == "production"
                          else "APP_ENV không phải production (các chốt chặn bảo mật chỉ có tác dụng khi APP_ENV=production)"))
    ok = secret_key_ok(os.getenv("SECRET_KEY"))
    results.append(report(ok, "SECRET_KEY đạt (không trống, không phải giá trị mặc định)" if ok
                          else "SECRET_KEY trống hoặc đang là giá trị mặc định dev-secret-key (app mới sẽ từ chối khởi động)"))
    try:
        admins = read_admins()
    except Exception as error:  # noqa: BLE001
        results.append(report(False, f"Không đọc được bảng admins ({error.__class__.__name__}); kiểm tra MYSQL_* trong .env"))
        results.append(report(False, "Chưa kiểm tra được mật khẩu admin123 (do không đọc được bảng admins)"))
    else:
        active_supers = [row for row in admins if row[1] == "super_admin" and row[2]]
        results.append(report(bool(active_supers), f"Có {len(active_supers)} super_admin đang hoạt động" if active_supers
                              else "KHÔNG có super_admin nào đang hoạt động (app mới sẽ đòi ADMIN_DEFAULT_PASSWORD mạnh khi khởi động)"))
        weak = [row for row in admins if uses_default_password(row[3])]
        weak_active = [row for row in weak if row[2]]
        if weak:
            names = ", ".join(row[0] for row in weak)
            results.append(report(False, f"Có {len(weak)} tài khoản quản trị dùng mật khẩu admin123 "
                                         f"({len(weak_active)} đang hoạt động): {names}. Hãy đổi mật khẩu ngay."))
        else:
            results.append(report(True, "Không có tài khoản quản trị nào dùng mật khẩu admin123"))
    print()
    if all(results):
        print("KẾT QUẢ: ĐẠT cả 4 mục.")
        return 0
    print(f"KẾT QUẢ: KHÔNG ĐẠT ({results.count(False)}/4 mục). Xử lý xong rồi mới cập nhật.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
