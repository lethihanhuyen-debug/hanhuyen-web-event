"""Hiệu ứng theo mùa: đọc khai báo, tính lịch, chọn hiệu ứng đang chạy, lưu cài đặt. Ngày tính theo giờ Việt Nam.

"Cài đặt" (settings) là dict: {"mode", "fixed_key", "effects": [ {key, name, description, yearly, enabled, start, end} ]}
- yearly=True : start/end là chuỗi "DD/MM", lặp hằng năm, được vắt qua năm mới.
- yearly=False: start/end là date cụ thể hoặc None (chưa chọn) -- dùng cho Tết.
"""
import json
import re
from datetime import date, timedelta
from pathlib import Path

from event_checkin.models import db
from event_checkin.models.seasonal_effect import SeasonalEffect, SeasonalEffectConfig
from event_checkin.utils.timezone import now_vn_naive

EFFECT_DIR = Path(__file__).resolve().parent.parent / "static" / "hieu-ung"
MODES = {"off": "Tắt tất cả", "auto": "Tự động theo lịch", "fixed": "Luôn bật một hiệu ứng"}
KEY_PATTERN = re.compile(r"^[a-z0-9_-]{1,40}$")
MD_PATTERN = re.compile(r"([0-9]{1,2})/([0-9]{1,2})")
REFERENCE_YEAR = 2024        # năm nhuận: nhận được 29/02 khi kiểm tra và đo độ dài lịch hằng năm
MAX_DATED_DAYS = 90          # khoảng ngày cụ thể dài hơn mức này gần như chắc chắn là gõ nhầm năm


class SettingsError(ValueError):
    """Dữ liệu gửi lên không hợp lệ; nội dung là câu báo tiếng Việt."""


def today_vn():
    return now_vn_naive().date()


def declarations():
    """[(key, khai báo)] đọc từ static/hieu-ung/*.json, theo thứ tự `thu_tu`."""
    found = []
    for path in EFFECT_DIR.glob("*.json"):
        if KEY_PATTERN.match(path.stem):
            found.append((path.stem, json.loads(path.read_text(encoding="utf-8"))))
    return sorted(found, key=lambda pair: (pair[1].get("thu_tu", 99), pair[0]))


def parse_md(value):
    """"DD/MM" -> (tháng, ngày), sai -> None."""
    match = MD_PATTERN.fullmatch(value.strip()) if isinstance(value, str) else None
    if not match:
        return None
    day, month = int(match.group(1)), int(match.group(2))
    try:
        date(REFERENCE_YEAR, month, day)
    except ValueError:
        return None
    return month, day


def is_scheduled(effect, day):
    """Lịch của hiệu ứng có bao gồm ngày `day` không (tính cả ngày đầu và ngày cuối; chưa xét công tắc)."""
    start, end = effect["start"], effect["end"]
    if not start or not end:
        return False
    if not effect["yearly"]:
        return start <= day <= end
    start, end, md = parse_md(start), parse_md(end), (day.month, day.day)
    if start <= end:
        return start <= md <= end
    return md >= start or md <= end      # vắt qua năm mới


def duration_days(effect):
    start, end = effect["start"], effect["end"]
    if not effect["yearly"]:
        return (end - start).days + 1
    first = date(REFERENCE_YEAR, *parse_md(start))
    last = date(REFERENCE_YEAR, *parse_md(end))
    days = (last - first).days + 1
    return days if days > 0 else days + 366


def pick_scheduled(effects, day):
    """Hiệu ứng theo lịch của ngày `day`: khoảng ngắn hơn thắng; bằng nhau thì cái đứng trước trong danh sách."""
    active = [e for e in effects if e["enabled"] and is_scheduled(e, day)]
    return min(active, key=duration_days) if active else None


def active_key(settings, day):
    """Tên hiệu ứng phải chạy trong ngày `day`, hoặc None."""
    if settings["mode"] == "fixed":
        # "Luôn bật": bỏ qua lịch và công tắc; file khai báo đã bị xóa thì không chạy gì
        return next((e["key"] for e in settings["effects"] if e["key"] == settings["fixed_key"]), None)
    if settings["mode"] != "auto":
        return None
    chosen = pick_scheduled(settings["effects"], day)
    return chosen["key"] if chosen else None


def load_settings():
    config = db.session.get(SeasonalEffectConfig, 1)
    rows = {row.key: row for row in SeasonalEffect.query.all()}
    effects = []
    for key, declared in declarations():
        yearly = not declared.get("theo_ngay_cu_the")
        default = declared.get("lich") or {}
        row = rows.get(key)
        if yearly:
            start = (row and row.start_md) or default.get("tu")
            end = (row and row.end_md) or default.get("den")
        else:
            start, end = (row.start_date, row.end_date) if row else (None, None)
        effects.append({
            "key": key, "name": declared.get("ten", key), "description": declared.get("mo_ta", ""),
            "yearly": yearly, "enabled": row.enabled if row else True, "start": start, "end": end,
        })
    return {
        "mode": config.mode if config and config.mode in MODES else "auto",
        "fixed_key": config.fixed_key if config else None,
        "effects": effects,
    }


def _ranges(days):
    """Gom danh sách ngày tăng dần thành các đoạn liên tục [(đầu, cuối)]."""
    result = []
    for day in days:
        if result and day - result[-1][1] == timedelta(days=1):
            result[-1][1] = day
        else:
            result.append([day, day])
    return result


