"""Hiệu ứng theo mùa: phân quyền, bật/tắt (mỗi lúc một cái), nhật ký, và chỉ trang chủ mới nạp hiệu ứng."""
import json
import unittest
from unittest import mock

from tests.base import AppTestCase, app, db  # import này cũng kiểm tra tên DB trước tiên

from event_checkin.models.audit_log import AuditLog
from event_checkin.models.event import Event
from event_checkin.models.seasonal_effect import SeasonalEffectState
from event_checkin.utils import seasonal_effects as fx

API = "/api/admin/hieu-ung"
ENGINE = "hieu-ung/engine.js"
KEYS = ["giang-sinh", "tet", "halloween", "nha-giao"]


class DeclarationTest(unittest.TestCase):
    def test_declarations_are_complete(self):
        found = fx.declarations()
        self.assertEqual([key for key, _ in found], KEYS)
        for key, item in found:
            for field in ("ten", "chuyen_dong", "so_hat", "kich_thuoc", "toc_do", "hinh"):
                self.assertIn(field, item, f"{key}.{field}")
            self.assertIn(item["chuyen_dong"], ("roi", "bay"), key)
            self.assertLess(item["so_hat"]["dien_thoai"], item["so_hat"]["may_tinh"], key)


class EffectAppTest(AppTestCase):
    def setUp(self):
        self.clear()
        self.addCleanup(self.clear)

    def clear(self):
        with app.app_context():
            SeasonalEffectState.query.delete()
            AuditLog.query.filter(AuditLog.action == "effects.update", AuditLog.created_at >= self.started_at).delete()
            db.session.commit()

    def switch(self, client, key, on=True):
        response = client.put(API, json={"key": key, "on": on})
        self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
        return [e["key"] for e in response.get_json()["data"] if e["on"]]

    def home(self):
        response = app.test_client().get("/")
        self.assertEqual(response.status_code, 200)
        return response.get_data(as_text=True)

    def audit_rows(self):
        with app.app_context():
            return [json.loads(r.detail)["active_key"] for r in AuditLog.query.filter(
                AuditLog.action == "effects.update", AuditLog.created_at >= self.started_at).order_by(AuditLog.id)]

    def test_only_super_admin_is_allowed(self):
        body = {"key": "tet", "on": True}
        anonymous = self.client_for(None)
        self.assertEqual(anonymous.get("/admin/hieu-ung").status_code, 302)
        self.assertEqual(anonymous.get(API).status_code, 401)
        self.assertEqual(anonymous.put(API, json=body).status_code, 401)
        for role, home in (("staff", "/staff/events"), ("admin", "/admin")):
            client = self.client_for(role)
            self.assertEqual(client.get("/admin/hieu-ung").headers["Location"], home)
            self.assertEqual(client.get(API).status_code, 403, role)
            response = client.put(API, json=body)
            self.assertEqual(response.status_code, 403, role)
            self.assertIn("hiệu ứng theo mùa", response.get_json()["message"])
        self.assertNotIn('href="/admin/hieu-ung"', self.client_for("admin").get("/admin").get_data(as_text=True))
        self.assertNotIn("hieu-ung", self.home())

    def test_super_admin_sees_all_effects_off_by_default(self):
        client = self.client_for("super_admin")
        self.assertEqual(client.get("/admin/hieu-ung").status_code, 200)
        self.assertIn('href="/admin/hieu-ung"', client.get("/admin").get_data(as_text=True))
        data = client.get(API).get_json()["data"]
        self.assertEqual([e["key"] for e in data], KEYS)
        self.assertFalse(any(e["on"] for e in data))
        self.assertNotIn("hieu-ung", self.home())

    def test_switching_on_replaces_the_previous_one_and_is_logged(self):
        client = self.client_for("super_admin")
        self.assertEqual(self.switch(client, "tet"), ["tet"])
        self.assertEqual(self.switch(client, "tet"), ["tet"])              # không đổi -> không ghi nhật ký
        self.assertEqual(self.switch(client, "halloween"), ["halloween"])
        self.assertEqual(self.switch(client, "tet", False), ["halloween"])  # tắt cái đang tắt: không ảnh hưởng
        self.assertEqual(self.switch(client, "halloween", False), [])
        self.assertEqual(self.audit_rows(), [[None, "tet"], ["tet", "halloween"], ["halloween", None]])

    def test_invalid_data_is_rejected(self):
        client = self.client_for("super_admin")
        for body in (None, [], {}, {"key": "tet"}, {"key": "tet", "on": "true"}, {"key": "khong-co", "on": True},
                     {"key": ["tet"], "on": True}, {"on": True}):
            response = client.put(API, json=body)
            self.assertEqual(response.status_code, 400, body)
            self.assertTrue(response.get_json()["message"], body)
        with app.app_context():
            self.assertIsNone(db.session.get(SeasonalEffectState, 1))
        self.assertEqual(self.audit_rows(), [])

    def test_home_loads_only_the_active_effect(self):
        client = self.client_for("super_admin")
        self.switch(client, "tet")
        html = self.home()
        self.assertIn(ENGINE, html)
        self.assertIn('data-khai-bao="/static/hieu-ung/tet.json"', html)
        self.assertEqual(html.count("data-khai-bao"), 1)
        self.switch(client, "tet", False)
        self.assertNotIn("hieu-ung", self.home())                          # tắt hết: không tải thêm JavaScript

    def test_home_still_works_if_effect_settings_break(self):
        with mock.patch.object(fx, "active_key", side_effect=RuntimeError("hỏng")), \
                self.assertLogs(app.logger, "ERROR"):
            self.assertNotIn("hieu-ung", self.home())

    def test_other_pages_never_load_effects(self):
        admin = self.client_for("super_admin")
        self.switch(admin, "giang-sinh")
        with app.app_context():
            event_id = Event.query.first().id
        anonymous = self.client_for(None)
        for url in (f"/events/{event_id}/register", "/admin/login", "/verify/KHONG-CO"):
            self.assertNotIn(ENGINE, anonymous.get(url).get_data(as_text=True), url)
        self.assertNotIn(ENGINE, self.client_for("staff").get("/staff/events").get_data(as_text=True))
        for url in ("/admin", "/admin/events", f"/admin/events/{event_id}", f"/admin/events/{event_id}/checkins",
                    "/admin/don-vi", "/admin/lucky-draw"):
            response = admin.get(url)
            self.assertEqual(response.status_code, 200, url)
            self.assertNotIn(ENGINE, response.get_data(as_text=True), url)

    def test_colors_follow_the_active_effect_on_every_page(self):
        admin = self.client_for("super_admin")
        anonymous = app.test_client()
        for url in ("/", "/admin/login"):
            self.assertNotIn("--theme-", anonymous.get(url).get_data(as_text=True), url)
        colors = dict(fx.declarations())
        for key in KEYS:
            self.switch(admin, key)
            for url in ("/", "/admin/login"):
                html = anonymous.get(url).get_data(as_text=True)
                self.assertIn(f"--theme-strong: {colors[key]['mau']['strong']};", html, (key, url))
                self.assertIn("hieu-ung/theme.css", html)
        self.switch(admin, KEYS[-1], False)
        self.assertNotIn("--theme-", anonymous.get("/").get_data(as_text=True))

    def test_decoration_images_exist(self):
        client = app.test_client()
        for _key, item in fx.declarations():
            for part in ("trang_tri", "chay_ngang"):
                if part in item:
                    with client.get(f"/static/hieu-ung/{item[part]['anh']}") as response:
                        self.assertEqual(response.status_code, 200, item[part]["anh"])
                        self.assertEqual(response.mimetype, "image/svg+xml")

    def test_static_files_are_served(self):
        client = app.test_client()
        for name in ["engine.js"] + [f"{key}.json" for key in KEYS]:
            with client.get(f"/static/hieu-ung/{name}") as response:
                self.assertEqual(response.status_code, 200, name)


if __name__ == "__main__":
    unittest.main()
