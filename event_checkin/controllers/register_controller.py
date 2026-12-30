import re
from datetime import datetime, timedelta

from flask import Blueprint, abort, current_app, jsonify, render_template, request, url_for
from sqlalchemy import and_, func, or_
from sqlalchemy.exc import IntegrityError

from event_checkin import permissions as perm
from event_checkin.access import access
from event_checkin.audit import client_ip, log_action
from event_checkin.models import db
from event_checkin.models.don_vi import DonVi
from event_checkin.models.event import Event
from event_checkin.models.registration import STATUS_ACTIVE, Registration
from event_checkin.models.user import User
from event_checkin.utils import calendar_links, home_banner, seasonal_effects
from event_checkin.utils.email_rules import EMAIL_PATTERN, school_email_error
from event_checkin.utils.event_content import load_public_content
from event_checkin.utils.event_image import event_image
from event_checkin.utils.rate_limit import PerIpRateLimiter
from event_checkin.utils.ticket import build_ticket, queue_confirmation_email
from event_checkin.utils.timezone import now_vn_naive


register_bp = Blueprint("register", __name__)
PHONE_PATTERN = re.compile(r"^\d{9,11}$")
QUESTION_MAX_LENGTH = 1000
CRLF, CR, LF = chr(13) + chr(10), chr(13), chr(10)  # chuẩn hoá xuống dòng của câu hỏi về LF
MONTH_GROUPS_PER_PAGE = 3
CO_SO_CHOICES = ("Linh Xuân", "Sài Gòn", "Khác")
BLOCKED_MESSAGE = "Mã này không thể đăng ký sự kiện này. Vui lòng liên hệ ban tổ chức."
DOI_TUONG_CHOICES = ("Cán bộ", "Sinh viên", "Ngoài trường")   # ô "Đối tượng" ở form đăng ký (lưu vào users.chuc_vu)
RATE_LIMITED_MESSAGE = "Bạn thao tác quá nhanh, vui lòng thử lại sau 1 phút"
# Ô bẫy (honeypot) trong form đăng ký: người dùng thật không thấy (ẩn bằng CSS .hp-field), bot tự điền mọi ô thì điền
# cả ô này. Tên ô cố ý không giống "website"/"url" để trình duyệt không tự điền.
HONEYPOT_FIELD = "ghi_chu_noi_bo"
register_limiter = PerIpRateLimiter()
# Dải lịch tuần (GET, công khai, không dữ liệu cá nhân): dùng mức PUBLIC_API_RATE_LIMIT, bộ đếm riêng để không ăn vào hạn mức nhúng.
week_limiter = PerIpRateLimiter()
OG_DESCRIPTION_MAX = 160
OG_DEFAULT_DESCRIPTION = "Xem thông tin và đăng ký tham gia sự kiện."


def _hero_date_text(event):
    """Ngày hiển thị trên thẻ sự kiện nổi bật: 18/12/2026, hoặc 18/12 – 19/12/2026 nếu kéo dài nhiều ngày."""
    start, end = event.ngay_bat_dau, event.ngay_ket_thuc
    if end and end.date() != start.date():
        return f"{start.strftime('%d/%m')} – {end.strftime('%d/%m/%Y')}"
    return start.strftime("%d/%m/%Y")


HERO_LIMIT = 3
HERO_LABEL = "SỰ KIỆN NỔI BẬT"
HERO_LABEL_PAST = "SỰ KIỆN VỪA QUA"


