""""Sự kiện của tôi": đăng nhập Google (giả lập bước xác thực chữ ký) và chỉ thấy đăng ký của đúng email."""
from datetime import timedelta
from unittest import mock

from google.auth import exceptions as google_exceptions

from tests.base import AppTestCase, app, db

from event_checkin.controllers import my_controller
from event_checkin.models.event import Event
from event_checkin.models.registration import Registration
from event_checkin.models.user import User
from event_checkin.utils.timezone import now_vn_naive

CLIENT_ID = "test-client.apps.googleusercontent.com"


class MyEventsTest(AppTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.me = f"toi{cls.suffix}@hcmussh.edu.vn"
        cls.other = f"khac{cls.suffix}@hcmussh.edu.vn"
        cls.codes = {key: f"MY{key}{cls.suffix}".upper() for key in "ABC"}
        with app.app_context():
            now = now_vn_naive()
            ids = []
            for n in (1, 2):
                event = Event(ten_su_kien=f"Của tôi {n} {cls.suffix}", ngay_bat_dau=now + timedelta(days=n),
                              ngay_ket_thuc=now + timedelta(days=n, hours=2), thang=now.month, nam=now.year,
                              thoi_gian_mo_dang_ky=now - timedelta(days=1), thoi_gian_dong_dang_ky=now + timedelta(hours=1),
                              created_by=cls.accounts["admin"][0])
                db.session.add(event)
                db.session.flush()
                ids.append(event.id)
            cls.event_ids = ids
            # A đăng ký bằng email của tôi nhưng users.email sau đó bị ghi đè thành email người khác
            db.session.add(User(ma_cbsv=cls.codes["A"], ho_ten="Người A", email=cls.other))
            db.session.add(User(ma_cbsv=cls.codes["B"], ho_ten="Người B", email=cls.me))
            db.session.add(User(ma_cbsv=cls.codes["C"], ho_ten="Người C", email=cls.me))
            db.session.flush()
            db.session.add(Registration(ma_cbsv=cls.codes["A"], event_id=ids[0], email=cls.me))
            db.session.add(Registration(ma_cbsv=cls.codes["B"], event_id=ids[0], email=cls.other))
            db.session.add(Registration(ma_cbsv=cls.codes["C"], event_id=ids[1], email=cls.me, trang_thai="cancelled"))
            db.session.commit()

    @classmethod
    def tearDownClass(cls):
        with app.app_context():
            Registration.query.filter(Registration.event_id.in_(cls.event_ids)).delete(synchronize_session=False)
            User.query.filter(User.ma_cbsv.in_(list(cls.codes.values()))).delete(synchronize_session=False)
            Event.query.filter(Event.id.in_(cls.event_ids)).delete(synchronize_session=False)
            db.session.commit()
        super().tearDownClass()

    def setUp(self):
        patcher = mock.patch.dict(app.config, {"GOOGLE_CLIENT_ID": CLIENT_ID})
        patcher.start()
        self.addCleanup(patcher.stop)
        my_controller.login_limiter.reset()

    def login(self, client, **claims):
        data = {"email": self.me, "email_verified": True, "hd": "hcmussh.edu.vn", **claims}
        with mock.patch.object(my_controller, "verify_google_credential", return_value=data):
            return client.post("/api/my/login", json={"credential": "x"})

    def test_hidden_without_client_id(self):
        app.config["GOOGLE_CLIENT_ID"] = ""
        client = self.client_for()
        self.assertEqual(client.get("/su-kien-cua-toi").status_code, 404)
        self.assertEqual(client.post("/api/my/login", json={}).status_code, 404)
        home = client.get("/")
        self.assertEqual(home.status_code, 200)
        self.assertNotIn("su-kien-cua-toi", home.get_data(as_text=True))

    def test_shows_only_own_active_registrations_by_registration_email(self):
        client = self.client_for()
        self.assertIn("su-kien-cua-toi", client.get("/").get_data(as_text=True))
        self.assertNotIn(self.codes["A"], client.get("/su-kien-cua-toi").get_data(as_text=True))
        self.assertEqual(self.login(client).status_code, 200)
        response = client.get("/su-kien-cua-toi")
        page = response.get_data(as_text=True)
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        self.assertIn(self.codes["A"], page)
        self.assertNotIn(self.codes["B"], page)
        self.assertNotIn(self.codes["C"], page)          # đã hủy
        self.assertIn("data:image/png;base64,", page)
        client.post("/api/my/logout", json={})
        self.assertNotIn(self.codes["A"], client.get("/su-kien-cua-toi").get_data(as_text=True))

    def test_rejects_other_accounts(self):
        for claims in ({"email": "a@gmail.com", "hd": None}, {"email_verified": False}, {"hd": "khac.edu.vn"},
                       {"email": "a@sv.hcmussh.edu.vn"}):
            client = self.client_for()
            response = self.login(client, **claims)
            self.assertEqual(response.status_code, 403, claims)
            self.assertIn("@hcmussh.edu.vn", response.get_json()["message"])
            with client.session_transaction() as session:
                self.assertNotIn("participant", session)

    def test_bad_token_and_network_error(self):
        client = self.client_for()
        with mock.patch.object(my_controller.id_token, "_fetch_certs", return_value={}):      # không gọi mạng
            self.assertEqual(client.post("/api/my/login", json={"credential": "rac"}).status_code, 401)
        with mock.patch.object(my_controller, "verify_google_credential",
                               side_effect=google_exceptions.TransportError("x")), self.assertLogs(app.logger, "ERROR"):
            self.assertEqual(client.post("/api/my/login", json={"credential": "x"}).status_code, 503)

    def test_participant_session_has_no_admin_rights_and_expires(self):
        client = self.client_for()
        self.login(client)
        for url in ("/api/admin/events", "/api/checkin/1/stats"):
            self.assertEqual(client.get(url).status_code, 401, url)
        with client.session_transaction() as session:
            self.assertNotIn("admin_id", session)
            session["participant"] = {"email": self.me, "at": 0}
        self.assertNotIn(self.codes["A"], client.get("/su-kien-cua-toi").get_data(as_text=True))

    def test_login_and_logout_need_csrf(self):
        client = self.client_for()
        with mock.patch.dict(app.config, {"CSRF_ENABLED": True}):
            self.assertEqual(self.login(client).status_code, 403)
            self.assertEqual(client.post("/api/my/logout", json={}).status_code, 403)
            page = client.get("/su-kien-cua-toi").get_data(as_text=True)
            token = page.split('name="csrf-token" content="')[1].split('"')[0]
            with mock.patch.object(my_controller, "verify_google_credential", return_value={
                    "email": self.me, "email_verified": True, "hd": "hcmussh.edu.vn"}):
                response = client.post("/api/my/login", json={"credential": "x"}, headers={"X-CSRF-Token": token})
            self.assertEqual(response.status_code, 200)
