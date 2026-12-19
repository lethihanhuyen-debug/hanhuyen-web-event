"""Trang quản trị "Hiệu ứng theo mùa" (chỉ super_admin). Trang chủ lấy hiệu ứng đang bật ở register_controller."""
from flask import Blueprint, jsonify, render_template, request

from event_checkin import permissions as perm
from event_checkin.access import access
from event_checkin.audit import log_action
from event_checkin.utils import seasonal_effects as effects

effect_bp = Blueprint("effects", __name__)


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
