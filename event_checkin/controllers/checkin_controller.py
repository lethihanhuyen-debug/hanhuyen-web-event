from datetime import datetime

from flask import Blueprint, jsonify, redirect, render_template, request, url_for
from sqlalchemy.exc import IntegrityError

from event_checkin import permissions as perm
from event_checkin.access import access, get_current_admin
from event_checkin.controllers.register_controller import BLOCKED_MESSAGE, DOI_TUONG_CHOICES
from event_checkin.models import db
from event_checkin.models.admin import Admin
from event_checkin.models.checkin_record import TYPE_PRE_REGISTERED, TYPE_WALK_IN, CheckinRecord
from event_checkin.models.don_vi import DonVi
from event_checkin.models.event import Event
from event_checkin.models.registration import Registration
from event_checkin.models.user import User
from event_checkin.utils.csrf import csrf_protect
from event_checkin.utils.email_rules import EMAIL_PATTERN, school_email_error
from event_checkin.utils.qr import looks_like_qr, parse_qr
from event_checkin.utils.timezone import format_local, now_vn_naive


CHECKIN_SUCCESS_MESSAGE = "Check-in thành công! Chứng chỉ sẽ được gửi qua email sau sự kiện."
SCANNER_HINT = "Nếu dùng máy quét USB, hãy tắt bộ gõ tiếng Việt và Caps Lock rồi quét lại."

checkin_bp = Blueprint("checkin", __name__)


def _events_open_for_checkin():
    """Sự kiện đang diễn ra hoặc sắp diễn ra, mới nhất trước -- dùng cho trang
    chọn sự kiện ở /checkin khi không có event_id trong URL. computed_status là
    property tính từ giờ hiện tại, không phải cột DB nên phải lọc ở Python."""
    events = Event.query.order_by(Event.ngay_bat_dau.asc()).all()
    # Gồm cả sự kiện vừa kết thúc còn trong thời gian cho phép check-in (CHECKIN_GRACE_HOURS)
    order = {"open": 0, "grace": 1, "upcoming": 2}
    open_events = [e for e in events if e.checkin_state in order]
    open_events.sort(key=lambda e: (order[e.checkin_state], e.ngay_bat_dau))
    return open_events


def _duplicate_payload(first, ma_cbsv, now):
    """Phản hồi cho lần quét một mã ĐÃ check-in trước đó: vẫn là success (lượt quét đã được ghi như thiết kế cũ) nhưng
    kèm cảnh báo "đã check-in lúc HH:mm bởi [tên]" để staff biết ngay."""
    by_name = "không rõ người thực hiện"
    if first.checked_in_by:
        by = db.session.get(Admin, first.checked_in_by)
        if by:
            by_name = by.username
    when = format_local(first.checkin_at, "%H:%M")
    if first.checkin_at.date() != now.date():
        when += " ngày " + format_local(first.checkin_at, "%d/%m/%Y")
    return {
        "success": True,
        "already_checked_in": True,
        "first_checkin_at": when,
        "first_checkin_by": by_name,
        "message": f"Mã {ma_cbsv} đã check-in lúc {when} bởi {by_name}. Lượt quét này vẫn được ghi lại; người này chỉ nhận một chứng chỉ.",
    }


# Nhóm "Đối tượng" (users.chuc_vu) cho khối thống kê ở trang check-in. Giá trị cũ trước khi có ô chọn cố định
# ("SV", "Học viên sau đại học") tính vào Sinh viên; còn lại (trống, giá trị lạ) vào "Chưa rõ".
STAT_GROUPS = (("can_bo", "Cán bộ"), ("sinh_vien", "Sinh viên"), ("ngoai_truong", "Ngoài trường"), ("chua_ro", "Chưa rõ"))
_GROUP_OF = {"cán bộ": "can_bo", "sinh viên": "sinh_vien", "sv": "sinh_vien", "học viên sau đại học": "sinh_vien",
             "ngoài trường": "ngoai_truong"}


def _group_key(chuc_vu):
    return _GROUP_OF.get((chuc_vu or "").strip().lower(), "chua_ro")


