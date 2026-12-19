"""Hiệu ứng theo mùa: đọc khai báo, bật/tắt. Cùng lúc chỉ MỘT hiệu ứng được bật."""
import json
import re
from pathlib import Path

from event_checkin.models import db
from event_checkin.models.seasonal_effect import SeasonalEffectState

EFFECT_DIR = Path(__file__).resolve().parent.parent / "static" / "hieu-ung"
KEY_PATTERN = re.compile(r"^[a-z0-9_-]{1,40}$")


class SettingsError(ValueError):
    """Dữ liệu gửi lên không hợp lệ; nội dung là câu báo tiếng Việt."""


def declarations():
    """[(key, khai báo)] đọc từ static/hieu-ung/*.json, theo thứ tự `thu_tu`."""
    found = []
    for path in EFFECT_DIR.glob("*.json"):
        if KEY_PATTERN.match(path.stem):
            found.append((path.stem, json.loads(path.read_text(encoding="utf-8"))))
    return sorted(found, key=lambda pair: (pair[1].get("thu_tu", 99), pair[0]))


def active_key():
    """Tên hiệu ứng đang bật, hoặc None (chưa bật, hoặc file khai báo đã bị xóa)."""
    state = db.session.get(SeasonalEffectState, 1)
    key = state.active_key if state else None
    return key if key and any(key == found for found, _ in declarations()) else None


def set_effect(payload):
    """payload {"key": tên, "on": true/false}. Bật cái này thì cái đang bật tự tắt.
    Trả {"active_key": [cũ, mới]} nếu có đổi, ngược lại {}."""
    if not isinstance(payload, dict) or not isinstance(payload.get("on"), bool):
        raise SettingsError("Dữ liệu gửi lên không hợp lệ.")
    key = payload.get("key")
    if not isinstance(key, str) or key not in [found for found, _ in declarations()]:
        raise SettingsError("Hiệu ứng không tồn tại, hãy tải lại trang.")
    old = active_key()
    new = key if payload["on"] else (None if old == key else old)
    if new == old:
        return {}
    state = db.session.get(SeasonalEffectState, 1)
    if state is None:
        state = SeasonalEffectState(id=1)
        db.session.add(state)
    state.active_key = new
    db.session.commit()
    return {"active_key": [old, new]}
