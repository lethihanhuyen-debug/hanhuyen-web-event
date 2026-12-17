"""Đọc/ghi số liệu báo cáo thống kê (bảng bc_nam, bc_so_lieu).

Một năm báo cáo được trả ra dạng dict giống file data.js cũ (visits, titles, ebooks, ...) để giao diện dùng lại cách vẽ cũ.
Trong DB: chữ gốc nằm ở bc_nam (cột + JSON noi_dung), số nằm ở bc_so_lieu (mỗi chỉ tiêu một dòng).

Số sự kiện (events) và lượt đăng ký (eventAttendance) của năm >= AUTO_FROM_YEAR KHÔNG lưu: luôn tính tức thì từ hệ thống
sự kiện, và mọi giá trị gửi lên cho hai ô này bị bỏ qua.
"""
import copy
import json
import math
from decimal import Decimal

from sqlalchemy import update

from event_checkin.models import db
from event_checkin.models.report import BcNam, BcSoLieu
from event_checkin.utils.report_events import year_totals
from event_checkin.utils.report_year import (
    AUTO_FROM_YEAR, is_auto_year, parse_year, period_text, year_label, year_range,
)
from event_checkin.utils.timezone import now_vn_naive

AUTO_PATHS = ("events", "eventAttendance")
OPTIONAL_PATHS = ("publishing.2.titles",)        # được để trống (báo cáo không có số này)
PERCENT_RE = ("tasks.", "plan.tasks.")            # đường dẫn là phần trăm 0-100
MAX_NUMBER = 10 ** 12
TEXT_LIMITS = {"don_vi": 255, "truong": 255, "ngay_lap": 40, "nguoi_ky": 120}
MAX_TEXT = 500
MAX_LIST = 20

NUMERIC_PATHS = (
    "visits.0.value", "visits.1.value", "visits.2.value", "visits.3.value",
    "fulltext", "services", "trainingSessions", "accounts", "storageTB",
    "titles.0.value", "titles.2.value", "titles.3.value", "titles.4.value", "titles.5.value",
    "ebooks.books", "ebooks.journals",
    "pages.0.value", "pages.1.value", "pages.2.value",
    "copies.acquired", "copies.processed",
    "inventory", "preserved", "artifacts", "partnerLibs", "deptsHandover",
    "publishing.0.titles", "publishing.0.copies", "publishing.1.titles", "publishing.1.copies",
    "publishing.2.titles", "publishing.2.copies",
    "events", "eventAttendance", "fanpage",
    "bookCabinets.done", "bookCabinets.titles", "bookCabinets.copies", "bookCabinets.valueMillion", "bookCabinets.planned",
    "tasks.0.done", "tasks.1.done", "tasks.2.done", "tasks.3.done", "tasks.4.done",
    "plan.tasks.0.target", "plan.tasks.1.target", "plan.tasks.2.target", "plan.tasks.3.target", "plan.tasks.4.target",
)
NUMERIC_SET = frozenset(NUMERIC_PATHS)

DEFAULT_ORG = "Trung tâm Thông tin, Thư viện và Bảo tàng"
DEFAULT_SCHOOL = "Trường Đại học Khoa học Xã hội và Nhân văn, ĐHQG-HCM"
DEFAULT_TASKS = (
    ("Phát triển nguồn tài nguyên, nghiệp vụ và bảo tàng", "Tài nguyên & bảo tàng"),
    ("Dịch vụ, phục vụ người sử dụng, truyền thông và sự kiện", "Dịch vụ & sự kiện"),
    ("Chuyển đổi số, CNTT và cơ sở vật chất", "Chuyển đổi số & CSVC"),
    ("Xuất bản, phát hành tài liệu giảng dạy", "Xuất bản & phát hành"),
    ("Sở hữu trí tuệ, bảo đảm chất lượng và phục vụ cộng đồng", "SHTT & chất lượng"),
)


class ReportError(ValueError):
    """Dữ liệu báo cáo không hợp lệ; str(error) là câu báo lỗi tiếng Việt."""


class VersionConflict(Exception):
    def __init__(self, updated_by, updated_at):
        super().__init__("conflict")
        self.updated_by = updated_by
        self.updated_at = updated_at