def registration_stats(event_id):
    """Số đăng ký còn hiệu lực + số đã check-in (mỗi người tính 1 lần), tổng và theo nhóm đối tượng. Người check-in
    tại chỗ đếm riêng ở "tai_cho", không nằm trong "check_in"."""
    walk_ins = (
        db.session.query(CheckinRecord.patron_code)
        .filter(CheckinRecord.event_id == event_id, CheckinRecord.checkin_type == TYPE_WALK_IN,
                Registration.checkin_not_cancelled())
    )
    walk_in_count = len({code.lower() for (code,) in walk_ins.distinct()})
    regs = (
        db.session.query(User.chuc_vu, db.func.count(Registration.id))
        .select_from(Registration).join(User, User.ma_cbsv == Registration.ma_cbsv)
        .filter(Registration.event_id == event_id, Registration.trang_thai == "active")
        .group_by(User.chuc_vu).all()
    )
    checked = (
        db.session.query(User.chuc_vu, db.func.count(db.distinct(CheckinRecord.patron_code)))
        .select_from(CheckinRecord)
        .join(Registration, db.and_(Registration.ma_cbsv == CheckinRecord.patron_code,
                                    Registration.event_id == CheckinRecord.event_id))
        .join(User, User.ma_cbsv == Registration.ma_cbsv)
        .filter(CheckinRecord.event_id == event_id, Registration.trang_thai == "active",
                CheckinRecord.patron_code.notin_(walk_ins))
        .group_by(User.chuc_vu).all()
    )
    groups = {key: {"key": key, "label": label, "dang_ky": 0, "check_in": 0} for key, label in STAT_GROUPS}
    for chuc_vu, n in regs:
        groups[_group_key(chuc_vu)]["dang_ky"] += n
    for chuc_vu, n in checked:
        groups[_group_key(chuc_vu)]["check_in"] += n
    items = [g for g in groups.values() if g["key"] != "chua_ro" or g["dang_ky"]]   # "Chưa rõ" chỉ hiện khi có người
    return {
        "dang_ky": sum(g["dang_ky"] for g in groups.values()),
        "check_in": sum(g["check_in"] for g in groups.values()),
        "tai_cho": walk_in_count,
        "nhom": items,
    }


@checkin_bp.get("/api/checkin/<int:event_id>/stats")
@access(perm.CHECKIN_PERFORM)
def checkin_stats(event_id):
    Event.query.get_or_404(event_id)
    return jsonify({"success": True, **registration_stats(event_id)})


@checkin_bp.get("/checkin")
@access(perm.CHECKIN_PERFORM)
def index():
    # Không còn suy đoán event_id=1 khi thiếu -- nếu chỉ có đúng 1 sự kiện đang
    # diễn ra/sắp diễn ra thì vào thẳng luôn cho tiện, nếu có nhiều hơn (nhiều
    # địa điểm/sự kiện cùng lúc) thì bắt buộc chọn để tránh check-in nhầm sự kiện.
    open_events = _events_open_for_checkin()
    if len(open_events) == 1:
        return redirect(url_for("checkin.event_index", event_id=open_events[0].id))
    return render_template("checkin/select_event.html", events=open_events)


@checkin_bp.get("/checkin/<int:event_id>")
@access(perm.CHECKIN_PERFORM)
def event_index(event_id):
    event = Event.query.get_or_404(event_id)
    don_vi_items = DonVi.query.filter_by(is_active=True).order_by(DonVi.ten_don_vi.asc()).all()
    return render_template("checkin/index.html", event=event, stats=registration_stats(event_id),
                           don_vi_items=don_vi_items, doi_tuong_choices=DOI_TUONG_CHOICES)


def _fail(message, status, code=None, **extra):
    return jsonify({"success": False, "message": message, **({"code": code} if code else {}), **extra}), status


def _window_error(event):
    """Cùng quy tắc với giao diện (Event.checkin_state): kết thúc rồi vẫn check-in được đến CHECKIN_GRACE_HOURS sau;
    quá mốc đó chỉ admin thêm tay (POST /api/admin/events/<id>/checkins)."""
    state = event.checkin_state
    if state == "upcoming":
        return _fail("Sự kiện chưa bắt đầu, chưa thể check-in.", 400)
    if state == "closed":
        return _fail(f"Sự kiện đã kết thúc lúc {event.ended_label} và đã quá thời gian cho phép check-in "
                     f"(đến {event.checkin_deadline_label}). Vui lòng báo admin để thêm check-in thủ công.", 400)
    return None


def _walk_in_record(event_id, code):
    return (
        CheckinRecord.query.filter_by(event_id=event_id, patron_code=code, checkin_type=TYPE_WALK_IN)
        .filter(Registration.checkin_not_cancelled())
        .first()
    )


