"""API KPI chỉ đọc /api/kpi/tong-quan: tắt khi chưa có khóa, bắt buộc khóa, đếm đúng quy tắc, không lộ dữ liệu cá nhân.

Dùng năm báo cáo 2090 (01/10/2089 – 30/09/2090, xa tương lai nên không đụng dữ liệu khác); dữ liệu tạo ra được xóa khi xong."""
from datetime import datetime, timedelta
from unittest import mock

from event_checkin.controllers import kpi_controller
from event_checkin.models.event import Event
from event_checkin.models.registration import STATUS_CANCELLED, Registration
from event_checkin.models.user import User
from tests.base import AppTestCase, app, db

KEY = "k" * 32
URL = "/api/kpi/tong-quan"
NOW = datetime(2090, 6, 1, 12, 0, 0)


class KpiApiTest(AppTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        tag = cls.suffix.upper()
        cls.codes = [f"KP{tag}{i}" for i in range(1, 4)]
        spec = [  # (tên, bắt đầu, trạng thái, người đăng ký active, số đăng ký đã hủy)
            ("Trước kỳ", datetime(2089, 9, 30, 23, 59), None, [0], 0),
            ("Đầu kỳ", datetime(2089, 10, 1, 0, 0), None, [0, 1], 1),
            ("Giữa kỳ", datetime(2090, 3, 15, 8, 0), None, [0, 1, 2], 0),
            ("Chưa bắt đầu", datetime(2090, 7, 1, 8, 0), None, [0], 0),
            ("Đã hủy", datetime(2090, 4, 1, 8, 0), "cancelled", [0, 1], 0),
        ]
        with app.app_context():
            for i, code in enumerate(cls.codes):
                db.session.add(User(ma_cbsv=code, ho_ten=f"Tên bí mật {i}{tag}", email=f"bimat{i}{tag.lower()}@example.com"))
            db.session.flush()
            cls.event_ids = []
            for name, begins, status, people, cancelled in spec:
                event = Event(ten_su_kien=f"{name} {tag}", dia_diem="x", ngay_bat_dau=begins,
                              ngay_ket_thuc=begins + timedelta(hours=3), thang=begins.month, nam=begins.year,
                              thoi_gian_mo_dang_ky=begins - timedelta(days=30), thoi_gian_dong_dang_ky=begins - timedelta(days=1),
                              created_by=cls.accounts["super_admin"][0])
                if status:
                    event.trang_thai = status
                db.session.add(event)
                db.session.flush()
                cls.event_ids.append(event.id)
                for p in people:
                    db.session.add(Registration(ma_cbsv=cls.codes[p], event_id=event.id))
                if cancelled:
                    db.session.add(Registration(ma_cbsv=cls.codes[2], event_id=event.id, trang_thai=STATUS_CANCELLED))
            db.session.commit()

    @classmethod
    def tearDownClass(cls):
        with app.app_context():
            Registration.query.filter(Registration.event_id.in_(cls.event_ids)).delete(synchronize_session=False)
            Event.query.filter(Event.id.in_(cls.event_ids)).delete(synchronize_session=False)
            User.query.filter(User.ma_cbsv.in_(cls.codes)).delete(synchronize_session=False)
            db.session.commit()
        super().tearDownClass()

    def setUp(self):
        super().setUp()
        for target, kwargs in (("event_checkin.utils.kpi_totals.now_vn_naive", {"return_value": NOW}),
                               ("event_checkin.controllers.kpi_controller.now_vn_naive", {"return_value": NOW})):
            p = mock.patch(target, **kwargs)
            p.start()
            self.addCleanup(p.stop)
        old = {k: app.config.get(k) for k in ("KPI_API_KEY", "KPI_API_RATE_LIMIT")}
        app.config.update(KPI_API_KEY=KEY, KPI_API_RATE_LIMIT=1000)
        self.addCleanup(app.config.update, **old)
        kpi_controller.kpi_limiter.reset()
        self.client = app.test_client()

    def get(self, query="?nam=2090", key=KEY, header="Authorization"):
        headers = {}
        if key is not None:
            headers[header] = f"Bearer {key}" if header == "Authorization" else key
        return self.client.get(URL + query, headers=headers)

    def test_counts_only_started_not_cancelled_one_per_person_per_event(self):
        r = self.get()
        self.assertEqual(r.status_code, 200)
        data = r.get_json()
        # Trong kỳ, đã bắt đầu, không hủy: "Đầu kỳ" (2 active) + "Giữa kỳ" (3 active) = 2 sự kiện, 5 lượt.
        self.assertEqual((data["so_su_kien"], data["luot_dang_ky"]), (2, 5))
        self.assertEqual(data["nam"], 2090)
        self.assertEqual(data["ky"], {"tu": "2089-10-01", "den": "2090-09-30"})
        self.assertEqual(data["tinh_den"], "2090-06-01T12:00:00")
        self.assertEqual(r.headers["Cache-Control"], "no-store")

    def test_later_now_includes_started_event(self):
        with mock.patch("event_checkin.controllers.kpi_controller.now_vn_naive", return_value=datetime(2090, 8, 1)):
            data = self.get().get_json()
        self.assertEqual((data["so_su_kien"], data["luot_dang_ky"]), (3, 6))

    def test_x_api_key_header_also_accepted(self):
        self.assertEqual(self.get(header="X-API-Key").status_code, 200)

    def test_missing_or_wrong_key_is_401(self):
        self.assertEqual(self.get(key=None).status_code, 401)
        self.assertEqual(self.get(key="sai" * 12).status_code, 401)
        self.assertEqual(self.client.get(URL + f"?nam=2090&key={KEY}").status_code, 401)  # khóa trên URL không được chấp nhận

    def test_disabled_without_key_or_short_key(self):
        for value in ("", "ngan"):
            app.config["KPI_API_KEY"] = value
            self.assertEqual(self.get(key=value or "x").status_code, 404)

    def test_bad_year_is_400(self):
        for q in ("?nam=abc", "?nam=26", "?nam=1999", "?nam=2101", "?nam=2090;drop"):
            self.assertEqual(self.get(q).status_code, 400, q)

    def test_default_year_is_current_report_year(self):
        self.assertEqual(self.get("").get_json()["nam"], 2090)  # NOW = 01/06/2090 -> năm báo cáo 2090
        with mock.patch("event_checkin.utils.kpi_totals.now_vn_naive", return_value=datetime(2090, 10, 1)):
            self.assertEqual(self.get("").get_json()["nam"], 2091)

    def test_rate_limit_counts_wrong_keys_too(self):
        app.config["KPI_API_RATE_LIMIT"] = 3
        kpi_controller.kpi_limiter.reset()
        codes = [self.get(key="sai" * 12).status_code for _ in range(5)]
        self.assertEqual(codes, [401, 401, 401, 429, 429])
        self.assertEqual(self.get().status_code, 429)  # khóa đúng cũng bị chặn trong lúc quá giới hạn

    def test_no_personal_data_in_response(self):
        body = self.get().get_data(as_text=True)
        for code in self.codes:
            self.assertNotIn(code, body)
        self.assertNotIn("bimat", body)
        self.assertNotIn("Tên bí mật", body)