def overlap_warnings(effects, today):
    """Câu cảnh báo cho từng cặp hiệu ứng đang bật mà lịch trùng nhau. Khoảng ngày cụ thể đã qua thì bỏ qua."""
    usable = [e for e in effects if e["enabled"] and e["start"] and e["end"]
              and (e["yearly"] or e["end"] >= today)]
    warnings = []
    for index, first in enumerate(usable):
        for second in usable[index + 1:]:
            dated = next((e for e in (first, second) if not e["yearly"]), None)
            if dated:
                begin, finish, fmt = dated["start"], dated["end"], "%d/%m/%Y"
            else:
                begin, finish, fmt = date(REFERENCE_YEAR, 1, 1), date(REFERENCE_YEAR, 12, 31), "%d/%m"
            days = [begin + timedelta(days=n) for n in range((finish - begin).days + 1)]
            shared = [d for d in days if is_scheduled(first, d) and is_scheduled(second, d)]
            if not shared:
                continue
            ranges = _ranges(shared)
            # Lịch vắt qua năm: đoạn cuối năm và đoạn đầu năm thực ra liền nhau
            if not dated and len(ranges) > 1 and ranges[0][0] == begin and ranges[-1][1] == finish:
                ranges[-1][1] = ranges[0][1]
                ranges = ranges[1:]
            text = ", ".join(a.strftime(fmt) if a == b else f"{a.strftime(fmt)} – {b.strftime(fmt)}" for a, b in ranges)
            winner = min((first, second), key=duration_days)
            warnings.append(f"“{first['name']}” và “{second['name']}” trùng lịch ({text}). "
                            f"Trong những ngày này chỉ chạy “{winner['name']}” (khoảng ngày ngắn hơn).")
    return warnings


def _parse_day(value, name):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise SettingsError(f"{name}: ngày không hợp lệ.")
    try:
        day = date.fromisoformat(value)
    except ValueError:
        raise SettingsError(f"{name}: ngày không tồn tại ({value}).") from None
    if not 2000 <= day.year <= 2100:
        raise SettingsError(f"{name}: năm phải từ 2000 đến 2100.")
    return day


def _parse_effect(current, data):
    name = current["name"]
    if not isinstance(data, dict) or not isinstance(data.get("enabled"), bool):
        raise SettingsError(f"{name}: thiếu trạng thái bật/tắt.")
    start, end = data.get("start"), data.get("end")
    if current["yearly"]:
        first, last = parse_md(start), parse_md(end)
        if not first or not last:
            raise SettingsError(f"{name}: ngày phải có dạng ngày/tháng và có thật, ví dụ 05/01.")
        start, end = f"{first[1]:02d}/{first[0]:02d}", f"{last[1]:02d}/{last[0]:02d}"
    elif start in (None, "") and end in (None, ""):
        start = end = None
    elif not start or not end:
        raise SettingsError(f"{name}: phải chọn cả ngày bắt đầu và ngày kết thúc (hoặc bỏ trống cả hai).")
    else:
        start, end = _parse_day(start, name), _parse_day(end, name)
        if end < start:
            raise SettingsError(f"{name}: ngày kết thúc phải từ ngày bắt đầu trở đi.")
        if (end - start).days + 1 > MAX_DATED_DAYS:
            raise SettingsError(f"{name}: khoảng ngày tối đa {MAX_DATED_DAYS} ngày, hãy kiểm tra lại năm.")
    return dict(current, enabled=data["enabled"], start=start, end=end)


def _text(value):
    return value.isoformat() if isinstance(value, date) else value


def save_settings(payload):
    """Kiểm tra TOÀN BỘ rồi mới lưu (sai 1 chỗ thì không lưu gì). Trả {tên trường: [cũ, mới]} những gì đã đổi."""
    if not isinstance(payload, dict):
        raise SettingsError("Dữ liệu gửi lên không hợp lệ.")
    current = load_settings()
    by_key = {e["key"]: e for e in current["effects"]}
    mode, fixed_key = payload.get("mode"), payload.get("fixed_key") or None
    if not isinstance(mode, str) or mode not in MODES:
        raise SettingsError("Chế độ chung không hợp lệ.")
    if fixed_key is not None and (not isinstance(fixed_key, str) or fixed_key not in by_key):
        raise SettingsError("Hiệu ứng được chọn không tồn tại.")
    if mode == "fixed" and not fixed_key:
        raise SettingsError("Hãy chọn hiệu ứng cần luôn bật.")
    if mode != "fixed":
        fixed_key = current["fixed_key"]     # ô chọn đang ẩn: giữ lựa chọn cũ, không coi là thay đổi
    incoming = payload.get("effects", {})
    if not isinstance(incoming, dict) or set(incoming) - set(by_key):
        raise SettingsError("Danh sách hiệu ứng không hợp lệ, hãy tải lại trang.")
    updated = [_parse_effect(by_key[key], data) for key, data in incoming.items()]

    changes = {}
    if mode != current["mode"]:
        changes["mode"] = [current["mode"], mode]
    if fixed_key != current["fixed_key"]:
        changes["fixed_key"] = [current["fixed_key"], fixed_key]
    if changes:
        config = db.session.get(SeasonalEffectConfig, 1)
        if config is None:
            config = SeasonalEffectConfig(id=1)
            db.session.add(config)
        config.mode, config.fixed_key = mode, fixed_key

    for effect in updated:
        old = by_key[effect["key"]]
        diff = {f"{effect['key']}.{field}": [_text(old[field]), _text(effect[field])]
                for field in ("enabled", "start", "end") if old[field] != effect[field]}
        if not diff:
            continue
        changes.update(diff)
        row = db.session.get(SeasonalEffect, effect["key"])
        if row is None:
            row = SeasonalEffect(key=effect["key"])
            db.session.add(row)
        row.enabled = effect["enabled"]
        if effect["yearly"]:
            row.start_md, row.end_md = effect["start"], effect["end"]
        else:
            row.start_date, row.end_date = effect["start"], effect["end"]
    db.session.commit()
    return changes
