"""Bộ câu hỏi thường gặp DÙNG CHUNG cho mọi sự kiện (admin quản trị ở /admin/faq).

Câu hỏi riêng của từng sự kiện và chương trình được lưu cùng form sự kiện (xem admin_controller.create_event/update_event).
Mỗi sự kiện tự chọn có hiển thị bộ chung này hay không (mặc định tắt)."""
from flask import Blueprint, jsonify, render_template, request

from event_checkin import permissions as perm
from event_checkin.access import access
from event_checkin.audit import audited
from event_checkin.models import db
from event_checkin.models.event_content import FAQ_ANSWER_MAX, FAQ_QUESTION_MAX, MAX_FAQ_ITEMS
from event_checkin.utils.csrf import csrf_protect
from event_checkin.utils.event_content import ContentError, parse_faq, replace_shared_faq, shared_faq_list

event_content_bp = Blueprint("event_content", __name__)


@event_content_bp.get("/admin/faq")
@access(perm.EVENT_MANAGE)
def faq_page():
    return render_template(
        "admin/faq.html",
        items=shared_faq_list(),
        max_items=MAX_FAQ_ITEMS,
        question_max=FAQ_QUESTION_MAX,
        answer_max=FAQ_ANSWER_MAX,
    )


@event_content_bp.get("/api/admin/faq-chung")
@access(perm.EVENT_MANAGE)
def get_shared_faq():
    return jsonify({"success": True, "data": shared_faq_list()})


@event_content_bp.put("/api/admin/faq-chung")
@access(perm.EVENT_MANAGE)
@csrf_protect
@audited("event.faq_chung", "faq_chung")
def save_shared_faq():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict) or "items" not in payload:
        return jsonify({"success": False, "message": "Dữ liệu không hợp lệ."}), 400
    try:
        items = parse_faq(payload.get("items"), "Câu hỏi chung")
    except ContentError as error:
        return jsonify({"success": False, "message": str(error)}), 400
    replace_shared_faq(items)
    db.session.commit()
    return jsonify({"success": True, "message": "Đã lưu bộ câu hỏi chung.", "data": shared_faq_list()})
