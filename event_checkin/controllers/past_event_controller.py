"""Nhập bổ sung sự kiện đã tổ chức ngoài hệ thống, kèm số người đăng ký (quyền event.manage: admin, super_admin).
Số liệu được cộng vào API KPI (utils/kpi_totals.year_totals)."""
import re
from datetime import date, datetime, time, timedelta

from flask import Blueprint, jsonify, render_template, request
from sqlalchemy import func

from event_checkin import permissions as perm
from event_checkin.access import access, get_current_admin
from event_checkin.audit import log_action
from event_checkin.models import db
from event_checkin.models.event import Event
from event_checkin.models.past_event import PastEvent
from event_checkin.utils.kpi_totals import MAX_YEAR, MIN_YEAR, current_report_year, system_totals, year_range
from event_checkin.utils.timezone import now_vn_naive

past_event_bp = Blueprint("past_event", __name__)
CO_SO_CHOICES = ("Linh Xuân", "Sài Gòn", "Khác")
MAX_REGISTRATIONS = 100000


def _error(message, status=400):
    return jsonify({"success": False, "message": message}), status


def _payload(row):
    return {
        "id": row.id, "ten_su_kien": row.ten_su_kien, "ngay": row.ngay.isoformat(), "co_so": row.co_so or "",
        "so_dang_ky": row.so_dang_ky, "ghi_chu": row.ghi_chu or "", "created_by": row.created_by or "",
    }


def _parse(payload, current_id=None):
    """(giá trị hợp lệ, None) hoặc (None, thông báo lỗi)."""
    name = str(payload.get("ten_su_kien") or "").strip()
    if not name or len(name) > 255:
        return None, "Nhập tên sự kiện (tối đa 255 ký tự)."
    try:
        day = date.fromisoformat(str(payload.get("ngay") or ""))
    except ValueError:
        return None, "Chọn ngày tổ chức."
    if day > now_vn_naive().date():
        return None, "Chỉ nhập sự kiện đã tổ chức (ngày không được ở tương lai)."
    if day.year < MIN_YEAR:
        return None, "Ngày tổ chức không hợp lệ."
    raw = str(payload.get("so_dang_ky", "")).strip()
    if not re.fullmatch(r"[0-9]{1,6}", raw) or int(raw) > MAX_REGISTRATIONS:
        return None, f"Số người đăng ký phải là số nguyên từ 0 đến {MAX_REGISTRATIONS}."
    co_so = str(payload.get("co_so") or "").strip()
    if co_so and co_so not in CO_SO_CHOICES:
        return None, "Cơ sở không hợp lệ."
    note = str(payload.get("ghi_chu") or "").strip()
    if len(note) > 500:
        return None, "Ghi chú tối đa 500 ký tự."

    # Chặn đếm trùng: cùng tên + cùng ngày đã có trong danh sách bổ sung hoặc đã có trên hệ thống.
    duplicate = PastEvent.query.filter(func.lower(PastEvent.ten_su_kien) == name.lower(), PastEvent.ngay == day)
    if current_id:
        duplicate = duplicate.filter(PastEvent.id != current_id)
    if duplicate.first():
        return None, "Sự kiện này (cùng tên, cùng ngày) đã được nhập bổ sung rồi."
    start = datetime.combine(day, time.min)
    if Event.query.filter(func.lower(Event.ten_su_kien) == name.lower(),
                          Event.ngay_bat_dau >= start, Event.ngay_bat_dau < start + timedelta(days=1)).first():
        return None, "Sự kiện này đã có trên hệ thống (đã được đếm tự động), không cần nhập bổ sung."
    return {"ten_su_kien": name, "ngay": day, "co_so": co_so or None, "so_dang_ky": int(raw), "ghi_chu": note or None}, None


@past_event_bp.get("/admin/su-kien-bo-sung")
@access(perm.EVENT_MANAGE)
def past_events_page():
    return render_template("admin/past_events.html", co_so_choices=CO_SO_CHOICES,
                           current_year=current_report_year(), today=now_vn_naive().date().isoformat())


@past_event_bp.get("/api/admin/su-kien-bo-sung")
@access(perm.EVENT_MANAGE)
def list_past_events():
    raw = request.args.get("nam", "").strip()
    if raw and (not re.fullmatch(r"\d{4}", raw) or not MIN_YEAR <= int(raw) <= MAX_YEAR):
        return _error("Năm không hợp lệ.")
    year = int(raw) if raw else current_report_year()
    start, end = year_range(year)
    rows = PastEvent.query.filter(PastEvent.ngay >= start, PastEvent.ngay <= end) \
        .order_by(PastEvent.ngay.desc(), PastEvent.id.desc()).all()
    system_events, system_registrations = system_totals(year)
    return jsonify({"success": True, "data": [_payload(r) for r in rows], "totals": {
        "nam": year,
        "he_thong": {"su_kien": system_events, "dang_ky": system_registrations},
        "bo_sung": {"su_kien": len(rows), "dang_ky": sum(r.so_dang_ky for r in rows)},
    }})


@past_event_bp.post("/api/admin/su-kien-bo-sung")
@access(perm.EVENT_MANAGE)
def create_past_event():
    values, message = _parse(request.get_json(silent=True) or {})
    if message:
        return _error(message)
    row = PastEvent(created_by=get_current_admin().username, **values)
    db.session.add(row)
    db.session.commit()
    log_action("past_event.create", "past_event", row.id, _payload(row))
    return jsonify({"success": True, "message": "Đã thêm sự kiện.", "data": _payload(row)})


@past_event_bp.post("/api/admin/su-kien-bo-sung/<int:row_id>")
@access(perm.EVENT_MANAGE)
def update_past_event(row_id):
    row = db.get_or_404(PastEvent, row_id)
    values, message = _parse(request.get_json(silent=True) or {}, current_id=row.id)
    if message:
        return _error(message)
    for key, value in values.items():
        setattr(row, key, value)
    db.session.commit()
    log_action("past_event.update", "past_event", row.id, _payload(row))
    return jsonify({"success": True, "message": "Đã lưu.", "data": _payload(row)})


@past_event_bp.post("/api/admin/su-kien-bo-sung/<int:row_id>/delete")
@access(perm.EVENT_MANAGE)
def delete_past_event(row_id):
    row = db.get_or_404(PastEvent, row_id)
    detail = _payload(row)
    db.session.delete(row)
    db.session.commit()
    log_action("past_event.delete", "past_event", row_id, detail)
    return jsonify({"success": True, "message": "Đã xóa sự kiện bổ sung."})
