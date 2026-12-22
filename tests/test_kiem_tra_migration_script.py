"""Test script scripts/kiem_tra_migration.py (chạy file SQL chỉ-đọc, thay cho `mysql < file.sql` vốn không dùng được trong PowerShell)."""
import importlib.util
import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent


def load_script():
    spec = importlib.util.spec_from_file_location("kiem_tra_migration", ROOT / "scripts" / "kiem_tra_migration.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class MigrationCheckScriptTest(unittest.TestCase):
    def setUp(self):
        self.module = load_script()
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        (Path(self.dir.name) / ".env").write_text("", encoding="utf-8")

    def run_main(self, rows=None, extra=()):
        out = io.StringIO()
        with mock.patch.object(self.module, "run", return_value=rows), redirect_stdout(out):
            code = self.module.main(["--thu-muc", self.dir.name, *extra])
        return code, out.getvalue()

    def test_real_sql_file_is_select_only_and_one_statement(self):
        statements = self.module.split_statements((ROOT / "scripts" / "kiem_tra_migration.sql").read_text(encoding="utf-8"))
        self.assertEqual(len(statements), 1)
        self.assertIsNone(self.module.check_read_only(statements))

    def test_refuses_non_select(self):
        for text in ("DROP TABLE admins;", "SELECT 1; DELETE FROM admins;", "-- chi chu thich\n", "UPDATE a SET b=1"):
            self.assertIsNotNone(self.module.check_read_only(self.module.split_statements(text)), text)

    def test_all_dat_exit_0_and_chua_exit_1(self):
        code, out = self.run_main([("m006", "cot a", "DAT")])
        self.assertEqual(code, 0, out)
        code, out = self.run_main([("m006", "cot a", "DAT"), ("m009", "cot b", "CHUA")])
        self.assertEqual(code, 1)
        self.assertIn("m009", out)

    def test_missing_env_or_sql_file(self):
        out = io.StringIO()
        with tempfile.TemporaryDirectory() as empty, redirect_stdout(out):
            self.assertEqual(self.module.main(["--thu-muc", empty]), 1)
        self.assertIn("Không thấy file .env", out.getvalue())
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(self.module.main(["--thu-muc", self.dir.name, "--sql", str(Path(self.dir.name) / "khong-co.sql")]), 1)

    def test_connection_error_never_prints_error_text(self):
        out = io.StringIO()
        with mock.patch.object(self.module, "run", side_effect=OSError("mat-khau-gia")), redirect_stdout(out):
            code = self.module.main(["--thu-muc", self.dir.name])
        self.assertEqual(code, 1)
        self.assertNotIn("mat-khau-gia", out.getvalue())

    def test_unknown_column_is_reported_as_not_done(self):
        out = io.StringIO()
        with mock.patch.object(self.module, "run", side_effect=Exception(1054, "Unknown column 'token'")), redirect_stdout(out):
            code = self.module.main(["--thu-muc", self.dir.name])
        self.assertEqual(code, 1)
        self.assertIn("CHƯA đạt", out.getvalue())


if __name__ == "__main__":
    unittest.main()
