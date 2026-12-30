"""Liệt kê các sự kiện đang có mô tả (cột events.mo_ta) để rà soát trước khi mô tả hiện công khai ở trang chi tiết.

CHỈ ĐỌC: một câu SELECT, không sửa/xóa gì. Chạy tại thư mục gốc của app (nơi có app.py) bằng python của venv:

    python scripts/liet_ke_mo_ta_su_kien.py            # theo cấu hình .env (DB đang dùng)
    python scripts/liet_ke_mo_ta_su_kien.py --day-du   # in cả mô tả đầy đủ (mặc định chỉ in 120 ký tự đầu)
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv  # noqa: E402

load_dotenv()

from flask import Flask  # noqa: E402
from sqlalchemy import text  # noqa: E402

from config import Config  # noqa: E402
from event_checkin.models import db  # noqa: E402


def main(argv):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    full = "--day-du" in argv
    app = Flask(__name__)
    app.config.from_object(Config)
    db.init_app(app)
    with app.app_context():
        rows = db.session.execute(
            text("SELECT id, ten_su_kien, ngay_bat_dau, mo_ta FROM events "
                 "WHERE mo_ta IS NOT NULL AND TRIM(mo_ta) <> '' ORDER BY ngay_bat_dau DESC")
        ).fetchall()
        total = db.session.execute(text("SELECT COUNT(*) FROM events")).scalar()
    print(f"{len(rows)}/{total} sự kiện có mô tả.")
    for event_id, name, start, description in rows:
        body = description if full else (description[:120] + ("…" if len(description) > 120 else ""))
        print(f"\n#{event_id} | {start:%d/%m/%Y} | {name}\n    {body!r}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
