"""Chốt chặn bảo mật khi APP_ENV=production (SECRET_KEY, tài khoản admin mặc định, sự kiện mẫu) và script kiểm tra trước
khi cập nhật. Chỉ chạy trên DB thử; mọi thay đổi DB trong test được hoàn tác (rollback)."""
import importlib.util
import io
import tempfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from werkzeug.security import generate_password_hash

import app as app_module
from config import Config
from event_checkin.models.admin import Admin
from event_checkin.models.event import Event
from event_checkin.startup_checks import admin_password_problem, secret_key_problem
from tests.base import AppTestCase, app, db

STRONG = "Mat-khau-manh-123"          # 17 ký tự


def load_script():
    path = Path(__file__).resolve().parent.parent / "scripts" / "kiem_tra_truoc_cap_nhat.py"
    spec = importlib.util.spec_from_file_location("kiem_tra_truoc_cap_nhat", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class StartupChecksTest(AppTestCase):
    def isolated(self, production, password, username=None):
        """Mở app_context, đặt cấu hình, chặn commit thật; trả (patchers đã bật). Hoàn tác bằng rollback ở cleanup."""
        context = app.app_context()
        context.push()
        self.addCleanup(context.pop)
        self.addCleanup(db.session.rollback)
        old = app.config["IS_PRODUCTION"]
        app.config["IS_PRODUCTION"] = production
        self.addCleanup(app.config.__setitem__, "IS_PRODUCTION", old)
        for name, value in (("ADMIN_DEFAULT_PASSWORD", password),
                            ("ADMIN_DEFAULT_USERNAME", username or f"zz_{self.suffix}")):
            patcher = mock.patch.object(Config, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        commit = mock.patch.object(db.session, "commit", side_effect=db.session.flush)
        commit.start()
        self.addCleanup(commit.stop)

    @staticmethod
    def deactivate_super_admins():
        Admin.query.filter_by(role="super_admin").update({"is_active": False})
        db.session.flush()

    # ---- hàm kiểm tra giá trị ----
    def test_secret_key_rules_and_messages_hide_the_value(self):
        for bad in ("", "   ", None, "dev-secret-key"):
            self.assertTrue(secret_key_problem(bad), bad)
        self.assertIsNone(secret_key_problem("x" * 40))
        self.assertNotIn("dev-secret-key", secret_key_problem("dev-secret-key").replace("giá trị mặc định", ""))

    def test_admin_password_rules(self):
        for bad in ("", "   ", None, "admin123", "ADMIN123", "a" * 11):
            self.assertTrue(admin_password_problem(bad), bad)
        for good in ("a" * 12, STRONG):
            self.assertIsNone(admin_password_problem(good), good)
        # câu báo lỗi không chứa mật khẩu đã gõ
        self.assertNotIn("secret11chr", admin_password_problem("secret11chr"))

    # ---- khởi động ----
    def test_production_refuses_empty_or_default_secret_key(self):
        for bad in ("", "dev-secret-key"):
            with mock.patch.object(Config, "IS_PRODUCTION", True), mock.patch.object(Config, "SECRET_KEY", bad):
                with self.assertRaises(RuntimeError) as caught:
                    app_module.create_app()
            self.assertIn("SECRET_KEY", str(caught.exception))
            self.assertIn("Từ chối khởi động", str(caught.exception))

    # ---- tài khoản mặc định ----
    def test_production_with_active_super_admin_never_recreates_default_account(self):
        self.isolated(True, "admin123")          # mật khẩu yếu cũng không sao: không cần ADMIN_DEFAULT_PASSWORD
        self.assertTrue(Admin.query.filter_by(role="super_admin", is_active=True).count() >= 1)
        events_before = Event.query.count()
        app_module.ensure_default_records()
        self.assertIsNone(Admin.query.filter_by(username=Config.ADMIN_DEFAULT_USERNAME).first())
        self.assertEqual(Event.query.count(), events_before)

    def test_production_without_super_admin_requires_a_strong_password(self):
        for bad in ("", "admin123", "ADMIN123", "a" * 11):
            self.isolated(True, bad)
            self.deactivate_super_admins()
            with self.assertRaises(RuntimeError) as caught:
                app_module.ensure_default_records()
            self.assertIn("Từ chối khởi động", str(caught.exception))
            if bad.strip():
                self.assertNotIn(bad, str(caught.exception).replace("admin123 ", "").replace("mặc định", ""))
            self.assertIsNone(Admin.query.filter_by(username=Config.ADMIN_DEFAULT_USERNAME).first())
            db.session.rollback()

    def test_production_without_super_admin_creates_account_with_strong_password_but_no_sample_event(self):
        self.isolated(True, STRONG)
        self.deactivate_super_admins()
        sample_before = Event.query.filter_by(ten_su_kien="Su kien mac dinh").count()
        events_before = Event.query.count()
        app_module.ensure_default_records()
        created = Admin.query.filter_by(username=Config.ADMIN_DEFAULT_USERNAME).first()
        self.assertIsNotNone(created)
        self.assertEqual((created.role, created.is_active), ("super_admin", True))
        self.assertNotEqual(created.password_hash, STRONG)
        self.assertEqual(Event.query.filter_by(ten_su_kien="Su kien mac dinh").count(), sample_before)
        self.assertEqual(Event.query.count(), events_before)

    def test_production_never_creates_sample_event_even_with_no_events(self):
        self.isolated(True, STRONG)
        with mock.patch.object(app_module, "Event") as fake_event, mock.patch.object(db.session, "add") as add:
            fake_event.query.first.return_value = None            # như thể bảng events đang trống
            app_module.ensure_default_records()
        fake_event.assert_not_called()                              # không dựng Event mẫu
        add.assert_not_called()

    def test_development_creates_sample_event_when_none_exist(self):
        self.isolated(False, STRONG)
        with mock.patch.object(app_module, "Event") as fake_event, mock.patch.object(db.session, "add") as add:
            fake_event.query.first.return_value = None
            app_module.ensure_default_records()
        fake_event.assert_called_once()
        self.assertTrue(add.called)

    def test_development_behaviour_is_unchanged(self):
        # dev/test: vẫn tạo tài khoản mặc định kể cả mật khẩu yếu, không báo lỗi
        self.isolated(False, "admin123")
        self.deactivate_super_admins()
        app_module.ensure_default_records()
        created = Admin.query.filter_by(username=Config.ADMIN_DEFAULT_USERNAME).first()
        self.assertIsNotNone(created)
        self.assertEqual(created.role, "super_admin")

    # ---- script kiểm tra trước khi cập nhật ----
    def run_script(self, env, admins):
        module = load_script()
        output = io.StringIO()
        with mock.patch.dict("os.environ", env, clear=False), mock.patch.object(module, "load_env"), \
                mock.patch.object(module, "read_admins", return_value=admins), redirect_stdout(output):
            code = module.main(["--thu-muc", self.project_with_env()])
        return code, output.getvalue()

    def project_with_env(self):
        """Thư mục dự án giả có file .env rỗng (script chỉ cần thấy file; load_env đã bị mock)."""
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        (Path(directory.name) / ".env").write_text("", encoding="utf-8")
        return directory.name

    def test_preflight_script_pass_and_fail_without_printing_secrets(self):
        secret = "S3cret-" + "k" * 40
        good_env = {"APP_ENV": "production", "SECRET_KEY": secret}
        strong_hash = generate_password_hash(STRONG)
        code, out = self.run_script(good_env, [("boss", "super_admin", 1, strong_hash)])
        self.assertEqual(code, 0, out)
        self.assertEqual(out.count("[ĐẠT]"), 4)
        self.assertNotIn(secret, out)
        self.assertNotIn(STRONG, out)
        self.assertNotIn(strong_hash, out)

        weak_hash = generate_password_hash("admin123")
        code, out = self.run_script({"APP_ENV": "development", "SECRET_KEY": "dev-secret-key"},
                                    [("admin", "super_admin", 0, weak_hash), ("nv", "staff", 1, "not-used")])
        self.assertEqual(code, 1)
        self.assertEqual(out.count("[KHÔNG ĐẠT]"), 4)          # không production, secret yếu, không super_admin hoạt động, có admin123
        self.assertNotIn(weak_hash, out)
        self.assertIn("admin", out)

    def test_preflight_script_reports_when_database_is_unreadable(self):
        module = load_script()
        output = io.StringIO()
        with mock.patch.dict("os.environ", {"APP_ENV": "production", "SECRET_KEY": "k" * 40}), \
                mock.patch.object(module, "load_env"), \
                mock.patch.object(module, "read_admins", side_effect=OSError("mật-khẩu-giả")), redirect_stdout(output):
            code = module.main(["--thu-muc", self.project_with_env()])
        self.assertEqual(code, 1)
        self.assertNotIn("mật-khẩu-giả", output.getvalue())

    def test_preflight_script_accepts_custom_project_dir_and_reports_missing_env(self):
        module = load_script()
        empty = tempfile.TemporaryDirectory()
        self.addCleanup(empty.cleanup)
        output = io.StringIO()
        with redirect_stdout(output):
            code = module.main(["--thu-muc", empty.name])
        self.assertEqual(code, 1)
        self.assertIn("Không thấy file .env", output.getvalue())
        self.assertEqual(module.project_dir(["--thu-muc", empty.name]), Path(empty.name).resolve())
        self.assertEqual(module.project_dir([]), Path(module.__file__).resolve().parent.parent)

    def test_preflight_script_rules_match_the_app_rules(self):
        module = load_script()
        for value in ("", "  ", None, "dev-secret-key", "abc", "x" * 40):
            self.assertEqual(module.secret_key_ok(value), secret_key_problem(value) is None, value)

    def test_preflight_script_only_selects(self):
        source = (Path(__file__).resolve().parent.parent / "scripts" / "kiem_tra_truoc_cap_nhat.py").read_text(encoding="utf-8")
        for word in ("INSERT", "UPDATE", "DELETE", "ALTER", "DROP", "CREATE", "commit("):
            self.assertNotIn(word, source.replace("SELECT username", ""), word)
