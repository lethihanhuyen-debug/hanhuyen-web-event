"""Kiểm tra và lưu nội dung mở rộng của sự kiện: chương trình, câu hỏi riêng, công tắc dùng bộ câu hỏi chung.

Nguyên tắc (xem controllers/admin_controller.create_event/update_event):
- Toàn bộ kiểm tra chạy TRƯỚC khi ghi; việc ghi dùng chung 1 transaction với sự kiện (lỗi ở đâu cũng rollback hết).
- Trường KHÔNG gửi lên = giữ nguyên; gửi danh sách rỗng = xóa hết; gửi danh sách = thay toàn bộ.
- Đổi ngày sự kiện làm chương trình hiện có rơi ra ngoài khoảng ngày thì báo lỗi rõ ràng, KHÔNG tự xóa dòng nào.
"""
from datetime import date, datetime, time

from event_checkin.models import db
from event_checkin.models.event_content import (
    FAQ_ANSWER_MAX,
    FAQ_QUESTION_MAX,
    MAX_FAQ_ITEMS,
    MAX_PROGRAM_ITEMS,
    PROGRAM_CONTENT_MAX,
    PROGRAM_SPEAKER_MAX,
    EventChuongTrinh,
    EventFaq,
    EventFaqSetting,
    FaqChung,
)


class ContentError(ValueError):
    """Lỗi dữ liệu nhập; str(error) là câu báo cho người dùng."""


def is_multi_day(start, end):
    return start.date() != end.date()


def _text(value):
    return str(value).strip() if value is not None else ""


def _parse_time(value, label):
    raw = _text(value)
    if not raw:
        return None
    for fmt in ("%H:%M", "%H:%M:%S"):
        try:
            return datetime.strptime(raw, fmt).time().replace(second=0, microsecond=0)
        except ValueError:
            continue
    raise ContentError(f"{label} không hợp lệ (định dạng giờ:phút, ví dụ 08:30).")


def _parse_date(value, label):
    raw = _text(value)
    if not raw:
        return None
    try:
        return datetime.strptime(raw[:10], "%Y-%m-%d").date()
    except ValueError:
        raise ContentError(f"{label} không hợp lệ.") from None


def _check_day(ngay, start, end, prefix):
    """Chương trình của sự kiện nhiều ngày: ngày bắt buộc và nằm trong khoảng ngày sự kiện."""
    if ngay is None:
        raise ContentError(f"{prefix}: sự kiện kéo dài nhiều ngày nên cần chọn ngày cho dòng này.")
    if not (start.date() <= ngay <= end.date()):
        raise ContentError(
            f"{prefix}: ngày {ngay.strftime('%d/%m/%Y')} nằm ngoài thời gian sự kiện "
            f"({start.strftime('%d/%m/%Y')} – {end.strftime('%d/%m/%Y')}). Hãy sửa dòng này hoặc ngày sự kiện."
        )


def parse_program(raw, start, end):
    """raw: danh sách dict từ JSON -> danh sách dict đã chuẩn hóa (đúng thứ tự gửi lên)."""
    if not isinstance(raw, list):
        raise ContentError("Chương trình không hợp lệ.")
    if len(raw) > MAX_PROGRAM_ITEMS:
        raise ContentError(f"Chương trình tối đa {MAX_PROGRAM_ITEMS} dòng.")
    multi = is_multi_day(start, end)
    items = []
    for index, row in enumerate(raw, start=1):
        prefix = f"Chương trình, dòng {index}"
        if not isinstance(row, dict):
            raise ContentError(f"{prefix}: dữ liệu không hợp lệ.")
        gio_bat_dau = _parse_time(row.get("gio_bat_dau"), f"{prefix}: giờ bắt đầu")
        if gio_bat_dau is None:
            raise ContentError(f"{prefix}: vui lòng nhập giờ bắt đầu.")
        gio_ket_thuc = _parse_time(row.get("gio_ket_thuc"), f"{prefix}: giờ kết thúc")
        if gio_ket_thuc is not None and gio_ket_thuc <= gio_bat_dau:
            raise ContentError(f"{prefix}: giờ kết thúc phải sau giờ bắt đầu.")
        noi_dung = _text(row.get("noi_dung"))
        if not noi_dung:
            raise ContentError(f"{prefix}: vui lòng nhập nội dung.")
        if len(noi_dung) > PROGRAM_CONTENT_MAX:
            raise ContentError(f"{prefix}: nội dung tối đa {PROGRAM_CONTENT_MAX} ký tự.")
        dien_gia = _text(row.get("dien_gia")) or None
        if dien_gia and len(dien_gia) > PROGRAM_SPEAKER_MAX:
            raise ContentError(f"{prefix}: diễn giả/phụ trách tối đa {PROGRAM_SPEAKER_MAX} ký tự.")
        ngay = None
        if multi:
            ngay = _parse_date(row.get("ngay"), f"{prefix}: ngày")
            _check_day(ngay, start, end, prefix)
        items.append(
            {"ngay": ngay, "gio_bat_dau": gio_bat_dau, "gio_ket_thuc": gio_ket_thuc, "noi_dung": noi_dung, "dien_gia": dien_gia}
        )
    return items


