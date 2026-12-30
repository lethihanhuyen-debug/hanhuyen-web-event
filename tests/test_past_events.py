"""Sự kiện đã tổ chức nhập bổ sung ở form tạo sự kiện: ngày quá khứ, số người đăng ký nhập tay, hiện trên web."""
from datetime import timedelta

from event_checkin.models.event import Event
from event_checkin.models.event_manual_count import EventManualCount
from event_checkin.utils.timezone import now_vn_naive
from tests.base import AppTestCase, app, db


class PastEventTest(AppTestCase):
    def setUp(self):
        super().setUp()
        self.addCleanup(self._clear)
        self.admin = self.client_for("admin")
        self.start = (now_vn_naive() - timedelta(days=20)).replace(second=0, microsecond=0)

    def _clear(self):
        with app.app_context():
            Event.query.filter(Event.ten_su_kien.like(f"%{self.suffix}%")).delete(synchronize_session=False)
            db.session.commit()

    def body(self, so=1200, start=None, past=True, **extra):
        start = start or self.start
        return {"ten_su_kien": f"Ngày hội {self.suffix}", "ngay_bat_dau": start.isoformat(),
                "ngay_ket_thuc": (start + timedelta(hours=3)).isoformat(),
                "da_to_chuc": "1" if past else "0", "so_dang_ky_nhap_tay": so, **extra}

    def create(self, **kwargs):
        return self.admin.post("/api/admin/events", json=self.body(**kwargs))

    def test_past_event_appears_on_web_with_manual_count(self):
        response = self.create()
        self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
        event_id = response.get_json()["data"]["id"]
        with app.app_context():
            event = db.session.get(Event, event_id)
            self.assertEqual((event.registration_count, event.computed_status, event.is_registration_open), (1200, "ended", False))
        anon = app.test_client()
        page = anon.get(f"/events/{event_id}/register").get_data(as_text=True)
        self.assertIn("Số người đăng ký: 1200", page)
        found = anon.get(f"/api/events/search?q={self.suffix}&status=all").get_json()["data"]["html"]
        self.assertIn("Số người đăng ký: 1200", found)

    def test_recent_past_event_is_in_banner_by_event_date(self):
        """Tự dựng dữ liệu riêng: "bây giờ" giả lập ở năm 2090, sự kiện thử là sự kiện đã kết thúc mới nhất, nên không phụ
        thuộc sự kiện có sẵn trong DB (chỉ cần DB không có sự kiện nào sau năm 2090)."""
        from datetime import datetime
        from tests.test_home_page import fake_now
        event_id = self.create().get_json()["data"]["id"]
        with app.app_context():
            event = db.session.get(Event, event_id)
            event.ngay_bat_dau, event.ngay_ket_thuc = datetime(2090, 6, 14, 9), datetime(2090, 6, 14, 12)
            event.thang, event.nam = 6, 2090
            db.session.commit()
        with fake_now(datetime(2090, 6, 20, 12)):
            banner = app.test_client().get("/").get_data(as_text=True).split('id="su-kien"')[0]
        self.assertIn(f"Ngày hội {self.suffix}", banner)
        self.assertIn("SỰ KIỆN VỪA QUA", banner)

    def test_edit_keeps_and_changes_count(self):
        event_id = self.create(so=5).get_json()["data"]["id"]
        r = self.admin.put(f"/api/admin/events/{event_id}", json=self.body(so=80))
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        self.assertEqual(r.get_json()["data"]["so_dang_ky_nhap_tay"], 80)

    def test_validation(self):
        for so in ("", "-1", "abc", "100001"):
            self.assertEqual(self.create(so=so).status_code, 400, so)
        self.assertEqual(self.create(start=now_vn_naive() + timedelta(days=2)).status_code, 400)  # chưa tổ chức
        normal = self.create(past=False, thoi_gian_mo_dang_ky=self.start.isoformat(), thoi_gian_dong_dang_ky=self.start.isoformat())
        self.assertEqual(normal.status_code, 400)  # sự kiện thường vẫn không được ở quá khứ

    def test_deleting_event_removes_manual_count(self):
        event_id = self.create().get_json()["data"]["id"]
        with app.app_context():
            db.session.execute(Event.__table__.delete().where(Event.id == event_id))
            db.session.commit()
            self.assertIsNone(db.session.get(EventManualCount, event_id))

    def test_form_has_the_switch(self):
        html = self.admin.get("/admin/events").get_data(as_text=True)
        self.assertIn('name="da_to_chuc"', html)
        self.assertIn('name="so_dang_ky_nhap_tay"', html)
