"""Sự kiện nhập bổ sung: phân quyền, kiểm tra dữ liệu, chống trùng, cộng vào số liệu KPI.

Dùng năm báo cáo 2012 (01/10/2011 – 30/9/2012, đã qua và không có dữ liệu khác); dữ liệu tạo ra được xóa khi xong."""
from event_checkin.models.past_event import PastEvent
from event_checkin.utils.kpi_totals import year_totals
from tests.base import AppTestCase, app, db

API = "/api/admin/su-kien-bo-sung"


class PastEventTest(AppTestCase):
    def setUp(self):
        super().setUp()
        self.addCleanup(self._clear)
        self._clear()
        self.admin = self.client_for("admin")

    def _clear(self):
        with app.app_context():
            PastEvent.query.filter(PastEvent.ten_su_kien.like(f"%{self.suffix}%")).delete(synchronize_session=False)
            db.session.commit()

    def add(self, name="Hội thảo", ngay="2012-03-05", so=40, **extra):
        return self.admin.post(API, json={"ten_su_kien": f"{name} {self.suffix}", "ngay": ngay, "so_dang_ky": so, **extra})

    def totals(self, year=2012):
        with app.app_context():
            return year_totals(year)

    def test_added_events_count_in_their_report_year(self):
        before = self.totals()
        self.assertEqual(self.add(so=40, co_so="Sài Gòn").status_code, 200)
        self.assertEqual(self.add("Tập huấn", "2011-10-01", "25").status_code, 200)   # ngày đầu năm báo cáo 2012
        self.assertEqual(self.add("Năm trước", "2011-09-30", 7).status_code, 200)     # thuộc năm báo cáo 2011
        after = self.totals()
        self.assertEqual((after[0] - before[0], after[1] - before[1]), (2, 65))
        data = self.admin.get(API + "?nam=2012").get_json()
        self.assertEqual(data["totals"]["bo_sung"], {"su_kien": 2, "dang_ky": 65})

    def test_update_and_delete(self):
        before = self.totals()
        row = self.add(so=10).get_json()["data"]
        r = self.admin.post(f"{API}/{row['id']}", json={**row, "so_dang_ky": 15})
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        self.assertEqual(self.totals()[1] - before[1], 15)
        self.assertEqual(self.admin.post(f"{API}/{row['id']}/delete", json={}).status_code, 200)
        self.assertEqual(self.totals(), before)

    def test_invalid_input_rejected(self):
        for body in ({"so": -1}, {"so": "abc"}, {"so": "1.5"}, {"so": 100001}, {"ngay": "2999-01-01"},
                     {"ngay": "05/03/2012"}, {"co_so": "Hà Nội"}):
            self.assertEqual(self.add(**body).status_code, 400, body)
        self.assertEqual(self.admin.post(API, json={"ngay": "2012-03-05", "so_dang_ky": 1}).status_code, 400)

    def test_same_name_and_day_not_counted_twice(self):
        self.assertEqual(self.add().status_code, 200)
        self.assertEqual(self.add().status_code, 400)

    def test_permissions(self):
        for client in (self.client_for("staff"), app.test_client()):
            self.assertIn(client.get(API).status_code, (401, 403))
            self.assertIn(client.post(API, json={}).status_code, (401, 403))
            self.assertIn(client.post(f"{API}/1/delete", json={}).status_code, (401, 403))
        self.assertEqual(self.client_for("super_admin").get("/admin/su-kien-bo-sung").status_code, 200)
        self.assertIn("/admin/su-kien-bo-sung", self.admin.get("/admin").get_data(as_text=True))
