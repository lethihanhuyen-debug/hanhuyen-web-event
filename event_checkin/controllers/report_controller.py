"""Module Báo cáo thống kê: trang xem, so sánh các năm, nhập số liệu + API.

- Mọi route khai báo @access (REPORT_VIEW / REPORT_MANAGE). Staff và người chưa đăng nhập bị chặn ở server (access.py).
- Số liệu lưu trong bảng bc_ (m010). Chưa chạy m010 -> CHỈ module này trả trang bảo trì 503; các trang khác không ảnh hưởng.
- Số sự kiện/lượt đăng ký của năm >= AUTO_FROM_YEAR tính tự động từ events/registrations (utils/report_events.py).
- API ghi bắt buộc Content-Type: application/json (form từ trang khác không gọi được).
"""
import time

from flask import Blueprint, jsonify, render_template, request

from event_checkin import permissions as perm
from event_checkin.access import access, get_current_admin
from event_checkin.audit import audited, log_action
from event_checkin.migrations import m010_bao_cao_thong_ke
from event_checkin.models import db
from event_checkin.models.report import BcNam
from event_checkin.schema_status import maintenance_response
from event_checkin.utils import report_data
from event_checkin.utils.report_year import AUTO_FROM_YEAR, MAX_YEAR, MIN_YEAR, parse_year

report_bp = Blueprint("report", __name__)

PUBLIC_MAINTENANCE_MESSAGE = "Trang số liệu thư viện đang bảo trì, vui lòng quay lại sau."
PUBLIC_PATHS = ("/so-lieu-thu-vien", "/api/so-lieu-thu-vien/nam")
# Các trường chỉ dành cho quản trị (tên tài khoản sửa, giờ sửa, số phiên bản): không đưa ra trang công khai
ADMIN_ONLY_FIELDS = ("updated_by", "updated_at", "phien_ban")
MAINTENANCE_MESSAGE = "Module Báo cáo thống kê đang bảo trì (chưa chạy migration m010, xem DEPLOYMENT.md). Các chức năng khác vẫn dùng bình thường."
RECHECK_SECONDS = 30
_state = {"ok": False, "checked_at": 0.0}


def schema_ready():
    """True khi m010 đã chạy. Kết quả 'đã đạt' được nhớ mãi; 'chưa đạt' kiểm tra lại sau mỗi 30 giây nên chạy m010 xong
    không cần khởi động lại app."""
    if _state["ok"]:
        return True
    now = time.monotonic()
    if now - _state["checked_at"] < RECHECK_SECONDS and _state["checked_at"]:
        return False
    _state["checked_at"] = now
    try:
        _state["ok"] = not m010_bao_cao_thong_ke.schema_problems()
    except Exception:  # noqa: BLE001 -- DB lỗi tạm thời: coi như chưa sẵn sàng, không làm hỏng trang khác
        db.session.rollback()
        _state["ok"] = False
    return _state["ok"]


def reset_schema_cache():
    """Dùng cho test: buộc kiểm tra lại ở request kế tiếp."""
    _state["ok"] = False
    _state["checked_at"] = 0.0


@report_bp.before_request
def block_when_not_migrated():
    # Chạy SAU enforce_access (toàn app), nên người không đủ quyền đã bị chặn trước, không lộ trạng thái hệ thống.
    if not schema_ready():
        # Trang công khai: không lộ tên migration/tài liệu nội bộ cho người dùng ngoài
        return maintenance_response(PUBLIC_MAINTENANCE_MESSAGE if request.path in PUBLIC_PATHS else MAINTENANCE_MESSAGE)
    return None


def _fail(message, status=400, **extra):
    return jsonify({"success": False, "message": message, **extra}), status


def _json_body():
    if not request.is_json:
        return None
    body = request.get_json(silent=True)
    return body if isinstance(body, dict) else None


def _admin_name():
    admin = get_current_admin()
    return admin.username if admin else ""