# ---- đường dẫn ---------------------------------------------------------------------------------------------

def _segments(path):
    return [int(part) if part.isdigit() else part for part in path.split(".")]


def get_path(data, path):
    node = data
    for key in _segments(path):
        try:
            node = node[key]
        except (KeyError, IndexError, TypeError):
            return None
    return node


def set_path(data, path, value):
    parts = _segments(path)
    node = data
    for index, key in enumerate(parts):
        if index == len(parts) - 1:
            node[key] = value
            return
        node = node[key]


def _num(value):
    if value is None:
        return None
    number = float(value)
    return int(number) if number == int(number) else number


# ---- khung báo cáo -----------------------------------------------------------------------------------------

def empty_content():
    return {
        "tasks": [{"id": i + 1, "name": name, "short": short} for i, (name, short) in enumerate(DEFAULT_TASKS)],
        "plan": {"milestones": [], "tasks": [{"goal": "", "items": []} for _ in DEFAULT_TASKS]},
        "assessment": {"good": [], "hard": [], "win": [], "propose": []},
        "eventHighlights": [],
    }


def _skeleton():
    return {
        "visits": [
            {"key": "direct", "label": "Trực tiếp tại thư viện", "value": 0},
            {"key": "online", "label": "Trực tuyến", "value": 0},
            {"key": "museum", "label": "Tham quan Phòng Truyền thống & bảo tàng", "value": 0},
            {"key": "ebook", "label": "Truy cập tài liệu điện tử", "value": 0},
        ],
        "fulltext": 0, "services": 0, "trainingSessions": 0, "accounts": 0, "storageTB": 0,
        "titles": [
            {"group": "Phát triển", "label": "Tài liệu truyền thống", "value": 0},
            {"group": "Phát triển", "label": "Tài liệu điện tử", "value": 0},
            {"group": "Số hóa / tải", "label": "Tải tài liệu", "value": 0},
            {"group": "Số hóa / tải", "label": "Số hóa", "value": 0},
            {"group": "Xử lý", "label": "Xử lý tài liệu truyền thống", "value": 0},
            {"group": "Xử lý", "label": "Xử lý tài liệu điện tử", "value": 0},
        ],
        "pages": [
            {"label": "Xử lý tài liệu điện tử", "value": 0},
            {"label": "Tải tài liệu", "value": 0},
            {"label": "Số hóa", "value": 0},
        ],
        "copies": {"acquired": 0, "processed": 0},
        "ebooks": {"books": 0, "journals": 0},
        "inventory": 0, "preserved": 0, "artifacts": 0, "partnerLibs": 0, "deptsHandover": 0,
        "publishing": [
            {"label": "Nộp lưu chiểu", "titles": 0, "copies": 0},
            {"label": "Bàn giao phát hành", "titles": 0, "copies": 0},
            {"label": "Phát hành", "titles": None, "copies": 0},
        ],
        "events": 0, "eventAttendance": 0, "fanpage": 0,
        "bookCabinets": {"done": 0, "titles": 0, "copies": 0, "valueMillion": 0, "planned": 0},
    }


def _vn_number(value):
    return f"{int(value):,}".replace(",", ".")


