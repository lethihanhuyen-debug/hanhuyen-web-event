"""Chạy file kiem_tra_migration.sql (chỉ SELECT) và in kết quả -- thay cho lệnh `mysql ... < file.sql`.

Lý do: PowerShell không hỗ trợ toán tử `<` để đưa file vào lệnh, và gõ `-p<mật khẩu>` làm lộ mật khẩu. Script này đọc
thông tin kết nối từ file .env của dự án (MYSQL_HOST/PORT/USER/PASSWORD/DATABASE), không in mật khẩu, không nhận mật khẩu qua
tham số dòng lệnh. Phiên làm việc đặt READ ONLY và chỉ chấp nhận câu lệnh bắt đầu bằng SELECT.

Chạy được khi server CHƯA git pull: chép 2 file kiem_tra_migration.py và kiem_tra_migration.sql vào CÙNG một thư mục
ngoài dự án (ví dụ C:\\tam\\kiemtra), rồi:

    <dự án>\\.venv\\Scripts\\python C:\\tam\\kiemtra\\kiem_tra_migration.py --thu-muc <dự án>

Tùy chọn: --thu-muc <thư mục dự án có .env> (mặc định: thư mục cha của thư mục chứa file),
          --sql <đường dẫn file .sql> (mặc định: kiem_tra_migration.sql cạnh file này).
Mã thoát: 0 = mọi dòng DAT; 1 = có dòng CHUA hoặc không kiểm tra được.
"""
import argparse
import os
import re
import sys
from pathlib import Path


def split_statements(text):
    """Bỏ dòng chú thích `--`, tách theo dấu `;`. Trả về danh sách câu lệnh không rỗng."""
    lines = [line for line in text.splitlines() if not line.lstrip().startswith("--")]
    return [part.strip() for part in "\n".join(lines).split(";") if part.strip()]


def check_read_only(statements):
    """Chỉ chấp nhận SELECT; trả về chuỗi lỗi hoặc None."""
    if not statements:
        return "File SQL không có câu lệnh nào"
    for statement in statements:
        if not re.match(r"(?is)^\(?\s*select\b", statement):
            return "File SQL có câu lệnh không phải SELECT; từ chối chạy"
    return None


def run(statements):
    import pymysql

    connection = pymysql.connect(
        host=os.getenv("MYSQL_HOST", "127.0.0.1"), port=int(os.getenv("MYSQL_PORT", "3306")),
        user=os.getenv("MYSQL_USER", "root"), password=os.getenv("MYSQL_PASSWORD", ""),
        database=os.getenv("MYSQL_DATABASE", "checkin_event"), charset="utf8mb4", connect_timeout=10)
    try:
        with connection.cursor() as cursor:
            cursor.execute("SET SESSION TRANSACTION READ ONLY")
            rows = []
            for statement in statements:
                cursor.execute(statement)
                rows.extend(cursor.fetchall())
            return rows
    finally:
        connection.close()


def print_rows(rows):
    width = max([len(str(row[1])) for row in rows] + [10])
    for migration, item, result in rows:
        print(f"{result:<5} {migration}  {str(item):<{width}}")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Chạy kiem_tra_migration.sql (chỉ đọc) và in DAT/CHUA.")
    parser.add_argument("--thu-muc", default=None, help="Thư mục dự án có .env (mặc định: thư mục cha của file này)")
    parser.add_argument("--sql", default=None, help="Đường dẫn file .sql (mặc định: kiem_tra_migration.sql cạnh file này)")
    args = parser.parse_args(argv)
    here = Path(__file__).resolve().parent
    directory = Path(args.thu_muc).resolve() if args.thu_muc else here.parent
    sql_path = Path(args.sql).resolve() if args.sql else here / "kiem_tra_migration.sql"
    if not sql_path.is_file():
        print(f"Không thấy file SQL: {sql_path}")
        return 1
    if not (directory / ".env").is_file():
        print(f"Không thấy file .env trong {directory} (dùng --thu-muc <thư mục dự án>)")
        return 1
    try:
        from dotenv import load_dotenv
        load_dotenv(directory / ".env")
    except ImportError:
        pass
    statements = split_statements(sql_path.read_text(encoding="utf-8"))
    problem = check_read_only(statements)
    if problem:
        print(problem)
        return 1
    try:
        rows = run(statements)
    except Exception as error:  # noqa: BLE001
        code = error.args[0] if getattr(error, "args", None) and isinstance(error.args[0], int) else None
        if code in (1054, 1146):  # cột/bảng không tồn tại: chính là dấu hiệu migration chưa chạy (vd. certificates.token của m007)
            print(f"KẾT QUẢ: CHƯA đạt -- truy vấn gặp cột/bảng không tồn tại ({error.args[1]}).")
            print("Nghĩa là một migration chưa chạy (cột certificates.token -> m007; bảng/cột khác -> xem tên trong thông báo).")
            print("Chạy lệnh --check của từng migration (DEPLOYMENT.md, bước 2b, cách 1) để biết chi tiết.")
            return 1
        # lỗi khác (kết nối, quyền...): không in nội dung lỗi vì có thể kèm tên máy/tài khoản
        print(f"Không chạy được truy vấn ({error.__class__.__name__}); kiểm tra MYSQL_* trong .env")
        return 1
    print_rows(rows)
    missing = [row for row in rows if row[2] != "DAT"]
    print()
    if missing:
        names = ", ".join(sorted({row[0] for row in missing}))
        print(f"KẾT QUẢ: {len(missing)}/{len(rows)} mục CHƯA đạt (migration cần chạy: {names}).")
        return 1
    print(f"KẾT QUẢ: ĐẠT cả {len(rows)} mục.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