def _valid_new_code(code):
    """Mã nhận được cho check-in tại chỗ: cùng điều kiện với quay số (không khoảng trắng, tối đa 50 ký tự), không chứa
    dấu gạch chéo (mã nằm trong đường dẫn API của admin) và không phải chuỗi QR."""
    return bool(code) and len(code) <= 50 and not any(c.isspace() or c in "/\\" for c in code) and not looks_like_qr(code)


def _registration_from_qr(text, event_id):
    """(đăng ký, None) hoặc (None, phản hồi lỗi) cho một chuỗi QR."""
    token = parse_qr(text)
    if not token:
        return None, _fail(f"Mã QR không đọc được đúng. {SCANNER_HINT}", 400, "qr_invalid")
    registration = Registration.query.filter_by(qr_token=token).first()     # collation ascii_bin: đúng từng hoa/thường
    if not registration:
        return None, _fail(f"Mã QR không hợp lệ hoặc đã được thay bằng mã mới. {SCANNER_HINT}", 404, "qr_invalid")
    if registration.event_id != event_id:
        return None, _fail(f"Mã QR này của sự kiện khác: {registration.event.ten_su_kien}.", 400, "qr_wrong_event")
    if not registration.is_active:
        return None, _fail("Đăng ký của mã này đã bị hủy, mã QR không còn hiệu lực.", 400, "qr_cancelled")
    return registration, None


def _save_checkin(event_id, code, checkin_type, email=None, message=CHECKIN_SUCCESS_MESSAGE):
    """Ghi 1 lượt quét và trả phản hồi. `email` chỉ truyền ở form tại chỗ khi khác users.email.

    Chỉ INSERT 1 dòng, KHÔNG chặn quét trùng (dòng trùng được đánh dấu 'duplicate' lúc gửi chứng chỉ), không tạo chứng
    chỉ, không gửi email -- việc đó do admin bấm "Gửi chứng chỉ" (certificates/mailer.py). Giờ check-in luôn do server
    tạo theo giờ Việt Nam. checked_in_by = tài khoản đang đăng nhập."""
    record = CheckinRecord(
        event_id=event_id,
        patron_code=code,
        checked_in_by=get_current_admin().id,
        checkin_at=now_vn_naive(),
        cert_status="pending",
        checkin_type=checkin_type,
        email_override=email,
    )
    db.session.add(record)
    db.session.commit()

    # Nhận diện quét trùng SAU khi ghi: lượt quét "đầu tiên" là dòng sớm nhất (theo giờ, rồi theo id). Nếu dòng vừa ghi
    # không phải dòng đó thì đây là lần quét trùng. Làm sau khi ghi (thay vì kiểm tra trước) để 2 staff quét cùng
    # lúc vẫn nhất quán: dòng ghi sau luôn thấy dòng ghi trước, không ai bị bỏ sót cảnh báo.
    first = (
        CheckinRecord.query
        .filter_by(event_id=event_id, patron_code=code)
        .filter(Registration.checkin_not_cancelled())
        .order_by(CheckinRecord.checkin_at.asc(), CheckinRecord.id.asc())
        .first()
    )
    user = db.session.get(User, code)
    who = {"ma_cbsv": code, "ho_ten": user.ho_ten if user else "", "checkin_type": checkin_type}
    if first is not None and first.id != record.id:
        return jsonify({**_duplicate_payload(first, code, record.checkin_at), **who})
    return jsonify({"success": True, "already_checked_in": False, "message": message, **who})


def _event_from(payload):
    """(event, None) hoặc (None, phản hồi lỗi). Không mặc định event_id=1 khi thiếu: thiếu/sai là lỗi thay vì âm thầm
    check-in nhầm sự kiện."""
    try:
        event_id = int(payload.get("event_id"))
    except (TypeError, ValueError):
        return None, _fail("Thiếu hoặc sai event_id.", 400)
    event = db.session.get(Event, event_id)
    if not event:
        return None, _fail("Sự kiện không tồn tại.", 404)
    return event, None