def build_report(row, values, auto_totals=None):
    """Báo cáo của một năm dạng dict (giống data.js). values = {đường dẫn: giá trị số hoặc None}."""
    year = row.nam
    content = json.loads(row.noi_dung or "{}")
    base = empty_content()
    for key in base:
        if key in content:
            base[key] = content[key]
    data = _skeleton()
    for path in NUMERIC_PATHS:
        if path.startswith(("tasks.", "plan.")):          # phần trăm nhiệm vụ/kế hoạch ghép riêng bên dưới
            continue
        if path in values and values[path] is not None:
            set_path(data, path, _num(values[path]))
    tasks = [{"id": i + 1, "name": t.get("name", ""), "short": t.get("short", ""), "done": 0}
             for i, t in enumerate(base["tasks"])]
    for i, task in enumerate(tasks):
        task["done"] = _num(values.get(f"tasks.{i}.done")) or 0
    plan_tasks = []
    for i, item in enumerate(base["plan"]["tasks"]):
        plan_tasks.append({"id": i + 1, "target": _num(values.get(f"plan.tasks.{i}.target")) or 0,
                           "goal": item.get("goal") or None, "items": item.get("items", [])})
    plan_start, plan_end = year_range(year + 1)      # kế hoạch của năm báo cáo N là cho năm N+1
    data["plan"] = {"start": plan_start.isoformat(), "end": plan_end.isoformat(),
                    "milestones": base["plan"]["milestones"], "tasks": plan_tasks}
    for plan_task in data["plan"]["tasks"]:
        if not plan_task["goal"]:
            plan_task.pop("goal")
    data["tasks"] = tasks
    data["assessment"] = base["assessment"]
    data["eventHighlights"] = base["eventHighlights"]
    visits_ebook = data["visits"][3]
    visits_ebook["note"] = f"trong đó {_vn_number(data['fulltext'])} lượt xem toàn văn"
    data["titles"][1]["value"] = data["ebooks"]["books"] + data["ebooks"]["journals"]
    auto = is_auto_year(year)
    if auto:
        data["events"], data["eventAttendance"] = auto_totals if auto_totals is not None else year_totals(year)
    data.update({
        "nam": year, "label": f"Năm {year}", "period": period_text(year), "year_label": year_label(year),
        "org": row.don_vi, "school": row.truong, "date": row.ngay_lap, "signer": row.nguoi_ky,
        "phien_ban": row.phien_ban, "tu_dong": auto,
        "nguon_su_kien": "auto" if auto else "nhap_tay",
        "tinh_den": now_vn_naive().strftime("%d/%m/%Y %H:%M") if auto else "",
        "updated_by": row.updated_by_name, "updated_at": row.updated_at.strftime("%d/%m/%Y %H:%M") if row.updated_at else "",
    })
    return data


# ---- đọc ---------------------------------------------------------------------------------------------------

def list_years():
    return [row[0] for row in db.session.query(BcNam.nam).order_by(BcNam.nam).all()]


def _values_of(years):
    result = {year: {} for year in years}
    for line in db.session.query(BcSoLieu).filter(BcSoLieu.nam.in_(years)).all() if years else []:
        result[line.nam][line.ma_chi_tieu] = line.gia_tri
    return result


def load_years(years=None):
    """{năm: báo cáo} cho các năm chỉ định (mặc định tất cả), sắp theo năm tăng dần."""
    query = db.session.query(BcNam).order_by(BcNam.nam)
    if years is not None:
        query = query.filter(BcNam.nam.in_(list(years)))
    rows = query.all()
    values = _values_of([row.nam for row in rows])
    return {row.nam: build_report(row, values[row.nam]) for row in rows}


def load_year(year):
    rows = load_years([year])
    return rows.get(year)


# ---- kiểm tra dữ liệu gửi lên -------------------------------------------------------------------------------

def _clean_text(value, limit, name):
    if value is None:
        return ""
    if not isinstance(value, (str, int, float)) or isinstance(value, bool):
        raise ReportError(f"Mục '{name}' phải là chữ.")
    text = str(value).strip()
    if len(text) > limit:
        raise ReportError(f"Mục '{name}' dài quá {limit} ký tự.")
    return text


def _clean_list(value, name, limit=MAX_LIST):
    if value is None:
        return []
    if not isinstance(value, list) or len(value) > limit:
        raise ReportError(f"Mục '{name}' phải là danh sách tối đa {limit} dòng.")
    return [text for text in (_clean_text(item, MAX_TEXT, name) for item in value) if text]


def _clean_number(path, value):
    if value is None or value == "":
        if path in OPTIONAL_PATHS:
            return None
        return Decimal(0)
    if isinstance(value, bool) or not isinstance(value, (int, float, Decimal, str)):
        raise ReportError(f"Số liệu '{path}' không phải là số.")
    try:
        number = float(value)
    except ValueError:
        raise ReportError(f"Số liệu '{path}' không phải là số.") from None
    if not math.isfinite(number) or number < 0 or number > MAX_NUMBER:
        raise ReportError(f"Số liệu '{path}' phải từ 0 trở lên và không quá {MAX_NUMBER:,}.".replace(",", "."))
    if path.startswith(PERCENT_RE) and number > 100:
        raise ReportError(f"Số liệu '{path}' là phần trăm, tối đa 100.")
    return Decimal(str(round(number, 2)))


