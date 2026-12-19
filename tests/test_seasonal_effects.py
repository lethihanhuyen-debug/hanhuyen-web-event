"""Hiệu ứng theo mùa: phân quyền, kiểm tra ngày, lịch (vắt qua năm, ngày đầu/cuối, Tết hết hạn, trùng lịch),
lưu + nhật ký, và chỉ trang chủ mới nạp hiệu ứng."""
import json
import unittest
from datetime import date, datetime, timedelta
from unittest import mock

from tests.base import AppTestCase, app, db  # import này cũng kiểm tra tên DB trước tiên

from event_checkin.models.audit_log import AuditLog
from event_checkin.models.event import Event
from event_checkin.models.seasonal_effect import SeasonalEffect, SeasonalEffectConfig
from event_checkin.utils import seasonal_effects as fx

API = "/api/admin/hieu-ung"
ENGINE = "hieu-ung/engine.js"
KEYS = ["giang-sinh", "tet", "mua-xuan", "halloween", "nha-giao"]


def yearly(key, start, end, enabled=True):
    return {"key": key, "name": key, "yearly": True, "enabled": enabled, "start": start, "end": end}


def dated(start, end, enabled=True):
    return {"key": "tet", "name": "Tết", "yearly": False, "enabled": enabled, "start": start, "end": end}


class ScheduleTest(unittest.TestCase):
    """Hàm thuần, không cần DB."""

    def test_wraps_over_new_year_including_first_and_last_day(self):
        xmas = yearly("giang-sinh", "01/12", "05/01")
        for day in (date(2026, 12, 1), date(2026, 12, 31), date(2027, 1, 1), date(2027, 1, 5)):
            self.assertTrue(fx.is_scheduled(xmas, day), day)
        for day in (date(2026, 11, 30), date(2027, 1, 6), date(2026, 6, 15)):
            self.assertFalse(fx.is_scheduled(xmas, day), day)
        self.assertEqual(fx.duration_days(xmas), 36)

    def test_first_and_last_day_of_normal_range(self):
        spring = yearly("mua-xuan", "01/03", "31/03")
        self.assertFalse(fx.is_scheduled(spring, date(2027, 2, 28)))
        self.assertTrue(fx.is_scheduled(spring, date(2027, 3, 1)))
        self.assertTrue(fx.is_scheduled(spring, date(2027, 3, 31)))
        self.assertFalse(fx.is_scheduled(spring, date(2027, 4, 1)))

    def test_single_day_and_leap_day(self):
        self.assertEqual(fx.duration_days(yearly("a", "20/11", "20/11")), 1)
        leap = yearly("a", "29/02", "02/03")
        self.assertTrue(fx.is_scheduled(leap, date(2028, 2, 29)))
        self.assertTrue(fx.is_scheduled(leap, date(2027, 3, 1)))
        self.assertFalse(fx.is_scheduled(leap, date(2027, 2, 28)))

    def test_tet_only_within_chosen_dates_then_expires(self):
        tet = dated(date(2027, 2, 1), date(2027, 2, 14))
        self.assertFalse(fx.is_scheduled(tet, date(2027, 1, 31)))
        self.assertTrue(fx.is_scheduled(tet, date(2027, 2, 1)))
        self.assertTrue(fx.is_scheduled(tet, date(2027, 2, 14)))
        self.assertFalse(fx.is_scheduled(tet, date(2027, 2, 15)))
        self.assertFalse(fx.is_scheduled(tet, date(2028, 2, 5)))   # không lặp sang năm sau
        self.assertFalse(fx.is_scheduled(dated(None, None), date(2027, 2, 5)))

    def test_shorter_range_wins_and_disabled_is_ignored(self):
        xmas = yearly("giang-sinh", "01/12", "05/01")
        tet = dated(date(2027, 1, 3), date(2027, 1, 10))
        self.assertEqual(fx.pick_scheduled([xmas, tet], date(2027, 1, 4))["key"], "tet")
        self.assertEqual(fx.pick_scheduled([xmas, tet], date(2027, 1, 2))["key"], "giang-sinh")
        self.assertEqual(fx.pick_scheduled([xmas, dict(tet, enabled=False)], date(2027, 1, 4))["key"], "giang-sinh")
        self.assertIsNone(fx.pick_scheduled([xmas, tet], date(2027, 6, 1)))

    def test_modes(self):
        effects = [yearly("giang-sinh", "01/12", "05/01"), yearly("halloween", "25/10", "01/11", enabled=False)]
        def key(mode, fixed=None, day=date(2026, 12, 10)):
            return fx.active_key({"mode": mode, "fixed_key": fixed, "effects": effects}, day)
        self.assertEqual(key("auto"), "giang-sinh")
        self.assertIsNone(key("off", "giang-sinh"))
        self.assertEqual(key("fixed", "halloween"), "halloween")   # bỏ qua lịch và công tắc
        self.assertIsNone(key("fixed", "da-xoa"))

    def test_overlap_warnings(self):
        xmas = yearly("giang-sinh", "01/12", "05/01")
        today = date(2026, 12, 19)
        warnings = fx.overlap_warnings([xmas, dated(date(2027, 1, 3), date(2027, 1, 10))], today)
        self.assertEqual(len(warnings), 1)
        self.assertIn("03/01/2027 – 05/01/2027", warnings[0])
        self.assertIn("chỉ chạy “Tết”", warnings[0])
        # Lịch hằng năm trùng nhau qua mốc năm mới: hiện 1 đoạn liền
        wrapped = fx.overlap_warnings([xmas, yearly("b", "30/12", "02/01")], today)
        self.assertIn("(30/12 – 02/01)", wrapped[0])
        self.assertEqual(fx.overlap_warnings([xmas, dated(date(2026, 1, 1), date(2026, 1, 4))], today), [])  # đã qua
        self.assertEqual(fx.overlap_warnings([xmas, yearly("b", "01/12", "02/12", enabled=False)], today), [])

    def test_today_follows_vietnam_time(self):
        self.assertEqual(fx.today_vn(), (datetime.utcnow() + timedelta(hours=7)).date())

    def test_parse_md(self):
        self.assertEqual(fx.parse_md("5/1"), (1, 5))
        for bad in ("31/02", "0/1", "1/13", "05-01", "", None, 5, "05/01/2027", "٠٥/٠١"):
            self.assertIsNone(fx.parse_md(bad), bad)

    def test_declarations_are_complete(self):
        found = fx.declarations()
        self.assertEqual([key for key, _ in found], KEYS)
        for key, item in found:
            for field in ("ten", "mo_ta", "chuyen_dong", "so_hat", "kich_thuoc", "toc_do", "hinh"):
                self.assertIn(field, item, f"{key}.{field}")
            self.assertIn(item["chuyen_dong"], ("roi", "bay"), key)
            self.assertLess(item["so_hat"]["dien_thoai"], item["so_hat"]["may_tinh"], key)
            self.assertEqual(bool(item.get("theo_ngay_cu_the")), "lich" not in item, key)
        defaults = {key: (i["lich"]["tu"], i["lich"]["den"]) for key, i in found if "lich" in i}
        self.assertEqual(defaults, {"giang-sinh": ("01/12", "05/01"), "mua-xuan": ("01/03", "31/03"),
                                    "halloween": ("25/10", "01/11"), "nha-giao": ("15/11", "21/11")})


