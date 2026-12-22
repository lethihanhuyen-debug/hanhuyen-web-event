"""Nhập số liệu báo cáo thống kê cũ vào database (bảng bc_, sau khi đã chạy m010).

TRƯỚC KHI CHẠY: mở trang cũ (bao-cao-thong-ke/admin.html) trong CHÍNH trình duyệt bạn đã nhập số liệu, bấm "Xuất JSON"
để lấy file chứa cả phần đã chỉnh sửa (lưu trong localStorage của trình duyệt, script không đọc được). Rồi:

    python scripts/nhap_bao_cao_cu.py --dry-run --json so-lieu-bao-cao.json      # xem trước, không ghi
    python scripts/nhap_bao_cao_cu.py --json so-lieu-bao-cao.json                # nhập
    (mặc định còn đọc bao-cao-thong-ke/data.js để bổ sung phần file JSON không có; đổi bằng --data-js, bỏ bằng --no-data-js)
    --doi-nam 2025=2026   (hiếm dùng) nhập số liệu của năm 2025 vào năm 2026; có thể dùng nhiều lần

Quy tắc an toàn:
- Chỉ THÊM phần còn thiếu. KHÔNG sửa số/chữ đã có trong DB (kể cả số đã sửa trên web) và KHÔNG xóa gì, kể cả file gốc.
  Chạy lại nhiều lần không tạo trùng.
- Thứ tự ưu tiên khi cùng một số có ở nhiều nguồn: các file --json (theo thứ tự đưa vào) rồi mới tới data.js,
  vì file JSON là bản đã chỉnh sửa trên trình duyệt.
- Khóa năm cũ "2025-2026" tự đổi thành 2026 (năm kết thúc kỳ). Số sự kiện/lượt đăng ký của năm >= 2026 bị bỏ qua (tự động từ hệ thống).
- Nhắc: sao lưu database trước khi chạy trên máy thật. Mặc định dùng DB trong .env (MYSQL_DATABASE).
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


_ESCAPES = {"n": "\n", "t": "\t", "r": "\r"}


def js_to_json(text):
    """Đổi phần `{...}` của JS thuần (chú thích, khóa không ngoặc kép, ngoặc đơn, dấu phẩy cuối) sang JSON."""
    out, i, n = [], 0, len(text)
    while i < n:
        ch = text[i]
        if ch in "\"'":
            buf, j = [], i + 1
            while text[j] != ch:
                if text[j] == "\\":
                    buf.append(_ESCAPES.get(text[j + 1], text[j + 1]))
                    j += 2
                else:
                    buf.append(text[j])
                    j += 1
            out.append(json.dumps("".join(buf), ensure_ascii=False))
            i = j + 1
        elif text.startswith("/*", i):
            i = text.index("*/", i) + 2
        elif text.startswith("//", i):
            end = text.find("\n", i)
            i = n if end < 0 else end
        elif ch.isalpha() or ch == "_":
            j = i
            while j < n and (text[j].isalnum() or text[j] == "_"):
                j += 1
            word, k = text[i:j], j
            while k < n and text[k] in " \t\r\n":
                k += 1
            if k < n and text[k] == ":":
                out.append(json.dumps(word))
            elif word in ("null", "true", "false"):
                out.append(word)
            else:
                raise ValueError(f"Không đọc được '{word}' trong data.js")
            i = j
        else:
            out.append(ch)
            i += 1
    return re.sub(r",(\s*[}\]])", r"\1", "".join(out))


def parse_js_object(text):
    """Đọc `window.REPORTS = {...};` thành dict, không cần Node."""
    start = text.index("{", text.index("="))
    candidate = text[start:text.rindex("}") + 1]
    return json.loads(js_to_json(candidate))


def load_sources(json_files, data_js, rename=None):
    """[(tên nguồn, {năm: báo cáo})] theo thứ tự ưu tiên. `rename` = {năm cũ: năm mới} để nhập số liệu vào năm khác."""
    from event_checkin.utils import report_data

    sources = []
    for path in json_files:
        sources.append((str(path), report_data.normalize_years(json.loads(Path(path).read_text(encoding="utf-8-sig")))))
    if data_js:
        sources.append((str(data_js), report_data.normalize_years(parse_js_object(Path(data_js).read_text(encoding="utf-8")))))
    if rename:
        for index, (name, years) in enumerate(sources):
            moved = {rename.get(year, year): data for year, data in years.items()}
            if len(moved) != len(years):
                raise ValueError(f"--doi-nam làm hai năm trong {name} trùng nhau")
            sources[index] = (name, moved)
    return sources


def run(sources, dry_run=False, log=print):
    """Nhập theo thứ tự ưu tiên (chỉ thêm phần thiếu). Trả (số năm tạo mới, số dòng số liệu thêm). Cần app context."""
    from event_checkin.models import db
    from event_checkin.utils import report_data

    total_new, total_rows = 0, 0
    for name, years in sources:
        for year, data in sorted(years.items()):
            created, added = report_data.import_missing(year, data)
            db.session.flush()
            total_new += created
            total_rows += added
            log(f"{'[xem trước] ' if dry_run else ''}{name}: năm {year}: "
                f"{'tạo mới, ' if created else 'đã có, '}thêm {added} dòng số liệu")
    if dry_run:
        db.session.rollback()
    else:
        db.session.commit()
    return total_new, total_rows


def main(argv=None, app=None):
    argv = sys.argv[1:] if argv is None else argv
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    json_files, data_js, dry_run, i, rename = [], ROOT / "bao-cao-thong-ke" / "data.js", False, 0, {}
    while i < len(argv):
        arg = argv[i]
        if arg == "--json" and i + 1 < len(argv):
            json_files.append(argv[i + 1])
            i += 1
        elif arg == "--data-js" and i + 1 < len(argv):
            data_js = Path(argv[i + 1])
            i += 1
        elif arg == "--doi-nam" and i + 1 < len(argv):
            try:
                old, new = (int(part) for part in argv[i + 1].split("="))
            except ValueError:
                print("--doi-nam cần dạng <năm cũ>=<năm mới>, ví dụ 2025=2026")
                return 2
            rename[old] = new
            i += 1
        elif arg == "--no-data-js":
            data_js = None
        elif arg == "--dry-run":
            dry_run = True
        else:
            print(__doc__)
            return 2
        i += 1
    if not json_files:
        print("LƯU Ý: chưa có --json. Nếu bạn đã chỉnh số liệu trên trình duyệt, hãy bấm 'Xuất JSON' ở trang cũ trước rồi chạy\n"
              "       lại với --json <file>; nếu không phần đã chỉnh sửa sẽ KHÔNG được nhập.\n")
    from event_checkin.migrations import m010_bao_cao_thong_ke
    from event_checkin.models import db
    from event_checkin.utils import report_data

    app = app or m010_bao_cao_thong_ke._standalone_app()
    with app.app_context():
        print(f"Database: {app.config['SQLALCHEMY_DATABASE_URI'].rsplit('/', 1)[-1].split('?')[0]}"
              "  (nhớ sao lưu database trước khi chạy trên máy thật)")
        found = m010_bao_cao_thong_ke.schema_problems()
        if found:
            print("DỪNG: chưa chạy m010 (" + "; ".join(found) + ").")
            return 1
        try:
            sources = load_sources(json_files, data_js, rename)
            new_years, rows = run(sources, dry_run=dry_run)
        except (report_data.ReportError, ValueError, OSError) as error:
            db.session.rollback()
            print(f"LỖI, chưa ghi gì: {error}")
            return 1
    print(f"{'[xem trước] ' if dry_run else ''}Xong: {new_years} năm tạo mới, {rows} dòng số liệu được thêm.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