def _can_manage():
    admin = get_current_admin()
    return bool(admin) and perm.has_permission(admin.role, perm.REPORT_MANAGE)


def _page_context():
    # Trang công khai không bao giờ hiện nút quản trị, kể cả khi người xem đang đăng nhập admin
    return {"auto_from_year": AUTO_FROM_YEAR, "min_year": MIN_YEAR, "max_year": MAX_YEAR,
            "can_manage": _can_manage() and not request.path.startswith("/so-lieu-thu-vien")}


# ---------- Trang ----------

@report_bp.get("/admin/bao-cao-thong-ke")
@access(perm.REPORT_VIEW)
def report_page():
    return render_template("baocao/index.html", public=False, api_url="/api/bao-cao-thong-ke/nam", **_page_context())


@report_bp.get("/admin/bao-cao-thong-ke/so-sanh")
@access(perm.REPORT_VIEW)
def compare_page():
    return render_template("baocao/so_sanh.html", **_page_context())


@report_bp.get("/admin/bao-cao-thong-ke/so-lieu")
@access(perm.REPORT_MANAGE)
def entry_page():
    return render_template("baocao/so_lieu.html", **_page_context())


# ---------- Trang công khai (chỉ xem, không cần đăng nhập) ----------

@report_bp.get("/so-lieu-thu-vien")
@access(perm.PUBLIC)
def public_report_page():
    return render_template("baocao/index.html", public=True, api_url="/api/so-lieu-thu-vien/nam", **_page_context())


@report_bp.get("/api/so-lieu-thu-vien/nam")
@access(perm.PUBLIC)
def public_api_years():
    """Số liệu các năm cho người xem công khai: bỏ các trường quản trị (người sửa, giờ sửa, phiên bản)."""
    reports = report_data.load_years()
    years = {str(year): {key: value for key, value in data.items() if key not in ADMIN_ONLY_FIELDS}
             for year, data in reports.items()}
    response = jsonify({"success": True, "auto_from_year": AUTO_FROM_YEAR, "years": years})
    response.headers["Cache-Control"] = "public, max-age=60"
    return response


# ---------- API số liệu các năm ----------

@report_bp.get("/api/bao-cao-thong-ke/nam")
@access(perm.REPORT_VIEW)
def api_years():
    """Tất cả các năm kèm số liệu (trang xem và trang so sánh dùng chung một lần gọi)."""
    reports = report_data.load_years()
    return jsonify({"success": True, "auto_from_year": AUTO_FROM_YEAR,
                    "years": {str(year): data for year, data in reports.items()}})


@report_bp.get("/api/bao-cao-thong-ke/nam/<nam>")
@access(perm.REPORT_VIEW)
def api_year(nam):
    year = parse_year(nam)
    data = report_data.load_year(year) if year else None
    if data is None:
        return _fail("Không có số liệu của năm này.", 404)
    return jsonify({"success": True, "report": data})


@report_bp.post("/api/bao-cao-thong-ke/nam")
@access(perm.REPORT_MANAGE)
def api_create_year():
    body = _json_body()
    if body is None:
        return _fail("Yêu cầu không hợp lệ (cần JSON).")
    year = parse_year(body.get("nam"))
    if year is None:
        return _fail(f"Năm báo cáo phải là MỘT số từ {MIN_YEAR} đến {MAX_YEAR}, ví dụ 2026 (01/10/2025 – 30/9/2026).")
    existing = report_data.list_years()
    try:
        template = max([y for y in existing if y < year], default=(max(existing) if existing else None))
        report_data.create_year(year, template, _admin_name())
        db.session.commit()
    except report_data.ReportError as error:
        db.session.rollback()
        return _fail(str(error), 409)
    except Exception:  # noqa: BLE001 -- hai người cùng thêm một năm: khóa chính trùng
        db.session.rollback()
        return _fail(f"Năm {year} đã có (có thể người khác vừa thêm). Hãy tải lại trang.", 409)
    log_action("report.create", "report_year", year, {"nam": year})
    return jsonify({"success": True, "report": report_data.load_year(year)}), 201