@checkin_bp.post("/api/checkin")
@access(perm.CHECKIN_PERFORM)
@csrf_protect
def checkin():
    """Ô nhập nhận cả mã CB/SV lẫn chuỗi QR "EVQR1:<token>"."""
    payload = request.get_json(silent=True) or request.form
    text = (payload.get("ma_cbsv") or "").strip()
    if not text:
        return _fail("Vui lòng nhập mã CB/SV.", 400)
    event, error = _event_from(payload)
    if error:
        return error

    if looks_like_qr(text):
        registration, error = _registration_from_qr(text, event.id)
        if error:
            return error
    else:
        registration = Registration.active().filter_by(ma_cbsv=text, event_id=event.id).first()

    if registration:
        code = registration.ma_cbsv
        walk_in = _walk_in_record(event.id, code)        # đã vào tại chỗ rồi mới đăng ký: vẫn tính là tại chỗ
        checkin_type = TYPE_WALK_IN if walk_in else TYPE_PRE_REGISTERED
    else:
        cancelled = Registration.query.filter_by(ma_cbsv=text, event_id=event.id).first()
        if cancelled and cancelled.chan_dang_ky_lai:
            return _fail(f"Mã {text} chưa đăng ký được: đăng ký đã bị hủy và chặn. Vui lòng liên hệ ban tổ chức.",
                         404, "blocked")
        walk_in = _walk_in_record(event.id, text)        # quét lại người đã check-in tại chỗ: không cần đăng ký
        if not walk_in:
            return _fail(f"Mã {text} chưa đăng ký sự kiện này.", 404, "not_registered",
                         can_walk_in=_valid_new_code(text))
        code, checkin_type = walk_in.patron_code, TYPE_WALK_IN

    error = _window_error(event)
    if error:
        return error
    return _save_checkin(event.id, code, checkin_type)


@checkin_bp.post("/api/checkin/walk-in")
@access(perm.CHECKIN_PERFORM)
@csrf_protect
def walk_in_checkin():
    """Check-in tại chỗ cho người chưa đăng ký, staff bấm xác nhận. KHÔNG tạo đăng ký (không tính vào số đăng ký và số
    chỗ). Chưa có trong users thì tạo; có rồi thì KHÔNG ghi đè -- email nhập khác lưu vào email_override của lượt này."""
    payload = request.get_json(silent=True) or {}
    values = {key: str(payload.get(key) or "").strip() for key in ("ma_cbsv", "ho_ten", "email", "chuc_vu", "don_vi_id")}
    code, ho_ten, chuc_vu = values["ma_cbsv"], values["ho_ten"], values["chuc_vu"]
    email = values["email"].lower()
    event, error = _event_from(payload)
    if error:
        return error
    if not all(values.values()):
        return _fail("Vui lòng nhập đầy đủ họ tên, mã CB/SV, email, đơn vị và đối tượng.", 400)
    if not _valid_new_code(code):
        return _fail("Mã CB/SV không hợp lệ (tối đa 50 ký tự, không có khoảng trắng hay dấu gạch chéo).", 400)
    if len(ho_ten) > 255 or any(c.isdigit() for c in ho_ten):
        return _fail("Họ tên không được chứa chữ số và tối đa 255 ký tự.", 400)
    if len(email) > 255 or not EMAIL_PATTERN.match(email):
        return _fail("Email không hợp lệ.", 400)
    if chuc_vu not in DOI_TUONG_CHOICES:
        return _fail("Vui lòng chọn đối tượng: cán bộ, sinh viên hay ngoài trường.", 400)
    problem = school_email_error(chuc_vu, email)
    if problem:
        return _fail(problem, 400)
    don_vi = DonVi.query.filter_by(id=int(values["don_vi_id"]), is_active=True).first() \
        if values["don_vi_id"].isdigit() else None
    if not don_vi:
        return _fail("Đơn vị không hợp lệ.", 400)

    registration = Registration.query.filter_by(ma_cbsv=code, event_id=event.id).first()
    if registration and not registration.is_active and registration.chan_dang_ky_lai:
        return _fail(BLOCKED_MESSAGE, 403, "blocked")
    error = _window_error(event)
    if error:
        return error
    if registration and registration.is_active:          # vừa đăng ký xong trong lúc staff đang nhập
        return _save_checkin(event.id, registration.ma_cbsv,
                             TYPE_WALK_IN if _walk_in_record(event.id, code) else TYPE_PRE_REGISTERED)

    user = db.session.get(User, code)
    if not user:
        db.session.add(User(ma_cbsv=code, ho_ten=ho_ten, don_vi_id=don_vi.id, chuc_vu=chuc_vu, email=email,
                            created_at=datetime.utcnow()))
        try:
            db.session.commit()
        except IntegrityError:          # 2 staff cùng tạo 1 mã: dùng dòng của người tạo trước
            db.session.rollback()
        user = db.session.get(User, code)
    code = user.ma_cbsv
    override = email if email != (user.email or "").strip().lower() else None
    return _save_checkin(event.id, code, TYPE_WALK_IN, email=override,
                         message="Đã check-in tại chỗ. Chứng chỉ sẽ được gửi qua email sau sự kiện.")
