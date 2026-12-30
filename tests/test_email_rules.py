"""Quy tắc email theo đối tượng: Cán bộ/Sinh viên bắt buộc @hcmussh.edu.vn, Ngoài trường tự do."""
from datetime import timedelta

from tests.base import AppTestCase, app, db, test_don_vi_id

from event_checkin.controllers import register_controller
from event_checkin.models.event import Event
from event_checkin.models.registration import Registration
from event_checkin.models.user import User
from event_checkin.utils.email_rules import school_email_error
from event_checkin.utils.timezone import now_vn_naive


class EmailRuleTest(AppTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        with app.app_context():
            now = now_vn_naive()
            event = Event(ten_su_kien=f"Email {cls.suffix}", ngay_bat_dau=now + timedelta(days=3),
                          ngay_ket_thuc=now + timedelta(days=3, hours=2), thang=now.month, nam=now.year,
                          thoi_gian_mo_dang_ky=now - timedelta(days=1), thoi_gian_dong_dang_ky=now + timedelta(days=2), created_by=cls.accounts["admin"][0])
            db.session.add(event)
            db.session.commit()
            cls.event_id = event.id
        cls.prefix = f"EM{cls.suffix}".upper()

    @classmethod
    def tearDownClass(cls):
        with app.app_context():
            Registration.query.filter_by(event_id=cls.event_id).delete()
            User.query.filter(User.ma_cbsv.like(f"{cls.prefix}%")).delete(synchronize_session=False)
            Event.query.filter_by(id=cls.event_id).delete()
            db.session.commit()
        super().tearDownClass()

    def register(self, n, chuc_vu, email):
        register_controller.register_limiter.reset()
        return self.client_for().post("/api/register", json={
            "ma_cbsv": f"{self.prefix}{n}", "ho_ten": "Người Thử", "email": email, "chuc_vu": chuc_vu,
            "don_vi_id": test_don_vi_id(), "event_id": self.event_id,
        })

    def test_school_groups_require_school_domain(self):
        for n, chuc_vu in enumerate(("Cán bộ", "Sinh viên")):
            for email in (f"a{n}@gmail.com", f"a{n}@sv.hcmussh.edu.vn", f"a{n}@hcmussh.edu.vn.evil.com"):
                response = self.register(n, chuc_vu, email)
                self.assertEqual(response.status_code, 400, email)
                self.assertIn("@hcmussh.edu.vn", response.get_json()["message"])
            response = self.register(n, chuc_vu, f"A{n}.{self.suffix}@HCMUSSH.EDU.VN")   # không phân biệt hoa thường
            self.assertEqual(response.status_code, 200, response.get_json())

    def test_outsider_uses_any_email(self):
        self.assertEqual(self.register(5, "Ngoài trường", f"b{self.suffix}@gmail.com").status_code, 200)

    def test_helper(self):
        self.assertIsNone(school_email_error("Ngoài trường", "x@gmail.com"))
        self.assertIsNotNone(school_email_error("Sinh viên", ""))