def _hero_events():
    """Banner trang chủ (tối đa 3 sự kiện), ưu tiên: đang diễn ra > sắp diễn ra (gần nhất trước) > đã kết thúc (mới
    nhất trước). Sự kiện đã kết thúc CHỈ hiện khi không có sự kiện nào đang hoặc sắp diễn ra (xem _hero_label).
    Trạng thái tính theo giờ Việt Nam (now_vn_naive), cùng quy tắc với Event.computed_status."""
    now = now_vn_naive()
    # Thêm id để 2 sự kiện trùng giờ bắt đầu vẫn có thứ tự cố định giữa các lần tải trang.
    ongoing = (Event.query.filter(Event.ngay_bat_dau <= now, Event.ngay_ket_thuc >= now)
               .order_by(Event.ngay_bat_dau.asc(), Event.id.asc()).limit(HERO_LIMIT).all())
    upcoming = (Event.query.filter(Event.ngay_bat_dau > now)
                .order_by(Event.ngay_bat_dau.asc(), Event.id.asc()).limit(HERO_LIMIT).all())
    events = (ongoing + upcoming)[:HERO_LIMIT]
    if not events:
        events = (Event.query.filter(Event.ngay_ket_thuc < now)
                  .order_by(Event.ngay_bat_dau.desc(), Event.id.desc()).limit(HERO_LIMIT).all())
    result = []
    for event in events:
        info = _detail_info(event)
        slots = None
        if event.so_luong_toi_da and event.computed_status != "ended":
            left = max(event.so_luong_toi_da - event.registration_count, 0)
            slots = f"Còn {left} chỗ" if left else "Đã hết chỗ"
        result.append({
            "id": event.id,
            # Ô ngày trên thẻ banner (ngày bắt đầu): thứ, số ngày, tháng; nhiều ngày thì dòng giờ ghi cả khoảng
            "weekday": WEEKDAYS_VI[event.ngay_bat_dau.weekday()],
            "day": event.ngay_bat_dau.day,
            "month": f"Tháng {event.ngay_bat_dau.month}",
            "time_text": info["range"] or info["time"],
            "slots": slots,
            "title": event.ten_su_kien,
            "hinh": event.hinh,  # ảnh hiển thị: xem _event_media.html (ảnh mặc định nếu trống)
            "link": url_for("register.event_register", event_id=event.id),
            "status": event.computed_status,
            "date_text": _hero_date_text(event),
            "co_so": event.co_so or "",
            # Cơ sở "Khác" thì hiện địa điểm cụ thể (nếu có), không có thì để trống để ẩn dòng
            "place": (event.dia_diem or "").strip() if event.co_so == "Khác" else (event.co_so or ""),
        })
    return result


def _hero_label(hero_events):
    """Nhãn trên khung nổi bật: toàn sự kiện đã kết thúc thì là "SỰ KIỆN VỪA QUA"."""
    if hero_events and all(item["status"] == "ended" for item in hero_events):
        return HERO_LABEL_PAST
    return HERO_LABEL


def _seasonal_effect():
    """Hiệu ứng theo mùa của trang chủ. Chỉ là trang trí: lỗi gì cũng bỏ qua, trang chủ vẫn phải mở."""
    try:
        return seasonal_effects.active_key()
    except Exception:  # noqa: BLE001
        db.session.rollback()
        current_app.logger.exception("Không đọc được cài đặt hiệu ứng theo mùa")
        return None


def _month_select_options():
    """[(value, label), ...] cho <select> lọc theo tháng ở thanh tìm kiếm --
    value dạng "nam-thang" (vd "2026-9"), luôn kèm năm trong label để rõ ràng
    (khác với label khối tháng ngoài danh sách, chỉ ẩn năm khi không cần)."""
    return [(f"{nam}-{thang}", f"Tháng {thang}/{nam}") for nam, thang in _distinct_month_keys()]


def _group_events_by_month(events):
    """Gom 1 danh sách Event (đã lọc + sắp xếp sẵn) thành các khối theo tháng,
    giữ nguyên thứ tự xuất hiện -- dùng cho kết quả tìm kiếm/lọc (không phân
    trang theo tháng như _month_groups_page, vì đây đã là toàn bộ kết quả khớp)."""
    groups_by_key = {}
    order = []
    for event in events:
        key = (event.nam, event.thang)
        if key not in groups_by_key:
            groups_by_key[key] = []
            order.append(key)
        groups_by_key[key].append(event)

    return [
        {
            "nam": nam,
            "thang": thang,
            "label": f"Tháng {thang}/{nam}",
            "events": groups_by_key[(nam, thang)],
        }
        for nam, thang in order
    ]


def _get_or_create_don_vi(ten_don_vi):
    ten_don_vi = (ten_don_vi or "").strip()
    if not ten_don_vi:
        return None
    don_vi = DonVi.query.filter_by(ten_don_vi=ten_don_vi).first()
    if not don_vi:
        don_vi = DonVi(ten_don_vi=ten_don_vi, is_active=True)
        db.session.add(don_vi)
        db.session.flush()
    return don_vi