class EffectAppTest(AppTestCase):
    def setUp(self):
        self.clear()
        self.addCleanup(self.clear)

    def clear(self):
        with app.app_context():
            SeasonalEffect.query.delete()
            SeasonalEffectConfig.query.delete()
            AuditLog.query.filter(AuditLog.action == "effects.update", AuditLog.created_at >= self.started_at).delete()
            db.session.commit()

    def set_auto(self):
        """Bật chế độ theo lịch thẳng trong DB (không sinh nhật ký)."""
        with app.app_context():
            db.session.add(SeasonalEffectConfig(id=1, mode="auto"))
            db.session.commit()

    def on(self, day):
        return mock.patch.object(fx, "today_vn", return_value=day)

    def payload(self, mode="auto", fixed=None, **changes):
        """Cài đặt mặc định, ghi đè từng hiệu ứng bằng changes (tên dùng _ thay -)."""
        effects = {
            "giang-sinh": {"enabled": True, "start": "01/12", "end": "05/01"},
            "tet": {"enabled": True, "start": "", "end": ""},
            "mua-xuan": {"enabled": True, "start": "01/03", "end": "31/03"},
            "halloween": {"enabled": True, "start": "25/10", "end": "01/11"},
            "nha-giao": {"enabled": True, "start": "15/11", "end": "21/11"},
        }
        for name, values in changes.items():
            effects[name.replace("_", "-")].update(values)
        return {"mode": mode, "fixed_key": fixed, "effects": effects}

    def home(self, client=None):
        response = (client or app.test_client()).get("/")
        self.assertEqual(response.status_code, 200)
        return response.get_data(as_text=True)

    def audit_rows(self):
        with app.app_context():
            return [json.loads(r.detail) for r in AuditLog.query.filter(
                AuditLog.action == "effects.update", AuditLog.created_at >= self.started_at).order_by(AuditLog.id)]

    # ---- phân quyền ----
    def test_only_super_admin_is_allowed(self):
        anonymous = self.client_for(None)
        self.assertEqual(anonymous.get("/admin/hieu-ung").status_code, 302)
        self.assertEqual(anonymous.get(API).status_code, 401)
        self.assertEqual(anonymous.put(API, json=self.payload("off")).status_code, 401)
        staff = self.client_for("staff")
        self.assertEqual(staff.get("/admin/hieu-ung").headers["Location"], "/staff/events")
        self.assertEqual(staff.get(API).status_code, 403)
        response = staff.put(API, json=self.payload("off"))
        self.assertEqual(response.status_code, 403)
        self.assertIn("hiệu ứng theo mùa", response.get_json()["message"])
        admin = self.client_for("admin")
        self.assertEqual(admin.get("/admin/hieu-ung").headers["Location"], "/admin")
        self.assertEqual(admin.get(API).status_code, 403)
        self.assertEqual(admin.put(API, json=self.payload("auto")).status_code, 403)
        self.assertNotIn('href="/admin/hieu-ung"', admin.get("/admin").get_data(as_text=True))
        with app.app_context():
            self.assertIsNone(db.session.get(SeasonalEffectConfig, 1))

    def test_super_admin_sees_page_and_hub_card(self):
        client = self.client_for("super_admin")
        self.assertEqual(client.get("/admin/hieu-ung").status_code, 200)
        self.assertIn('href="/admin/hieu-ung"', client.get("/admin").get_data(as_text=True))
        data = client.get(API).get_json()["data"]
        self.assertEqual([e["key"] for e in data["effects"]], KEYS)
        self.assertEqual(data["mode"], "off")

    # ---- kiểm tra dữ liệu ----
    def test_invalid_data_is_rejected_and_nothing_saved(self):
        client = self.client_for("super_admin")
        bad = [
            None, [], {"mode": "auto", "effects": []}, {"mode": ["auto"]},
            self.payload("sai-che-do"), self.payload("fixed"), self.payload("fixed", "khong-co"),
            self.payload("off", giang_sinh={"start": "31/02"}), self.payload("off", giang_sinh={"end": ""}),
            self.payload("off", giang_sinh={"enabled": "false"}),
            self.payload("off", tet={"start": "2027-02-01"}),
            self.payload("off", tet={"start": "2027-02-10", "end": "2027-02-01"}),
            self.payload("off", tet={"start": "2027-02-30", "end": "2027-03-01"}),
            self.payload("off", tet={"start": "01/02/2027", "end": "10/02/2027"}),
            self.payload("off", tet={"start": "2027-02-01", "end": "2028-02-01"}),
            self.payload("off", tet={"start": "khong-hop-le", "end": ""}),
            {"mode": "off", "effects": {"la": {"enabled": True}}},
        ]
        for body in bad:
            response = client.put(API, json=body)
            self.assertEqual(response.status_code, 400, body)
            self.assertTrue(response.get_json()["message"], body)
        self.assertEqual(client.put(API, data="mode=off").status_code, 400)
        with app.app_context():
            self.assertIsNone(db.session.get(SeasonalEffectConfig, 1))
            self.assertEqual(SeasonalEffect.query.count(), 0)
        self.assertEqual(self.audit_rows(), [])

    # ---- lưu + nhật ký ----
    def test_save_persists_and_logs_only_changes(self):
        self.set_auto()
        client = self.client_for("super_admin")
        with self.on(date(2027, 1, 4)):
            self.assertEqual(client.put(API, json=self.payload()).get_json()["message"], "Không có gì thay đổi.")
            self.assertEqual(self.audit_rows(), [])
            body = self.payload(tet={"start": "2027-01-03", "end": "2027-01-10"}, halloween={"enabled": False},
                                mua_xuan={"start": "5/3"})
            data = client.put(API, json=body).get_json()["data"]
        self.assertEqual(data["active_key"], "tet")       # 2 lịch trùng: khoảng ngắn hơn thắng
        self.assertEqual(len(data["warnings"]), 1)
        by_key = {e["key"]: e for e in data["effects"]}
        self.assertEqual((by_key["tet"]["start"], by_key["tet"]["end"]), ("2027-01-03", "2027-01-10"))
        self.assertEqual(by_key["mua-xuan"]["start"], "05/03")
        self.assertFalse(by_key["halloween"]["enabled"])
        self.assertEqual(self.audit_rows(), [{
            "tet.start": [None, "2027-01-03"], "tet.end": [None, "2027-01-10"],
            "halloween.enabled": [True, False], "mua-xuan.start": ["01/03", "05/03"],
        }])
        with self.on(date(2027, 1, 11)):                  # Tết hết hạn thì tự tắt
            data = client.get(API).get_json()["data"]
        self.assertTrue(next(e for e in data["effects"] if e["key"] == "tet")["expired"])
        self.assertIsNone(data["active_key"])

    def test_mode_change_is_logged(self):
        client = self.client_for("super_admin")
        self.assertEqual(client.put(API, json=self.payload("fixed", "halloween")).status_code, 200)
        self.assertEqual(client.put(API, json=self.payload("off")).status_code, 200)
        self.assertEqual(self.audit_rows(), [
            {"mode": ["off", "fixed"], "fixed_key": [None, "halloween"]}, {"mode": ["fixed", "off"]}])
        page = self.client_for("super_admin").get("/api/admin/audit-logs?action=effects.update").get_data(as_text=True)
        self.assertIn("effects.update", page)

    # ---- trang chủ ----
    def test_home_has_no_effect_until_admin_turns_it_on(self):
        with self.on(date(2026, 12, 19)):                 # đang đúng mùa nhưng chưa ai bật
            self.assertNotIn("hieu-ung", self.home())

    def test_home_loads_only_the_active_effect(self):
        self.set_auto()
        with self.on(date(2026, 12, 19)):
            html = self.home()
            self.assertIn(ENGINE, html)
            self.assertIn('data-khai-bao="/static/hieu-ung/giang-sinh.json"', html)
            self.assertEqual(html.count("data-khai-bao"), 1)
        with self.on(date(2026, 6, 15)):                  # không mùa nào: không tải thêm JavaScript
            self.assertNotIn("hieu-ung", self.home())
        client = self.client_for("super_admin")
        client.put(API, json=self.payload("fixed", "tet"))
        with self.on(date(2026, 6, 15)):
            self.assertIn("hieu-ung/tet.json", self.home())
        client.put(API, json=self.payload("off"))
        with self.on(date(2026, 12, 19)):
            self.assertNotIn("hieu-ung", self.home())

    def test_home_still_works_if_effect_settings_break(self):
        with mock.patch.object(fx, "load_settings", side_effect=RuntimeError("hỏng")), \
                self.assertLogs(app.logger, "ERROR"):
            self.assertNotIn("hieu-ung", self.home())

    def test_other_pages_never_load_effects(self):
        self.client_for("super_admin").put(API, json=self.payload("fixed", "giang-sinh"))
        with app.app_context():
            event_id = Event.query.first().id
        anonymous = self.client_for(None)
        for url in (f"/events/{event_id}/register", "/admin/login", "/verify/KHONG-CO"):
            self.assertNotIn("hieu-ung", anonymous.get(url).get_data(as_text=True), url)
        staff = self.client_for("staff")
        self.assertNotIn("hieu-ung", staff.get("/staff/events").get_data(as_text=True))
        admin = self.client_for("super_admin")
        for url in ("/admin", "/admin/events", f"/admin/events/{event_id}", f"/admin/events/{event_id}/checkins",
                    "/admin/don-vi", "/admin/lucky-draw"):
            response = admin.get(url)
            self.assertEqual(response.status_code, 200, url)
            self.assertNotIn("engine.js", response.get_data(as_text=True), url)

    def test_static_files_are_served(self):
        client = app.test_client()
        for name in ["engine.js"] + [f"{key}.json" for key in KEYS]:
            with client.get(f"/static/hieu-ung/{name}") as response:
                self.assertEqual(response.status_code, 200, name)


if __name__ == "__main__":
    unittest.main()
