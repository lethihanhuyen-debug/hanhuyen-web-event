"""Kiểm tra cấu hình bảo mật khi khởi động ở môi trường chạy thật (APP_ENV=production).

Hai hàm trả về câu báo lỗi tiếng Việt (hoặc None nếu đạt). Câu báo lỗi KHÔNG chứa giá trị của SECRET_KEY hay mật khẩu,
để lỡ lọt vào log cũng không lộ bí mật. Môi trường dev/test không gọi các hàm này.
"""

DEV_SECRET_KEY = "dev-secret-key"
DEFAULT_ADMIN_PASSWORD = "admin123"
MIN_ADMIN_PASSWORD_LENGTH = 12


def secret_key_problem(value):
    value = (value or "").strip()
    if not value:
        return "SECRET_KEY đang trống. Đặt SECRET_KEY ngẫu nhiên (tối thiểu 32 ký tự) trong .env rồi khởi động lại."
    if value == DEV_SECRET_KEY:
        return "SECRET_KEY đang là giá trị mặc định của máy dev. Đặt SECRET_KEY ngẫu nhiên (tối thiểu 32 ký tự) trong .env rồi khởi động lại."
    return None


def admin_password_problem(value):
    value = (value or "").strip()
    if not value:
        return "Chưa có tài khoản super_admin nào đang hoạt động và ADMIN_DEFAULT_PASSWORD đang trống. Đặt ADMIN_DEFAULT_PASSWORD trong .env."
    if value.lower() == DEFAULT_ADMIN_PASSWORD:
        return "Chưa có tài khoản super_admin nào đang hoạt động và ADMIN_DEFAULT_PASSWORD là mật khẩu mặc định dễ đoán. Đặt mật khẩu khác trong .env."
    if len(value) < MIN_ADMIN_PASSWORD_LENGTH:
        return (f"Chưa có tài khoản super_admin nào đang hoạt động và ADMIN_DEFAULT_PASSWORD ngắn hơn "
                f"{MIN_ADMIN_PASSWORD_LENGTH} ký tự. Đặt mật khẩu dài hơn trong .env.")
    return None