def _distinct_month_keys():
    """(nam, thang) pairs that have at least one event, newest month first. Kept as
    its own lightweight query so paging through months never has to load every
    event just to find out which months exist.
    """
    rows = (
        db.session.query(Event.nam, Event.thang)
        .distinct()
        .order_by(Event.nam.desc(), Event.thang.desc())
        .all()
    )
    return [(row[0], row[1]) for row in rows]


def _month_groups_page(offset, limit=MONTH_GROUPS_PER_PAGE):
    """Returns (groups, next_offset, has_more) for the `limit` non-empty months
    starting at `offset` (both counted in "months that actually have events", not
    events or fixed calendar months -- an empty month is never counted or fetched).
    Months are newest-first; events within a month are ordered by ngay_bat_dau
    ascending. Only the events belonging to the requested page of months are
    queried, never the whole table.
    """
    month_keys = _distinct_month_keys()
    page_keys = month_keys[offset:offset + limit]
    next_offset = offset + len(page_keys)
    has_more = next_offset < len(month_keys)

    events_by_key = {}
    if page_keys:
        conditions = [and_(Event.nam == nam, Event.thang == thang) for nam, thang in page_keys]
        # Mới nhất lên trên, khớp với chiều sắp xếp của khối tháng (tháng mới
        # nhất cũng ở trên) -- sự kiện vừa tạo/diễn ra muộn hơn trong tháng
        # không bị chìm xuống dưới các sự kiện cũ hơn cùng tháng.
        page_events = Event.query.filter(or_(*conditions)).order_by(Event.ngay_bat_dau.desc()).all()
        for event in page_events:
            events_by_key.setdefault((event.nam, event.thang), []).append(event)

    groups = [
        {
            "nam": nam,
            "thang": thang,
            "label": f"Tháng {thang}/{nam}",     # luôn kèm năm: Tháng 12/2026
            "events": events_by_key.get((nam, thang), []),
        }
        for nam, thang in page_keys
    ]
    return groups, next_offset, has_more


@register_bp.get("/")
@access(perm.PUBLIC)
def index():
    event_groups, next_offset, has_more = _month_groups_page(0)
    don_vi_items = DonVi.query.filter_by(is_active=True).order_by(DonVi.ten_don_vi.asc()).all()
    hero_events = _hero_events()
    return render_template(
        "register/index.html",
        event_groups=event_groups,
        next_offset=next_offset,
        has_more=has_more,
        selected_event=None,
        don_vi_items=don_vi_items,
        hero_events=hero_events,
        home_banner=home_banner.current(),
        hero_label=_hero_label(hero_events),
        month_options=_month_select_options(),
        co_so_choices=CO_SO_CHOICES,
        seasonal_effect=_seasonal_effect(),
    )


@register_bp.get("/events/<int:event_id>/register")
@access(perm.PUBLIC)
def event_register(event_id):
    event = Event.query.get_or_404(event_id)
    if not calendar_links.event_is_public(event):
        abort(404)
    don_vi_items = DonVi.query.filter_by(is_active=True).order_by(DonVi.ten_don_vi.asc()).all()
    return render_template(
        "register/index.html",
        selected_event=event,
        don_vi_items=don_vi_items,
        content=load_public_content(event),
        multi_day=event.ngay_bat_dau.date() != event.ngay_ket_thuc.date(),
        info=_detail_info(event),
        reg_info=_registration_info(event),
        og=_open_graph(event),
        calendar_ok=calendar_links.calendar_available(event),
        google_calendar_url=calendar_links.google_calendar_url(event) if calendar_links.calendar_available(event) else None,
    )


def _short_text(text, limit=OG_DESCRIPTION_MAX):
    text = " ".join((text or "").split())
    if len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + "\u2026"


WEEKDAYS_VI = ("Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm", "Thứ Sáu", "Thứ Bảy", "Chủ nhật")


def _weekday_date(value):
    """'Thứ Bảy, 26/12/2026' (thứ theo lịch, không phụ thuộc ngôn ngữ máy chủ)."""
    return f"{WEEKDAYS_VI[value.weekday()]}, {value:%d/%m/%Y}"


