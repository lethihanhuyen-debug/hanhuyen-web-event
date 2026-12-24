"""So sánh số dòng (COUNT(*) chính xác) của MỌI bảng giữa hai database -- dùng sau khi thử khôi phục bản sao lưu.

CHỈ ĐỌC: phiên làm việc đặt READ ONLY, chỉ chạy SELECT. Không ghi gì, không DROP, không sửa DB nào.
Không dùng information_schema.table_rows (InnoDB chỉ trả số ước lượng, không đáng tin để đối chiếu).

    <dự án>\\.venv\\Scripts\\python so_sanh_hai_db.py --thu-muc <dự án> --db-goc checkin_event --db-thu checkin_event_khoiphuc_thu

Kết nối: lấy MYSQL_HOST/PORT/USER/PASSWORD từ .env của --thu-muc. DB thử khôi phục thường chỉ root đọc được; khi đó thêm
`--user root` để nhập mật khẩu bằng bàn phím (không hiện, không nhận qua tham số dòng lệnh, không in ra).
Tùy chọn --mau <bảng.cột> (lặp lại được): in vài giá trị có dấu tiếng Việt của DB thử để nhìn bằng mắt (mặc định: events.ten_su_kien).
Mã thoát: 0 = mọi bảng khớp; 1 = có bảng lệch/thiếu hoặc không chạy được.
"""
import argparse
import getpass
import os
import re
import sys
from pathlib import Path

IDENT = re.compile(r"^[A-Za-z0-9_]+$")


def connect(user_override=None):
    import pymysql
    user = user_override or os.getenv("MYSQL_USER", "root")
    password = getpass.getpass(f"Mật khẩu của {user}: ") if user_override else os.getenv("MYSQL_PASSWORD", "")
    connection = pymysql.connect(
        host=os.getenv("MYSQL_HOST", "127.0.0.1"), port=int(os.getenv("MYSQL_PORT", "3306")),
        user=user, password=password, charset="utf8mb4", connect_timeout=10)
    with connection.cursor() as cursor:
        cursor.execute("SET SESSION TRANSACTION READ ONLY")
    return connection


def tables_of(cursor, database):
    cursor.execute("SELECT table_name FROM information_schema.tables WHERE table_schema=%s AND table_type='BASE TABLE'",
                   (database,))
    return sorted(row[0] for row in cursor.fetchall())


def exact_count(cursor, database, table):
    if not IDENT.match(database) or not IDENT.match(table):
        raise ValueError("tên không hợp lệ")
    cursor.execute(f"SELECT COUNT(*) FROM `{database}`.`{table}`")
    return cursor.fetchone()[0]


def compare(cursor, db_goc, db_thu):
    """Trả (các dòng [(bảng, số_gốc, số_thử, trạng_thái)], số bảng đã đếm). Trạng thái: KHỚP / LỆCH / THIẾU-Ở-THỬ / THỪA-Ở-THỬ."""
    goc, thu = tables_of(cursor, db_goc), tables_of(cursor, db_thu)
    rows = []
    for table in sorted(set(goc) | set(thu)):
        a = exact_count(cursor, db_goc, table) if table in goc else None
        b = exact_count(cursor, db_thu, table) if table in thu else None
        if a is None:
            status = "THỪA-Ở-THỬ"
        elif b is None:
            status = "THIẾU-Ở-THỬ"
        else:
            status = "KHỚP" if a == b else "LỆCH"
        rows.append((table, a, b, status))
    return rows, len(rows)


def main(argv=None):
    parser = argparse.ArgumentParser(description="So sánh COUNT(*) mọi bảng giữa hai DB (chỉ đọc).")
    parser.add_argument("--thu-muc", default=None, help="Thư mục dự án có .env (mặc định: thư mục cha của scripts)")
    parser.add_argument("--db-goc", required=True, help="DB thật, ví dụ checkin_event")
    parser.add_argument("--db-thu", required=True, help="DB thử khôi phục, ví dụ checkin_event_khoiphuc_thu")
    parser.add_argument("--user", default=None, help="Dùng tài khoản này (hỏi mật khẩu bằng bàn phím) thay cho tài khoản trong .env")
    parser.add_argument("--mau", action="append", default=None, help="bảng.cột in vài giá trị của DB thử (lặp lại được)")
    args = parser.parse_args(argv)
    directory = Path(args.thu_muc).resolve() if args.thu_muc else Path(__file__).resolve().parent.parent
    if not (directory / ".env").is_file():
        print(f"Không thấy file .env trong {directory} (dùng --thu-muc <thư mục dự án>)")
        return 1
    if args.db_goc == args.db_thu:
        print("Hai DB phải khác nhau.")
        return 1
    try:
        from dotenv import load_dotenv
        load_dotenv(directory / ".env")
    except ImportError:
        pass
    try:
        connection = connect(args.user)
    except Exception as error:  # noqa: BLE001  -- không in nội dung lỗi (có thể kèm tên máy/tài khoản)
        print(f"Không kết nối được ({error.__class__.__name__}); kiểm tra MYSQL_* trong .env hoặc --user")
        return 1
    try:
        with connection.cursor() as cursor:
            rows, total = compare(cursor, args.db_goc, args.db_thu)
            print(f"{'BẢNG':<34}{args.db_goc[:18]:>20}{args.db_thu[:18]:>20}  TRẠNG THÁI")
            for table, a, b, status in rows:
                if status != "KHỚP":
                    print(f"{table:<34}{'-' if a is None else a:>20}{'-' if b is None else b:>20}  {status}")
            bad = [r for r in rows if r[3] != "KHỚP"]
            print(f"\nĐã đếm {total} bảng: {total - len(bad)} khớp, {len(bad)} lệch/thiếu/thừa.")
            for spec in (args.mau if args.mau is not None else ["events.ten_su_kien"]):
                table, _, column = spec.partition(".")
                if not (IDENT.match(table) and IDENT.match(column)):
                    print(f"--mau không hợp lệ: {spec}")
                    continue
                try:
                    cursor.execute(f"SELECT `{column}` FROM `{args.db_thu}`.`{table}` "
                                   f"WHERE `{column}` REGEXP '[^ -~]' LIMIT 5")
                    values = [row[0] for row in cursor.fetchall()]
                except Exception:  # noqa: BLE001
                    values = None
                print(f"\nMẫu có dấu ở DB thử ({spec}):")
                print("  (không đọc được bảng/cột này)" if values is None else
                      ("  (không có giá trị nào có ký tự ngoài ASCII)" if not values else
                       "\n".join(f"  {v}" for v in values)))
            if bad:
                print("\nKẾT QUẢ: KHÔNG ĐẠT -- dừng, không làm tiếp.")
                return 1
            print("\nKẾT QUẢ: ĐẠT -- mọi bảng khớp số dòng. Hãy tự nhìn các mẫu tiếng Việt ở trên.")
            return 0
    finally:
        connection.close()


if __name__ == "__main__":
    sys.exit(main())