def parse_faq(raw, label="Câu hỏi", limit=MAX_FAQ_ITEMS):
    if not isinstance(raw, list):
        raise ContentError(f"{label} không hợp lệ.")
    if len(raw) > limit:
        raise ContentError(f"{label} tối đa {limit} câu.")
    items = []
    for index, row in enumerate(raw, start=1):
        prefix = f"{label}, câu {index}"
        if not isinstance(row, dict):
            raise ContentError(f"{prefix}: dữ liệu không hợp lệ.")
        cau_hoi = _text(row.get("cau_hoi"))
        tra_loi = _text(row.get("tra_loi"))
        if not cau_hoi:
            raise ContentError(f"{prefix}: vui lòng nhập câu hỏi.")
        if not tra_loi:
            raise ContentError(f"{prefix}: vui lòng nhập câu trả lời.")
        if len(cau_hoi) > FAQ_QUESTION_MAX:
            raise ContentError(f"{prefix}: câu hỏi tối đa {FAQ_QUESTION_MAX} ký tự.")
        if len(tra_loi) > FAQ_ANSWER_MAX:
            raise ContentError(f"{prefix}: câu trả lời tối đa {FAQ_ANSWER_MAX} ký tự.")
        items.append({"cau_hoi": cau_hoi, "tra_loi": tra_loi})
    return items


def _parse_bool(value):
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in ("1", "true", "on", "yes")


def validate_content(payload, start, end, event_id=None):
    """Kiểm tra phần nội dung của payload; trả dict chỉ chứa trường được gửi lên:
    {"chuong_trinh": [...], "faq_rieng": [...], "dung_faq_chung": bool}. Lỗi -> ContentError.
    Khi KHÔNG gửi chương trình mà ngày sự kiện thay đổi, chương trình đang lưu được kiểm tra lại với ngày mới."""
    result = {}
    if payload.get("chuong_trinh") is not None:
        result["chuong_trinh"] = parse_program(payload.get("chuong_trinh"), start, end)
    elif event_id is not None:
        _check_existing_program(event_id, start, end)
    if payload.get("faq_rieng") is not None:
        result["faq_rieng"] = parse_faq(payload.get("faq_rieng"), "Câu hỏi riêng")
    if payload.get("dung_faq_chung") is not None:
        result["dung_faq_chung"] = _parse_bool(payload.get("dung_faq_chung"))
    return result


def _check_existing_program(event_id, start, end):
    if not is_multi_day(start, end):
        return
    rows = (
        EventChuongTrinh.query.filter_by(event_id=event_id)
        .order_by(EventChuongTrinh.thu_tu, EventChuongTrinh.id)
        .all()
    )
    for index, row in enumerate(rows, start=1):
        _check_day(row.ngay, start, end, f"Chương trình, dòng {index}")


def apply_content(event_id, parsed):
    """Ghi vào session (KHÔNG commit). Thay toàn bộ danh sách khi trường có trong parsed."""
    if "chuong_trinh" in parsed:
        EventChuongTrinh.query.filter_by(event_id=event_id).delete(synchronize_session=False)
        for position, item in enumerate(parsed["chuong_trinh"]):
            db.session.add(EventChuongTrinh(event_id=event_id, thu_tu=position, **item))
    if "faq_rieng" in parsed:
        EventFaq.query.filter_by(event_id=event_id).delete(synchronize_session=False)
        for position, item in enumerate(parsed["faq_rieng"]):
            db.session.add(EventFaq(event_id=event_id, thu_tu=position, **item))
    if "dung_faq_chung" in parsed:
        setting = db.session.get(EventFaqSetting, event_id)
        if setting is None:
            db.session.add(EventFaqSetting(event_id=event_id, dung_chung=parsed["dung_faq_chung"]))
        else:
            setting.dung_chung = parsed["dung_faq_chung"]