def _detail_info(event):
    """Khối thông tin dưới tên sự kiện: mỗi ý một dòng (ngày, giờ, địa điểm). Dòng không có dữ liệu thì None (template ẩn).
    Cùng ngày: dòng ngày + dòng giờ, không lặp ngày. Nhiều ngày: một dòng '07:00 ngày 26/12 – 17:00 ngày 27/12/2026'."""
    start, end = event.ngay_bat_dau, event.ngay_ket_thuc
    date_line = time_line = range_line = None
    if start:
        if end and end.date() != start.date():
            if start.year == end.year:
                range_line = f"{start:%H:%M} ngày {start:%d/%m} – {end:%H:%M} ngày {end:%d/%m/%Y}"
            else:
                range_line = f"{start:%H:%M} ngày {start:%d/%m/%Y} – {end:%H:%M} ngày {end:%d/%m/%Y}"
        else:
            date_line = _weekday_date(start)
            time_line = f"{start:%H:%M}" if not end or end == start else f"{start:%H:%M} – {end:%H:%M}"
    place = ", ".join(part.strip() for part in (event.dia_diem, event.co_so) if part and part.strip())
    return {"date": date_line, "time": time_line, "range": range_line, "place": place or None}


def _registration_info(event):
    """Thông tin đăng ký ở đầu khung form: hạn đóng (hoặc giờ mở nếu chưa mở) + số chỗ còn / số người đã đăng ký."""
    def stamp(value):
        return f"{value:%H:%M}, {_weekday_date(value).replace(',', '', 1)}"      # '07:00, Thứ Bảy 26/12/2026'

    now = now_vn_naive()
    deadline = opens = None
    if event.thoi_gian_mo_dang_ky and now < event.thoi_gian_mo_dang_ky:
        opens = f"Mở đăng ký lúc {stamp(event.thoi_gian_mo_dang_ky)}"
    elif event.thoi_gian_dong_dang_ky:
        deadline = f"Hạn đăng ký: {stamp(event.thoi_gian_dong_dang_ky)}"
    manual = event.manual_registration_count
    count = event.registration_count
    slots = None
    if manual is not None:
        slots = f"Số người đăng ký: {count}"
    elif event.so_luong_toi_da:
        slots = f"Còn {max(event.so_luong_toi_da - count, 0)}/{event.so_luong_toi_da} chỗ"
    elif count > 0:
        slots = f"Đã có {count} người đăng ký"
    return {"deadline": deadline, "opens": opens, "slots": slots}


def _open_graph(event):
    """Thẻ Open Graph cho trang chi tiết (mô tả lấy từ mo_ta; ảnh dùng link tuyệt đối)."""
    image = event_image(event)
    image_url = image["url"]
    if image["is_default"]:
        image_url = url_for("static", filename="images/logo.png")
    return {
        "title": event.ten_su_kien,
        "description": _short_text(event.mo_ta) or OG_DEFAULT_DESCRIPTION,
        "image": calendar_links.absolute_url(image_url),
        "url": calendar_links.event_page_url(event),
    }


@register_bp.get("/api/events/month-groups")
@access(perm.PUBLIC)
def events_month_groups():
    try:
        offset = int(request.args.get("offset", 0))
    except (TypeError, ValueError):
        offset = 0
    offset = max(offset, 0)

    groups, next_offset, has_more = _month_groups_page(offset)
    html = render_template("register/_month_groups.html", event_groups=groups)
    return jsonify({
        "success": True,
        "data": {
            "html": html,
            "next_offset": next_offset,
            "has_more": has_more,
        },
    })


def _parse_day(value):
    """"YYYY-MM-DD" -> date, giá trị sai thì None (bỏ qua bộ lọc, không báo lỗi)."""
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return None


def _monday_of(day):
    return day - timedelta(days=day.weekday())          # tuần bắt đầu từ thứ Hai


def _bounds(first_day, next_day):
    """[00:00 của first_day, 00:00 của next_day) dưới dạng datetime không múi giờ (giờ VN, cùng kiểu với DB)."""
    return (datetime.combine(first_day, datetime.min.time()), datetime.combine(next_day, datetime.min.time()))


def _day_bounds(value):
    day = _parse_day(value)
    return _bounds(day, day + timedelta(days=1)) if day else None


