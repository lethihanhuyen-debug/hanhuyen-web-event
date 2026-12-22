"""Giới hạn đăng nhập (chống brute-force) vẫn hoạt động đúng. tests/base.py nới LOGIN_RATE_LIMIT / LOGIN_FAIL_LIMIT cho
cả bộ test (mọi request từ cùng 1 IP); các test ở đây tự đặt lại số nhỏ và trả về như cũ."""
from config import Config
from event_checkin.controllers import admin_controller as admin_ctl
from tests.base import AppTestCase, TEST_PASSWORD, app


class LoginLimitTest(AppTestCase):
    def setUp(self):
        self.old = {k: app.config[k] for k in ("LOGIN_RATE_LIMIT", "LOGIN_FAIL_LIMIT")}
        admin_ctl.login_limiter.reset()
        self.client = app.test_client()

    def tearDown(self):
        app.config.update(self.old)
        admin_ctl.login_limiter.reset()

    def wrong(self, username):
        return self.client.post("/api/admin/login", json={"username": username, "password": "sai-mat-khau"})

    def test_production_defaults_are_untouched(self):
        # Việc nới giới hạn chỉ nằm trong tests/base.py (app.config của bộ test), không nằm trong config.py chạy thật
        self.assertLessEqual(Config.LOGIN_RATE_LIMIT, 1000)
        self.assertLessEqual(Config.LOGIN_FAIL_LIMIT, 100)

    def test_rate_limit_per_ip_returns_429_with_retry_after(self):
        app.config["LOGIN_RATE_LIMIT"] = 3
        codes = [self.wrong(f"khong_co_{self.suffix}").status_code for _ in range(5)]
        self.assertEqual(codes, [401, 401, 401, 429, 429])
        self.assertEqual(self.wrong(f"khong_co_{self.suffix}").headers.get("Retry-After"), "60")

    def test_too_many_wrong_passwords_lock_even_the_right_password(self):
        username = self.accounts["staff"][1]
        with app.app_context():
            already = admin_ctl._login_failures(username, "127.0.0.1")     # sai trước đó (theo tên hoặc IP) trong cửa sổ 15 phút
        app.config["LOGIN_FAIL_LIMIT"] = already + 3
        self.assertEqual([self.wrong(username).status_code for _ in range(3)], [401, 401, 401])
        locked = self.client.post("/api/admin/login", json={"username": username, "password": TEST_PASSWORD})
        self.assertEqual(locked.status_code, 429)
        self.assertIn("sai quá nhiều lần", locked.get_json()["message"])
