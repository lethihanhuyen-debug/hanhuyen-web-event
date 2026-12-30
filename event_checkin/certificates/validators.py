from dataclasses import dataclass

from event_checkin.models.checkin_record import TYPE_WALK_IN, CheckinRecord
from event_checkin.models.event import Event
from event_checkin.models.registration import Registration
from event_checkin.models.user import User


@dataclass
class WalkInAttendee:
    """Người check-in tại chỗ (không có đăng ký): đủ các thuộc tính mà việc vẽ chứng chỉ cần."""

    ma_cbsv: str
    event_id: int
    user: User
    event: Event


def find_walk_in(ma_cbsv, event_id):
    walked_in = (
        CheckinRecord.query.filter_by(patron_code=ma_cbsv, event_id=event_id, checkin_type=TYPE_WALK_IN)
        .filter(Registration.checkin_not_cancelled())
        .first()
    )
    user = User.query.get(ma_cbsv) if walked_in else None
    if not user:
        return None
    return WalkInAttendee(ma_cbsv=user.ma_cbsv, event_id=event_id, user=user, event=Event.query.get(event_id))


def find_registration(ma_cbsv, event_id=1):
    # Đăng ký đã hủy coi như chưa đăng ký: không tạo/gửi chứng chỉ (dù còn dòng check-in cũ)
    return Registration.active().filter_by(ma_cbsv=ma_cbsv, event_id=event_id).first()


def has_successful_checkin(registration):
    if not registration:
        return False
    return CheckinRecord.query.filter_by(
        patron_code=registration.ma_cbsv,
        event_id=registration.event_id,
    ).first() is not None


def validate_certificate_eligibility(ma_cbsv, event_id=1):
    registration = find_registration(ma_cbsv, event_id)
    if not registration:
        walk_in = find_walk_in(ma_cbsv, event_id)
        if walk_in:
            return True, "", walk_in
        return False, "Mã CB/SV chưa đăng ký sự kiện này.", None
    if not has_successful_checkin(registration):
        return False, "Mã CB/SV chưa check-in thành công.", registration
    return True, "", registration