def _quick_bounds(kind):
    """"week" = thứ Hai..Chủ nhật của tuần hiện tại, "month" = tháng hiện tại (theo giờ Việt Nam). Khác -> None."""
    today = now_vn_naive().date()
    if kind == "week":
        monday = _monday_of(today)
        return _bounds(monday, monday + timedelta(days=7))
    if kind == "month":
        first = today.replace(day=1)
        following = (first + timedelta(days=32)).replace(day=1)
        return _bounds(first, following)
    return None


@register_bp.get("/api/events/week")
@access(perm.PUBLIC)
def events_week():
    """Dải lịch tuần ở trang chủ: 7 ngày thứ Hai..Chủ nhật của tuần chứa ?start=YYYY-MM-DD (bỏ trống/sai = tuần hiện
    tại), mỗi ngày có số sự kiện diễn ra trong ngày đó (sự kiện nhiều ngày tính cho từng ngày)."""
    if not week_limiter.allow(client_ip() or "?", current_app.config["PUBLIC_API_RATE_LIMIT"]):
        response = jsonify({"success": False, "message": RATE_LIMITED_MESSAGE})
        response.status_code = 429
        response.headers["Retry-After"] = "60"
        response.headers["Cache-Control"] = "no-store"
        return response
    today = now_vn_naive().date()
    anchor = _parse_day((request.args.get("start") or "").strip()) or today
    monday = _monday_of(anchor)
    first, following = _bounds(monday, monday + timedelta(days=7))
    spans = (db.session.query(Event.ngay_bat_dau, Event.ngay_ket_thuc)
             .filter(Event.ngay_bat_dau < following, Event.ngay_ket_thuc >= first).all())
    days = []
    for offset in range(7):
        day = monday + timedelta(days=offset)
        day_start, day_end = _bounds(day, day + timedelta(days=1))
        days.append({
            "date": day.isoformat(),
            "day": day.day,
            "month": day.month,
            "weekday": offset,                           # 0 = thứ Hai ... 6 = Chủ nhật
            "is_today": day == today,
            "count": sum(1 for begin, end in spans if begin < day_end and end >= day_start),
        })
    return jsonify({"success": True, "data": {
        "start": monday.isoformat(),
        "end": (monday + timedelta(days=6)).isoformat(),
        "prev": (monday - timedelta(days=7)).isoformat(),
        "next": (monday + timedelta(days=7)).isoformat(),
        "today": today.isoformat(),
        "days": days,
    }})


@register_bp.get("/api/events/search")
@access(perm.PUBLIC)
def search_events():
    """Lọc sự kiện theo từ khoá + tháng + cơ sở + trạng thái -- trả về TOÀN BỘ
    kết quả khớp (không phân trang) vì đây là tìm kiếm chủ động, khác với
    /api/events/month-groups (cuộn dần theo tháng cho danh sách mặc định)."""
    q = (request.args.get("q") or "").strip()
    month = (request.args.get("month") or "all").strip()
    co_so = (request.args.get("co_so") or "all").strip()
    status = (request.args.get("status") or "all").strip()
    day = (request.args.get("day") or "").strip()
    quick = (request.args.get("range") or "").strip()

    query = Event.query
    if q:
        query = query.filter(Event.ten_su_kien.ilike(f"%{q}%"))
    if co_so != "all":
        query = query.filter(Event.co_so == co_so)
    if month != "all":
        try:
            nam_str, thang_str = month.split("-", 1)
            query = query.filter(Event.nam == int(nam_str), Event.thang == int(thang_str))
        except ValueError:
            pass

    # Ngày cụ thể (bấm ngày ở dải lịch) hoặc "tuần này"/"tháng này" (tính theo giờ VN, tuần bắt đầu từ thứ Hai): lấy mọi
    # sự kiện CÓ DIỄN RA trong khoảng đó (sự kiện nhiều ngày tính nếu chồng lên khoảng). Ngày được ưu tiên hơn range.
    bounds = _day_bounds(day) if day else (_quick_bounds(quick) if quick else None)
    if bounds:
        query = query.filter(Event.ngay_bat_dau < bounds[1], Event.ngay_ket_thuc >= bounds[0])

    events = query.order_by(Event.nam.desc(), Event.thang.desc(), Event.ngay_bat_dau.desc()).all()

    # computed_status là property tính từ giờ hiện tại, không phải cột DB nên
    # phải lọc ở Python sau khi query, không thể đưa vào .filter() ở trên.
    if status != "all":
        events = [event for event in events if event.computed_status == status]

    groups = _group_events_by_month(events)
    html = render_template("register/_month_groups.html", event_groups=groups)
    return jsonify({"success": True, "data": {"html": html, "count": len(events)}})


