"""Ảnh nền banner trang chủ: admin xem trước, tải lên, xóa ở /admin/home-banner (xem utils/home_banner.py)."""
from flask import Blueprint, jsonify, render_template, request

from event_checkin import permissions as perm
from event_checkin.access import access
from event_checkin.audit import audited
from event_checkin.utils import home_banner
from event_checkin.utils.csrf import csrf_protect
from event_checkin.utils.event_image import ImageRejected

home_banner_bp = Blueprint("home_banner", __name__)


@home_banner_bp.get("/admin/home-banner")
@access(perm.EVENT_MANAGE)
def home_banner_page():
    return render_template("admin/home_banner.html", banner=home_banner.current(), max_mb=home_banner.MAX_BYTES // (1024 * 1024),
                           recommended_width=home_banner.RECOMMENDED_WIDTH)


@home_banner_bp.post("/api/admin/home-banner")
@access(perm.EVENT_MANAGE)
@csrf_protect
@audited("home_banner.upload", "home_banner")
def upload_home_banner():
    file = request.files.get("banner")
    if not file or not file.filename:
        return jsonify({"success": False, "message": "Vui lòng chọn một ảnh."}), 400
    data = file.read(home_banner.MAX_BYTES + 1)           # đọc dư 1 byte để biết có vượt giới hạn, không nạp cả file lớn vào RAM
    try:
        info = home_banner.save(data)
    except ImageRejected as error:
        return jsonify({"success": False, "message": str(error)}), 400    # ảnh đang dùng giữ nguyên
    except OSError:
        return jsonify({"success": False, "message": "Không lưu được ảnh trên máy chủ. Ảnh cũ vẫn được giữ nguyên."}), 500
    return jsonify({"success": True, "message": "Đã cập nhật ảnh banner.", "data": home_banner.current(), "warning": info["warning"]})


@home_banner_bp.delete("/api/admin/home-banner")
@access(perm.EVENT_MANAGE)
@csrf_protect
@audited("home_banner.delete", "home_banner")
def delete_home_banner():
    removed = home_banner.delete()
    return jsonify({"success": True, "message": "Đã xóa ảnh banner." if removed else "Chưa có ảnh banner.", "data": None})