@report_bp.put("/api/bao-cao-thong-ke/nam/<nam>")
@access(perm.REPORT_MANAGE)
def api_save_year(nam):
    year = parse_year(nam)
    body = _json_body()
    if year is None or body is None:
        return _fail("Yêu cầu không hợp lệ.")
    version = body.get("phien_ban")
    if isinstance(version, bool) or not isinstance(version, int):
        return _fail("Thiếu phiên bản số liệu (phien_ban). Hãy tải lại trang.")
    try:
        new_version, changed = report_data.save_year(year, body.get("data"), version, _admin_name())
    except report_data.ReportError as error:
        db.session.rollback()
        return _fail(str(error))
    except report_data.VersionConflict as conflict:
        when = conflict.updated_at.strftime("%H:%M %d/%m/%Y") if conflict.updated_at else ""
        who = conflict.updated_by or "một người khác"
        return _fail(f"Số liệu năm {year} vừa được {who} sửa lúc {when}. Hãy tải lại để xem bản mới nhất, "
                     "rồi nhập lại phần của bạn (số của bạn CHƯA được lưu).", 409, code="conflict")
    log_action("report.update", "report_year", year, {"nam": year, "phien_ban": new_version, "chi_tieu_doi": changed})
    return jsonify({"success": True, "phien_ban": new_version, "changed": changed, "report": report_data.load_year(year)})


@report_bp.get("/api/bao-cao-thong-ke/xuat-json")
@access(perm.REPORT_MANAGE)
@audited("export.report_json", "report")
def api_export_json():
    reports = report_data.load_years()
    payload = {str(year): {key: value for key, value in data.items()
                           if key not in ("phien_ban", "tu_dong", "nguon_su_kien", "updated_by", "updated_at",
                                          "year_label", "label", "period", "nam")}
               for year, data in reports.items()}
    response = jsonify(payload)
    response.headers["Content-Disposition"] = "attachment; filename=so-lieu-bao-cao.json"
    return response


@report_bp.post("/api/bao-cao-thong-ke/nhap-json")
@access(perm.REPORT_MANAGE)
def api_import_json():
    """Nhập file JSON (do 'Xuất JSON' tạo ra, khóa năm cũ "2025-2026" tự đổi thành 2026). Năm đã có chỉ bị ghi đè khi
    gửi ghi_de=true (giao diện hỏi xác nhận trước)."""
    body = _json_body()
    if body is None or "years" not in body:
        return _fail("File không đúng định dạng số liệu báo cáo.")
    try:
        years = report_data.normalize_years(body["years"])
        for year, data in years.items():
            report_data.extract(data, year)                 # kiểm tra hết trước khi ghi bất cứ gì
    except report_data.ReportError as error:
        return _fail(str(error))
    overwrite = body.get("ghi_de") is True
    existing = set(report_data.list_years())
    clash = sorted(year for year in years if year in existing)
    if clash and not overwrite:
        return _fail("Các năm sau đã có số liệu: " + ", ".join(map(str, clash)), 409, code="exists", nam_da_co=clash)
    created, replaced = [], []
    try:
        for year, data in sorted(years.items()):
            if year in existing:
                row = db.session.get(BcNam, year)
                report_data.save_year(year, data, row.phien_ban, _admin_name())
                replaced.append(year)
            else:
                report_data.create_year(year, None, _admin_name())
                db.session.flush()
                row = db.session.get(BcNam, year)
                db.session.commit()
                report_data.save_year(year, data, row.phien_ban, _admin_name())
                created.append(year)
    except (report_data.ReportError, report_data.VersionConflict) as error:
        db.session.rollback()
        return _fail(str(error) if isinstance(error, report_data.ReportError) else "Số liệu vừa bị người khác sửa, hãy thử lại.", 409)
    log_action("report.import", "report", None, {"them_moi": created, "ghi_de": replaced})
    return jsonify({"success": True, "them_moi": created, "ghi_de": replaced})