@register_bp.get("/api/lookup/<ma_cbsv>")
@access(perm.PATRON_LOOKUP)
def lookup(ma_cbsv):
    ma_cbsv = (ma_cbsv or "").strip()
    user = User.query.filter_by(ma_cbsv=ma_cbsv).first()
    if not user:
        return jsonify({"success": False, "message": f"Không tìm thấy mã {ma_cbsv}."}), 404
    # API công khai (không cần đăng nhập): chỉ trả họ tên + đơn vị để tự điền form
    # đăng ký. KHÔNG trả email/số điện thoại/chức vụ -- nếu không, ai cũng có thể dò
    # lần lượt mã SV để thu thập thông tin liên lạc của sinh viên.
    return jsonify({"success": True, "data": {
        "ho_ten": user.ho_ten,
        "don_vi_id": user.don_vi_id,
        "don_vi": user.ten_don_vi,
    }})


@register_bp.get("/api/events")
@access(perm.PUBLIC)
def public_events():
    events = Event.query.order_by(Event.ngay_bat_dau.desc()).all()
    return jsonify({
        "success": True,
        "data": [
            {
                "id": event.id,
                "ten_su_kien": event.ten_su_kien,
                "hinh": event.hinh,
                "hinh_url": url_for("static", filename=event.hinh) if event.hinh else None,
                "dia_diem": event.dia_diem,
                "trang_thai": event.computed_status,
                "can_register": event.is_registration_open,
                "ngay_bat_dau": event.ngay_bat_dau.isoformat() if event.ngay_bat_dau else None,
                "ngay_ket_thuc": event.ngay_ket_thuc.isoformat() if event.ngay_ket_thuc else None,
                "thoi_gian_mo_dang_ky": event.thoi_gian_mo_dang_ky.isoformat() if event.thoi_gian_mo_dang_ky else None,
                "thoi_gian_dong_dang_ky": event.thoi_gian_dong_dang_ky.isoformat() if event.thoi_gian_dong_dang_ky else None,
            }
            for event in events
        ],
    })


@register_bp.get("/api/don-vi")
@access(perm.PUBLIC)
def public_don_vi():
    items = DonVi.query.filter_by(is_active=True).order_by(DonVi.ten_don_vi.asc()).all()
    return jsonify({"success": True, "data": [item.to_dict() for item in items]})


