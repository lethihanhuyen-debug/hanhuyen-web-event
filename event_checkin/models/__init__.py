from flask_sqlalchemy import SQLAlchemy


db = SQLAlchemy()

from event_checkin.models.admin import Admin  # noqa: E402,F401
from event_checkin.models.audit_log import AuditLog  # noqa: E402,F401
from event_checkin.models.api_key import ApiKey  # noqa: E402,F401
from event_checkin.models.password_reset import PasswordReset  # noqa: E402,F401
from event_checkin.models.certificate import Certificate  # noqa: E402,F401
from event_checkin.models.checkin import CheckIn  # noqa: E402,F401
from event_checkin.models.checkin_record import CheckinRecord  # noqa: E402,F401
from event_checkin.models.don_vi import DonVi  # noqa: E402,F401
from event_checkin.models.email_log import EmailLog  # noqa: E402,F401
from event_checkin.models.event import Event  # noqa: E402,F401
from event_checkin.models.event_manual_count import EventManualCount  # noqa: E402,F401
from event_checkin.models.event_content import EventChuongTrinh, EventFaq, EventFaqSetting, FaqChung  # noqa: E402,F401
from event_checkin.models.registration import Registration  # noqa: E402,F401
from event_checkin.models.seasonal_effect import SeasonalEffectState  # noqa: E402,F401
from event_checkin.models.user import User  # noqa: E402,F401
from event_checkin.models.lucky_draw import LuckyConfig, LuckyPrize, LuckyWinner  # noqa: E402,F401
