""""Sự kiện của tôi": người tham gia đăng nhập Google (@hcmussh.edu.vn) để xem lại mã QR của mình.

- Chỉ bật khi có GOOGLE_CLIENT_ID; chưa cấu hình thì các route này trả 404.
- Phiên người tham gia nằm ở khóa session RIÊNG (PARTICIPANT_KEY), không đụng admin_id nên không có quyền quản trị nào.
- Đối chiếu theo registrations.email (email của từng lượt đăng ký), KHÔNG theo users.email.
"""
import ssl
import time

import requests
from flask import Blueprint, abort, current_app, jsonify, make_response, render_template, request, session
from google.auth import exceptions as google_exceptions
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token
from sqlalchemy import func

from event_checkin import permissions as perm
from event_checkin.access import access
from event_checkin.audit import client_ip
from event_checkin.models import db
from event_checkin.models.event import Event
from event_checkin.models.registration import Registration
from event_checkin.utils.csrf import csrf_protect
from event_checkin.utils.email_rules import SCHOOL_EMAIL_DOMAIN, is_school_email
from event_checkin.utils.rate_limit import PerIpRateLimiter
from event_checkin.utils.ticket import build_ticket

my_bp = Blueprint("my", __name__)
PARTICIPANT_KEY = "participant"
SESSION_SECONDS = 8 * 3600        # máy dùng chung: hết hạn sau 8 giờ kể cả khi quên đăng xuất
HOSTED_DOMAIN = SCHOOL_EMAIL_DOMAIN.lstrip("@")
WRONG_ACCOUNT_MESSAGE = f"Chỉ tài khoản Google của trường ({SCHOOL_EMAIL_DOMAIN}) đăng nhập được. Vui lòng chọn lại tài khoản."
login_limiter = PerIpRateLimiter()


def _client_id():
    client_id = current_app.config.get("GOOGLE_CLIENT_ID")
    if not client_id:
        abort(404)
    return client_id


def participant_email():
    data = session.get(PARTICIPANT_KEY)
    if not data:
        return None
    if time.time() - data.get("at", 0) > SESSION_SECONDS:
        session.pop(PARTICIPANT_KEY, None)
        return None
    return data.get("email")


class _SystemTrustAdapter(requests.adapters.HTTPAdapter):
    """Tin thêm kho chứng chỉ của hệ điều hành (như trình duyệt): máy chủ sau proxy/antivirus quét HTTPS thì danh sách CA
    đi kèm requests không đủ. Vẫn kiểm tra chứng chỉ và tên miền đầy đủ."""

    def init_poolmanager(self, *args, **kwargs):
        kwargs["ssl_context"] = ssl.create_default_context()
        super().init_poolmanager(*args, **kwargs)


def _google_transport():
    session_ = requests.Session()
    session_.mount("https://", _SystemTrustAdapter())
    return google_requests.Request(session=session_)


def verify_google_credential(credential, client_id):
    """Claim của ID token đã được Google ký đúng cho ứng dụng này (ném lỗi nếu không)."""
    return id_token.verify_oauth2_token(credential, _google_transport(), client_id, clock_skew_in_seconds=10)


def _my_tickets(email):
    registrations = (
        Registration.active()
        .join(Event, Event.id == Registration.event_id)
        .filter(func.lower(Registration.email) == email)
        .order_by(Event.ngay_bat_dau.desc(), Registration.id.desc())
        .all()
    )
    if any(not item.qr_token for item in registrations):
        for item in registrations:
            item.ensure_qr_token()
        db.session.commit()
    tickets = []
    for item in registrations:
        ticket, _png = build_ticket(item)
        if item.event.computed_status == "ended":
            ticket["ten_su_kien"] += " (đã kết thúc)"
        tickets.append(ticket)
    return tickets


@my_bp.get("/su-kien-cua-toi")
@access(perm.PUBLIC)
def my_events():
    client_id = _client_id()
    email = participant_email()
    response = make_response(render_template(
        "my/index.html", client_id=client_id, hosted_domain=HOSTED_DOMAIN, email=email,
        tickets=_my_tickets(email) if email else [],
    ))
    response.headers["Cache-Control"] = "no-store"
    return response


@my_bp.post("/api/my/login")
@access(perm.PUBLIC)
@csrf_protect
def login():
    client_id = _client_id()
    if not login_limiter.allow(client_ip() or "?", current_app.config["MY_LOGIN_RATE_LIMIT"]):
        return jsonify({"success": False, "message": "Bạn thao tác quá nhanh, vui lòng thử lại sau 1 phút"}), 429
    credential = str((request.get_json(silent=True) or {}).get("credential") or "")
    try:
        claims = verify_google_credential(credential, client_id)
    except google_exceptions.TransportError:
        current_app.logger.exception("Không kết nối được tới Google để xác thực đăng nhập")
        return jsonify({"success": False, "message": "Chưa kết nối được tới Google, vui lòng thử lại sau."}), 503
    except (ValueError, google_exceptions.GoogleAuthError):
        return jsonify({"success": False, "message": "Đăng nhập Google không hợp lệ, vui lòng thử lại."}), 401

    email = str(claims.get("email") or "").strip().lower()
    if claims.get("email_verified") is not True or not is_school_email(email) or claims.get("hd") != HOSTED_DOMAIN:
        session.pop(PARTICIPANT_KEY, None)
        return jsonify({"success": False, "message": WRONG_ACCOUNT_MESSAGE}), 403
    session[PARTICIPANT_KEY] = {"email": email, "at": int(time.time())}
    return jsonify({"success": True})


@my_bp.post("/api/my/logout")
@access(perm.PUBLIC)
@csrf_protect
def logout():
    session.pop(PARTICIPANT_KEY, None)
    return jsonify({"success": True})