def _fmt_time(value):
    return value.strftime("%H:%M") if value else None


def program_to_dict(row):
    return {
        "ngay": row.ngay.isoformat() if row.ngay else None,
        "gio_bat_dau": _fmt_time(row.gio_bat_dau),
        "gio_ket_thuc": _fmt_time(row.gio_ket_thuc),
        "noi_dung": row.noi_dung,
        "dien_gia": row.dien_gia,
    }


def load_admin_content(event_ids):
    """{event_id: {"chuong_trinh": [...], "faq_rieng": [...], "dung_faq_chung": bool}} cho form sửa (3 truy vấn)."""
    ids = list(event_ids)
    data = {i: {"chuong_trinh": [], "faq_rieng": [], "dung_faq_chung": False} for i in ids}
    if not ids:
        return data
    for row in (
        EventChuongTrinh.query.filter(EventChuongTrinh.event_id.in_(ids))
        .order_by(EventChuongTrinh.event_id, EventChuongTrinh.thu_tu, EventChuongTrinh.id)
        .all()
    ):
        data[row.event_id]["chuong_trinh"].append(program_to_dict(row))
    for row in (
        EventFaq.query.filter(EventFaq.event_id.in_(ids)).order_by(EventFaq.event_id, EventFaq.thu_tu, EventFaq.id).all()
    ):
        data[row.event_id]["faq_rieng"].append({"cau_hoi": row.cau_hoi, "tra_loi": row.tra_loi})
    for row in EventFaqSetting.query.filter(EventFaqSetting.event_id.in_(ids)).all():
        data[row.event_id]["dung_faq_chung"] = bool(row.dung_chung)
    return data


def load_public_content(event):
    """Nội dung hiển thị ở trang chi tiết: {"chuong_trinh": [(ngay, [dòng...])...], "faq": [...]} . Bảng chưa có
    (chưa chạy m011/lỗi DB) thì trả rỗng để trang vẫn mở được."""
    try:
        rows = (
            EventChuongTrinh.query.filter_by(event_id=event.id)
            .order_by(EventChuongTrinh.thu_tu, EventChuongTrinh.id)
            .all()
        )
        faq = [
            {"cau_hoi": r.cau_hoi, "tra_loi": r.tra_loi}
            for r in EventFaq.query.filter_by(event_id=event.id).order_by(EventFaq.thu_tu, EventFaq.id).all()
        ]
        setting = db.session.get(EventFaqSetting, event.id)
        if setting is not None and setting.dung_chung:
            faq += [
                {"cau_hoi": r.cau_hoi, "tra_loi": r.tra_loi}
                for r in FaqChung.query.order_by(FaqChung.thu_tu, FaqChung.id).all()
            ]
    except Exception:  # noqa: BLE001 - thiếu bảng không được làm hỏng trang chi tiết
        db.session.rollback()
        return {"chuong_trinh": [], "faq": []}
    multi = is_multi_day(event.ngay_bat_dau, event.ngay_ket_thuc)
    groups = []
    if multi:
        by_day = {}
        for row in rows:
            by_day.setdefault(row.ngay, []).append(program_to_dict(row))
        for day in sorted(by_day, key=lambda d: d or date.min):
            groups.append({"ngay": day, "dong": by_day[day]})
    elif rows:
        groups.append({"ngay": None, "dong": [program_to_dict(r) for r in rows]})
    return {"chuong_trinh": groups, "faq": faq}


def replace_shared_faq(items):
    """Thay toàn bộ bộ câu hỏi chung (items đã qua parse_faq); không commit."""
    FaqChung.query.delete(synchronize_session=False)
    now = datetime.utcnow()
    for position, item in enumerate(items):
        db.session.add(FaqChung(thu_tu=position, updated_at=now, **item))


def shared_faq_list():
    return [
        {"cau_hoi": r.cau_hoi, "tra_loi": r.tra_loi}
        for r in FaqChung.query.order_by(FaqChung.thu_tu, FaqChung.id).all()
    ]