def extract(data, year):
    """Tách báo cáo gửi lên thành (thông tin, {đường dẫn: số}, noi_dung). Ném ReportError nếu sai.
    Hai ô tự động của năm tự động bị bỏ qua. Số chỉ lấy đường dẫn nằm trong NUMERIC_PATHS."""
    if not isinstance(data, dict):
        raise ReportError("Số liệu báo cáo không đúng định dạng.")
    info = {
        "don_vi": _clean_text(data.get("org"), TEXT_LIMITS["don_vi"], "Đơn vị") or DEFAULT_ORG,
        "truong": _clean_text(data.get("school"), TEXT_LIMITS["truong"], "Trường") or DEFAULT_SCHOOL,
        "ngay_lap": _clean_text(data.get("date"), TEXT_LIMITS["ngay_lap"], "Ngày lập báo cáo"),
        "nguoi_ky": _clean_text(data.get("signer"), TEXT_LIMITS["nguoi_ky"], "Người ký"),
    }
    numbers = {}
    for path in NUMERIC_PATHS:
        if is_auto_year(year) and path in AUTO_PATHS:
            continue
        numbers[path] = _clean_number(path, get_path(data, path))
    content = empty_content()
    tasks = data.get("tasks")
    if isinstance(tasks, list) and len(tasks) == len(DEFAULT_TASKS) and all(isinstance(t, dict) for t in tasks):
        content["tasks"] = [
            {"id": i + 1,
             "name": _clean_text(t.get("name"), MAX_TEXT, "Tên nhiệm vụ") or DEFAULT_TASKS[i][0],
             "short": _clean_text(t.get("short"), 100, "Tên ngắn") or DEFAULT_TASKS[i][1]}
            for i, t in enumerate(tasks)
        ]
    plan = data.get("plan") if isinstance(data.get("plan"), dict) else {}
    milestones = []
    for item in (plan.get("milestones") or [])[:10]:
        if isinstance(item, dict):
            date_text, text = _clean_text(item.get("date"), 10, "Ngày mốc"), _clean_text(item.get("text"), MAX_TEXT, "Tên mốc")
            if date_text and text:
                milestones.append({"date": date_text, "text": text})
    content["plan"]["milestones"] = milestones
    plan_tasks = plan.get("tasks") if isinstance(plan.get("tasks"), list) else []
    for i in range(len(DEFAULT_TASKS)):
        item = plan_tasks[i] if i < len(plan_tasks) and isinstance(plan_tasks[i], dict) else {}
        content["plan"]["tasks"][i] = {"goal": _clean_text(item.get("goal"), MAX_TEXT, "Chỉ tiêu"),
                                       "items": _clean_list(item.get("items"), "Nội dung kế hoạch", 10)}
    assessment = data.get("assessment") if isinstance(data.get("assessment"), dict) else {}
    for key in content["assessment"]:
        content["assessment"][key] = _clean_list(assessment.get(key), "Nhận xét")
    content["eventHighlights"] = _clean_list(data.get("eventHighlights"), "Sự kiện nổi bật")
    return info, numbers, content


# ---- ghi ---------------------------------------------------------------------------------------------------

def create_year(year, template_year=None, admin_name="", source="web"):
    """Thêm năm trống. Chữ (tên nhiệm vụ, nội dung kế hoạch) chép từ năm gần nhất cho đỡ gõ lại, số liệu để 0."""
    if db.session.get(BcNam, year):
        raise ReportError(f"Năm {year} đã có.")
    now = now_vn_naive()
    content = empty_content()
    info = {"don_vi": DEFAULT_ORG, "truong": DEFAULT_SCHOOL, "ngay_lap": "", "nguoi_ky": ""}
    if template_year is not None:
        old = db.session.get(BcNam, template_year)
        if old:
            info.update(don_vi=old.don_vi, truong=old.truong, nguoi_ky=old.nguoi_ky)
            old_content = json.loads(old.noi_dung or "{}")
            content["tasks"] = old_content.get("tasks", content["tasks"])
            for i, item in enumerate(old_content.get("plan", {}).get("tasks", [])[:len(DEFAULT_TASKS)]):
                content["plan"]["tasks"][i] = {"goal": "", "items": item.get("items", [])}
            shift = year - template_year
            content["plan"]["milestones"] = [
                {"date": f"{int(m['date'][:4]) + shift}{m['date'][4:]}", "text": m["text"]}
                for m in old_content.get("plan", {}).get("milestones", []) if len(m.get("date", "")) == 10 and m["date"][:4].isdigit()]
    db.session.add(BcNam(nam=year, noi_dung=json.dumps(content, ensure_ascii=False), phien_ban=1,
                         created_at=now, updated_at=now, updated_by_name=admin_name, **info))
    db.session.flush()
    for path in NUMERIC_PATHS:
        if is_auto_year(year) and path in AUTO_PATHS:
            continue
        if path in OPTIONAL_PATHS:
            continue
        db.session.add(BcSoLieu(nam=year, ma_chi_tieu=path, gia_tri=Decimal(0), nguon=source))


