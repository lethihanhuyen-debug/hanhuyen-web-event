"""Trang quản trị "Hiệu ứng theo mùa" (admin, super_admin). Trang chủ lấy hiệu ứng đang chạy ở register_controller."""
from flask import Blueprint, jsonify, render_template, request, url_for

from event_checkin import permissions as perm
from event_checkin.access import access
from event_checkin.audit import log_action
from event_checkin.utils import seasonal_effects as effects

effect_bp = Blueprint("effects", __name__)


def _state():
    settings = effects.load_settings()
    today = effects.today_vn()
    items = []
    for effect in settings["effects"]:
        start, end = effect["start"], effect["end"]
        expired = not effect["yearly"] and end is not None and end < today
        if not effect["yearly"]:
            start, end = (start.isoformat() if start else ""), (end.isoformat() if end else "")
        items.append(dict(effect, start=start, end=end, expired=expired,
                          url=url_for("static", filename=f"hieu-ung/{effect['key']}.json")))
    return {
        "mode": settings["mode"], "fixed_key": settings["fixed_key"], "effects": items,
        "today": today.strftime("%d/%m/%Y"),
        "active_key": effects.active_key(settings, today),
        "warnings": effects.overlap_warnings(settings["effects"], today),
    }


@effect_bp.get("/admin/hieu-ung")
@access(perm.EFFECT_MANAGE)
def effects_page():
    return render_template("admin/hieu_ung.html", modes=effects.MODES)


@effect_bp.get("/api/admin/hieu-ung")
@access(perm.EFFECT_MANAGE)
def effects_status():
    return jsonify({"success": True, "data": _state()})


@effect_bp.put("/api/admin/hieu-ung")
@access(perm.EFFECT_MANAGE)
def effects_save():
    try:
        changes = effects.save_settings(request.get_json(silent=True))
    except effects.SettingsError as error:
        return jsonify({"success": False, "message": str(error)}), 400
    if changes:
        log_action("effects.update", "seasonal_effect", None, changes)
    return jsonify({"success": True, "message": "Đã lưu." if changes else "Không có gì thay đổi.", "data": _state()})
