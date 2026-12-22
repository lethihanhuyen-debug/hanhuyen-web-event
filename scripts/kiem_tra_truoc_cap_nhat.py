"""Kiểm tra bảo mật TRƯỚC khi cập nhật server -- CHỈ ĐỌC, chỉ báo ĐẠT / KHÔNG ĐẠT, không in giá trị bí mật.

Chạy trên server (đọc .env cùng cách app đọc; biến môi trường đã đặt sẵn thì ưu tiên hơn .env). Có thể chạy khi server CHƯA git pull:
chép file này ra thư mục ngoài dự án (ví dụ C:\\tam\\kiemtra) rồi chỉ đường dẫn dự án bằng --thu-muc (mặc định: thư mục cha của thư mục chứa file):

    <dự án>\\.venv\\Scripts\\python kiem_tra_truoc_cap_nhat.py --thu-muc <dự án>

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


def project_dir(argv=None):
    """Thư mục dự án (chứa .env): --thu-muc <đường dẫn>, mặc định là thư mục cha của thư mục chứa file này."""
    import argparse

    parser = argparse.ArgumentParser(description="Kiểm tra bảo mật trước khi cập nhật (chỉ đọc).")
    parser.add_argument("--thu-muc", default=None, help="Thư mục dự án có file .env (mặc định: thư mục cha của scripts)")
    args = parser.parse_args(argv)
    return Path(args.thu_muc).resolve() if args.thu_muc else Path(__file__).resolve().parent.parent


def load_env(directory=None):
    try:
        from dotenv import load_dotenv
    except ImportError:
        return
    load_dotenv((Path(directory) if directory else Path(__file__).resolve().parent.parent) / ".env")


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


def main(argv=None):
    directory = project_dir(argv)
    if not (directory / ".env").is_file():
        print(f"[KHÔNG ĐẠT] Không thấy file .env trong {directory} (dùng --thu-muc <thư mục dự án>)")
        return 1
    load_env(directory)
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