def save_year(year, data, expected_version, admin_name):
    """Lưu một năm đã có. expected_version là phiên bản người dùng đã tải về: nếu trong DB đã khác (người khác vừa lưu)
    thì ném VersionConflict, KHÔNG ghi đè. Trả (phiên bản mới, danh sách chỉ tiêu đã đổi)."""
    info, numbers, content = extract(data, year)
    row = db.session.get(BcNam, year)
    if row is None:
        raise ReportError(f"Năm {year} chưa có.")
    now = now_vn_naive()
    result = db.session.execute(
        update(BcNam).where(BcNam.nam == year, BcNam.phien_ban == expected_version)
        .values(phien_ban=BcNam.phien_ban + 1, updated_at=now, updated_by_name=admin_name, noi_dung=json.dumps(content, ensure_ascii=False), **info)
    )
    if result.rowcount != 1:
        db.session.rollback()
        current = db.session.get(BcNam, year)
        raise VersionConflict(current.updated_by_name if current else "", current.updated_at if current else None)
    existing = {line.ma_chi_tieu: line for line in db.session.query(BcSoLieu).filter_by(nam=year).all()}
    changed = []
    for path, value in numbers.items():
        line = existing.get(path)
        if line is None:
            db.session.add(BcSoLieu(nam=year, ma_chi_tieu=path, gia_tri=value, nguon="web"))
            changed.append(path)
        elif (line.gia_tri is None) != (value is None) or (value is not None and Decimal(line.gia_tri) != value):
            line.gia_tri = value
            line.nguon = "web"
            changed.append(path)
    db.session.commit()
    return expected_version + 1, changed


def import_missing(year, data, source="import"):
    """Nhập báo cáo từ file cũ: chỉ THÊM phần còn thiếu, không bao giờ sửa số/chữ đã có (kể cả số đã sửa trên web).
    Trả (năm mới có không, số dòng số liệu đã thêm)."""
    info, numbers, content = extract(data, year)
    row = db.session.get(BcNam, year)
    created = row is None
    if created:
        now = now_vn_naive()
        db.session.add(BcNam(nam=year, noi_dung=json.dumps(content, ensure_ascii=False), phien_ban=1, created_at=now,
                             updated_at=now, updated_by_name=source, **info))
        db.session.flush()
    existing = {line.ma_chi_tieu for line in db.session.query(BcSoLieu).filter_by(nam=year).all()}
    added = 0
    for path, value in numbers.items():
        if path not in existing and not (path in OPTIONAL_PATHS and value is None):
            db.session.add(BcSoLieu(nam=year, ma_chi_tieu=path, gia_tri=value, nguon=source))
            added += 1
    return created, added


def normalize_years(payload):
    """{khóa: báo cáo} với khóa cũ "2025-2026" -> 2025. Trả {năm: báo cáo}; khóa sai -> ReportError."""
    if not isinstance(payload, dict) or not payload:
        raise ReportError("File không đúng định dạng số liệu báo cáo.")
    result = {}
    for key, value in payload.items():
        year = parse_year(key)
        if year is None:
            raise ReportError(f"Khóa năm '{key}' không hợp lệ (dùng một số như 2025).")
        if not isinstance(value, dict) or not isinstance(value.get("visits"), list):
            raise ReportError(f"Số liệu năm {key} không đúng định dạng.")
        result[year] = value
    return result
