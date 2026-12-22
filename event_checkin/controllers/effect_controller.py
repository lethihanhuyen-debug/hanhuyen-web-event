"""Trang quản trị "Hiệu ứng theo mùa" (chỉ super_admin). Trang chủ lấy hiệu ứng đang bật ở register_controller."""
from flask import Blueprint, current_app, jsonify, render_template, request

from event_checkin import permissions as perm
from event_checkin.access import access
from event_checkin.audit import log_action
from event_checkin.models import db
from event_checkin.utils import seasonal_effects as effects

effect_bp = Blueprint("effects", __name__)


@effect_bp.app_context_processor
def season_theme():
    """Bảng màu của hiệu ứng đang bật, dùng cho MỌI trang (base.html). Chỉ là trang trí: lỗi gì cũng giữ màu gốc."""
    def colors():
        try:
            return dict(effects.declarations()).get(effects.active_key(), {}).get("mau")
        except Exception:  # noqa: BLE001
            db.session.rollback()
            current_app.logger.exception("Không đọc được màu theo mùa")
            return None

    return {"season_theme": colors}


def _state():
    active = effects.active_key()
    return [{"key": key, "name": declared.get("ten", key), "on": key == active}
            for key, declared in effects.declarations()]


@effect_bp.get("/admin/hieu-ung")
@access(perm.EFFECT_MANAGE)
def effects_page():
    return render_template("admin/hieu_ung.html")


@effect_bp.get("/api/admin/hieu-ung")
@access(perm.EFFECT_MANAGE)
def effects_status():
    return jsonify({"success": True, "data": _state()})


@effect_bp.put("/api/admin/hieu-ung")
@access(perm.EFFECT_MANAGE)
def effects_save():
    try:
        changes = effects.set_effect(request.get_json(silent=True))
    except effects.SettingsError as error:
        return jsonify({"success": False, "message": str(error)}), 400
    if changes:
        log_action("effects.update", "seasonal_effect", None, changes)
    return jsonify({"success": True, "message": "Đã lưu.", "data": _state()})