@register_bp.post("/register")
@register_bp.post("/api/register")
@access(perm.PUBLIC)
def register():
    # Giới hạn theo IP thật (client_ip, sau ProxyFix) cho cả /register và /api/register -- đếm MỌI lần gửi
    if not register_limiter.allow(client_ip() or "?", current_app.config["REGISTER_RATE_LIMIT"]):
        response = jsonify({"success": False, "message": RATE_LIMITED_MESSAGE})
        response.status_code = 429
        response.headers["Retry-After"] = "60"
        return response

    payload = request.get_json(silent=True) or request.form
    if str(payload.get(HONEYPOT_FIELD) or "").strip():
        # Bot: giả vờ thành công (để bot không đổi cách), KHÔNG lưu gì, chỉ ghi nhật ký
        ho_ten_bot = str(payload.get("ho_ten") or "").strip()[:255]
        log_action("registration.honeypot", "event", str(payload.get("event_id") or "")[:20] or None, {
            "ma_cbsv": str(payload.get("ma_cbsv") or "")[:50], "ho_ten": ho_ten_bot,
            "email": str(payload.get("email") or "")[:255], "o_bay": str(payload.get(HONEYPOT_FIELD))[:200],
        }, username="(bot)")
        return jsonify({"success": True, "message": f"Đăng ký thành công cho {ho_ten_bot}."})
    ma_cbsv = (payload.get("ma_cbsv") or "").strip()
    ho_ten = (payload.get("ho_ten") or "").strip()
    don_vi_id = payload.get("don_vi_id")
    don_vi_text = (payload.get("don_vi") or "").strip()
    email = (payload.get("email") or "").strip().lower()
    event_id = int(payload.get("event_id") or 1)

    if not ma_cbsv or not ho_ten or not email:
        return jsonify({"success": False, "message": "Vui lòng nhập đầy đủ mã, họ tên và email."}), 400

    if not EMAIL_PATTERN.match(email):
        return jsonify({"success": False, "message": "Email không hợp lệ."}), 400

    chuc_vu = (payload.get("chuc_vu") or "").strip()
    if chuc_vu not in DOI_TUONG_CHOICES:
        return jsonify({"success": False, "message": "Vui lòng chọn đối tượng: cán bộ, sinh viên hay ngoài trường."}), 400

    email_problem = school_email_error(chuc_vu, email)
    if email_problem:
        return jsonify({"success": False, "message": email_problem}), 400

    if any(ch.isdigit() for ch in ho_ten):
        return jsonify({"success": False, "message": "Họ tên không được chứa chữ số."}), 400

    so_dien_thoai = (payload.get("so_dien_thoai") or "").strip()
    if so_dien_thoai and not PHONE_PATTERN.match(so_dien_thoai):
        return jsonify({"success": False, "message": "Số điện thoại không hợp lệ (chỉ gồm 9-11 chữ số)."}), 400

    event = Event.query.get(event_id)
    if not event:
        return jsonify({"success": False, "message": "Sự kiện không tồn tại."}), 404

    if not event.is_registration_open:
        return jsonify({"success": False, "message": event.registration_block_reason}), 400

    # Ô câu hỏi (tuỳ chọn, chỉ khi sự kiện bật): bỏ khoảng trắng thừa, chuẩn hoá xuống dòng, tối đa 1000 ký tự.
    # Trống thì lưu NULL. Sự kiện đang tắt công tắc thì bỏ qua giá trị gửi lên. Kiểm tra trước khi động tới
    # User/Registration để đăng ký bị từ chối không để lại tác dụng phụ nào.
    cau_hoi = None
    if event.cho_phep_cau_hoi:
        cau_hoi_raw = payload.get("cau_hoi")
        cau_hoi_text = (str(cau_hoi_raw).replace(CRLF, LF).replace(CR, LF).strip()) if cau_hoi_raw else ""
        if len(cau_hoi_text) > QUESTION_MAX_LENGTH:
            return jsonify({"success": False, "message": f"Câu hỏi tối đa {QUESTION_MAX_LENGTH} ký tự (hiện có {len(cau_hoi_text)})."}), 400
        cau_hoi = cau_hoi_text or None

    # Checked before touching User/Registration so a duplicate-registration attempt
    # (which is rejected below) never has the side effect of overwriting the
    # already-registered user's profile fields.
    existed = Registration.query.filter_by(ma_cbsv=ma_cbsv, event_id=event_id).first()
    if existed and existed.is_active:
        return jsonify({"success": False, "message": f"Mã {ma_cbsv} đã đăng ký sự kiện này."}), 409
    if existed and existed.chan_dang_ky_lai:
        # admin đã hủy đăng ký này và chặn đăng ký lại (đăng ký ảo) -- xem admin_controller.cancel_registrations
        return jsonify({"success": False, "message": BLOCKED_MESSAGE}), 403
    # Mỗi email chỉ dùng cho 1 mã trong cùng sự kiện (họ tên được trùng: người khác nhau có thể cùng tên).
    # Đăng ký đã bị admin hủy không tính.
    email_taken = (
        Registration.active()
        .join(User, User.ma_cbsv == Registration.ma_cbsv)
        .filter(Registration.event_id == event_id, Registration.ma_cbsv != ma_cbsv, func.lower(User.email) == email)
        .first()
    )
    if email_taken:
        return jsonify({"success": False, "message": "Email này đã được dùng để đăng ký sự kiện này với mã số khác."}), 409

    don_vi = None
    if don_vi_id:
        try:
            don_vi = DonVi.query.filter_by(id=int(don_vi_id), is_active=True).first()
        except (TypeError, ValueError):
            don_vi = None
        if not don_vi:
            return jsonify({"success": False, "message": "Đơn vị không hợp lệ."}), 400
    elif don_vi_text:
        don_vi = _get_or_create_don_vi(don_vi_text)
    elif DonVi.query.filter_by(is_active=True).first() is not None:
        # form có danh sách đơn vị thì bắt buộc chọn (không để trống / không tự lấy đơn vị mặc định)
        return jsonify({"success": False, "message": "Vui lòng chọn đơn vị."}), 400
    user = User.query.filter_by(ma_cbsv=ma_cbsv).first()
    now = datetime.utcnow()

    if not user:
        user = User(
            ma_cbsv=ma_cbsv,
            ho_ten=ho_ten,
            don_vi_id=don_vi.id if don_vi else None,
            chuc_vu=chuc_vu,
            so_dien_thoai=so_dien_thoai or None,
            email=email,
            created_at=now,
        )
        db.session.add(user)
    else:
        user.ho_ten = ho_ten or user.ho_ten
        user.email = email
        if don_vi:
            user.don_vi_id = don_vi.id
        if not user.chuc_vu:
            # mã đăng ký từ trước khi có ô "Đối tượng": chỉ điền khi còn trống, không ghi đè giá trị đã có
            user.chuc_vu = chuc_vu
        user.updated_at = now

    if event.so_luong_toi_da:
        # Khoá dòng sự kiện (SELECT ... FOR UPDATE) để các request đăng ký cùng
        # sự kiện xếp hàng lần lượt, rồi đếm lại khi đang giữ khoá -- nếu không,
        # 2 người đăng ký gần như cùng lúc vào chỗ cuối đều đọc được count cũ và
        # cùng lọt qua, vượt so_luong_toi_da. Phép đếm cũng phải là locking read
        # (FOR UPDATE): với REPEATABLE READ của InnoDB, SELECT thường vẫn đọc
        # snapshot cũ đã tạo từ đầu transaction, không thấy đăng ký vừa commit.
        db.session.query(Event.id).filter(Event.id == event_id).with_for_update().one()
        current_count = (
            db.session.query(func.count(Registration.id))
            .filter(Registration.event_id == event_id, Registration.trang_thai == STATUS_ACTIVE)  # đã hủy không chiếm chỗ
            .with_for_update()
            .scalar()
        )
        if current_count >= event.so_luong_toi_da:
            db.session.rollback()
            return jsonify({"success": False, "message": "Sự kiện đã đủ số lượng đăng ký."}), 400

    if existed:
        # Đã bị hủy trước đó (không chặn): dùng lại chính dòng cũ (UNIQUE mã + sự kiện), giờ và câu hỏi theo lần này
        registration = existed
        registration.mark_active()
        registration.thoi_gian_dang_ky = now
        registration.cau_hoi = cau_hoi
    else:
        registration = Registration(
            ma_cbsv=ma_cbsv,
            event_id=event_id,
            thoi_gian_dang_ky=now,
            cau_hoi=cau_hoi,
        )
        db.session.add(registration)
    registration.email = email
    try:
        db.session.commit()
    except IntegrityError:
        # Two submits for the same ma_cbsv+event_id landed at (almost) the same
        # time (e.g. a double-tap on the register button) -- the unique
        # constraint rejects the second insert; treat it as already-registered
        # instead of a 500, matching how checkin() handles the same race.
        db.session.rollback()
        return jsonify({"success": False, "message": f"Mã {ma_cbsv} đã đăng ký sự kiện này."}), 409

    if existed:
        log_action("registration.reregister", "event", event_id, {"ma_cbsv": ma_cbsv, "ten_su_kien": event.ten_su_kien},
                   username="(người đăng ký)")
    result = {
        "success": True,
        "message": f"Đăng ký thành công cho {user.ho_ten}.",
        "data": registration.to_dict(),
    }
    try:
        ticket, png = build_ticket(registration)
        result["phieu"] = ticket     # chỉ trả cho chính lần đăng ký này, không có URL công khai để xem lại
        queue_confirmation_email(current_app._get_current_object(), ticket, png)
    except Exception:  # đăng ký đã lưu: lỗi tạo QR/gửi thư không được biến thành "đăng ký thất bại"
        current_app.logger.exception("Không tạo được phiếu/email xác nhận cho đăng ký %s", registration.id)
    return jsonify(result)
