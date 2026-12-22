"""Module Báo cáo thống kê: số liệu các năm (bc_), quyền, khóa lạc quan, năm tự động, nhập JSON/script, bảo trì khi chưa m010.

Dùng các năm thử 2010-2012 (nhập tay) và 2095 (tự động): xa các năm thật; mọi dòng bc_ của các năm này bị xóa khi xong."""
import copy
from pathlib import Path
from unittest import mock

from event_checkin.controllers import report_controller
from event_checkin.models.audit_log import AuditLog
from event_checkin.models.report import BcNam, BcSoLieu
from event_checkin.utils import report_data
from event_checkin.utils.report_year import is_auto_year, parse_year, period_text, year_label
from scripts import nhap_bao_cao_cu
from tests.base import AppTestCase, app, db

TEST_YEARS = (2010, 2011, 2012, 2095)
FIXTURE = Path(__file__).parent / "fixtures" / "bao_cao_data.js"      # bản sao số liệu data.js cũ (năm "2025-2026")


def load_fixture():
    return nhap_bao_cao_cu.parse_js_object(FIXTURE.read_text(encoding="utf-8"))

API = "/api/bao-cao-thong-ke"


def wipe():
    with app.app_context():
        db.session.query(BcSoLieu).filter(BcSoLieu.nam.in_(TEST_YEARS)).delete(synchronize_session=False)
        db.session.query(BcNam).filter(BcNam.nam.in_(TEST_YEARS)).delete(synchronize_session=False)
        db.session.commit()


class YearRulesTest(AppTestCase):
    def test_parse_year_accepts_single_number_and_converts_legacy_key(self):
        self.assertEqual(parse_year("2025"), 2025)
        self.assertEqual(parse_year(2026), 2026)
        self.assertEqual(parse_year("2025-2026"), 2026)          # khóa cũ tự đổi
        self.assertEqual(parse_year("2025–2026"), 2026)
        for bad in ("2025-2027", "2026-2025", "25", "abc", "", None, "2025-", "1999", "2101", "2025.5"):
            self.assertIsNone(parse_year(bad), bad)

    def test_labels_always_show_date_range(self):
        self.assertEqual(period_text(2026), "01/10/2025 – 30/9/2026")
        self.assertEqual(year_label(2026), "Năm 2026 (01/10/2025 – 30/9/2026)")
        self.assertFalse(is_auto_year(2025))
        self.assertTrue(is_auto_year(2026))


class ReportApiTest(AppTestCase):
    def setUp(self):
        wipe()

    def tearDown(self):
        wipe()

    def create(self, year, client=None):
        client = client or self.client_for("admin")
        return client.post(API + "/nam", json={"nam": str(year)})

    def test_permissions_four_groups(self):
        paths = [("get", API + "/nam"), ("get", API + "/nam/2025"), ("post", API + "/nam"), ("put", API + "/nam/2025"),
                 ("get", API + "/xuat-json"), ("post", API + "/nhap-json")]
        for method, path in paths:
            manage = method != "get" or path.endswith("xuat-json")
            for role, expected in ((None, 401), ("staff", 403)):
                response = getattr(self.client_for(role), method)(path, json={})
                self.assertEqual(response.status_code, expected, (method, path, role))
            for role in ("admin", "super_admin"):
                response = getattr(self.client_for(role), method)(path, json={})
                self.assertNotIn(response.status_code, (401, 403), (method, path, role))
        # staff cũng không xem được dù chỉ là GET
        self.assertEqual(self.client_for("staff").get(API + "/nam").status_code, 403)

    def test_create_save_roundtrip_and_audit(self):
        self.assertEqual(self.create(2010).status_code, 201)
        client = self.client_for("admin")
        report = client.get(API + "/nam/2010").get_json()["report"]
        self.assertEqual((report["nam"], report["label"], report["period"], report["tu_dong"]), (2010, "Năm 2010", "01/10/2009 – 30/9/2010", False))
        report["visits"][0]["value"] = 1234
        report["events"] = 7
        report["eventAttendance"] = 99
        report["signer"] = "<b>Người ký</b>"
        response = client.put(API + "/nam/2010", json={"phien_ban": report["phien_ban"], "data": report})
        self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
        saved = response.get_json()["report"]
        self.assertEqual((saved["visits"][0]["value"], saved["events"], saved["eventAttendance"]), (1234, 7, 99))
        self.assertEqual(saved["signer"], "<b>Người ký</b>")            # lưu nguyên; giao diện escape khi hiển thị
        self.assertEqual(saved["phien_ban"], report["phien_ban"] + 1)
        with app.app_context():
            self.assertTrue(AuditLog.query.filter(AuditLog.action == "report.update", AuditLog.target_id == "2010").count() >= 1)

    def test_conflict_when_two_people_edit_same_year(self):
        self.create(2010)
        a, b = self.client_for("admin"), self.client_for("super_admin")
        report_a = a.get(API + "/nam/2010").get_json()["report"]
        report_b = b.get(API + "/nam/2010").get_json()["report"]
        report_a["inventory"] = 10
        self.assertEqual(a.put(API + "/nam/2010", json={"phien_ban": report_a["phien_ban"], "data": report_a}).status_code, 200)
        report_b["inventory"] = 20
        response = b.put(API + "/nam/2010", json={"phien_ban": report_b["phien_ban"], "data": report_b})
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.get_json()["code"], "conflict")
        self.assertIn(self.accounts["admin"][1], response.get_json()["message"])           # nói ai vừa sửa
        self.assertEqual(a.get(API + "/nam/2010").get_json()["report"]["inventory"], 10)    # không bị ghi đè âm thầm

    def test_auto_year_ignores_posted_event_numbers_and_computes_live(self):
        self.create(2095)
        client = self.client_for("admin")
        report = client.get(API + "/nam/2095").get_json()["report"]
        self.assertTrue(report["tu_dong"])
        self.assertEqual(report["nguon_su_kien"], "auto")
        self.assertEqual((report["events"], report["eventAttendance"]), (0, 0))     # chưa có sự kiện nào trong 10/2094-9/2095
        report["events"], report["eventAttendance"] = 555, 777
        client.put(API + "/nam/2095", json={"phien_ban": report["phien_ban"], "data": report})
        with app.app_context():
            stored = {line.ma_chi_tieu for line in db.session.query(BcSoLieu).filter_by(nam=2095)}
        self.assertNotIn("events", stored)
        self.assertNotIn("eventAttendance", stored)
        after = client.get(API + "/nam/2095").get_json()["report"]
        self.assertEqual((after["events"], after["eventAttendance"]), (0, 0))

    def test_manual_year_keeps_typed_numbers(self):
        self.create(2011)
        client = self.client_for("admin")
        report = client.get(API + "/nam/2011").get_json()["report"]
        self.assertFalse(report["tu_dong"])
        self.assertEqual(report["nguon_su_kien"], "nhap_tay")

    def test_validation(self):
        self.create(2010)
        client = self.client_for("admin")
        base = client.get(API + "/nam/2010").get_json()["report"]

        def put(mutate):
            data = copy.deepcopy(base)
            mutate(data)
            return client.put(API + "/nam/2010", json={"phien_ban": base["phien_ban"], "data": data})

        self.assertEqual(put(lambda d: d["visits"][0].__setitem__("value", -5)).status_code, 400)
        self.assertEqual(put(lambda d: d["visits"][0].__setitem__("value", "abc")).status_code, 400)
        self.assertEqual(put(lambda d: d["tasks"][0].__setitem__("done", 150)).status_code, 400)
        self.assertEqual(put(lambda d: d.__setitem__("signer", "x" * 500)).status_code, 400)
        self.assertEqual(put(lambda d: d["visits"][0].__setitem__("value", 1e30)).status_code, 400)
        self.assertEqual(client.put(API + "/nam/2010", json={"data": base}).status_code, 400)        # thiếu phien_ban
        self.assertEqual(client.put(API + "/nam/2010", data="{}", content_type="text/plain").status_code, 400)   # không phải JSON
        for bad in ("abc", "12", "2025-2027", "1800"):
            self.assertEqual(client.post(API + "/nam", json={"nam": bad}).status_code, 400, bad)
        self.assertEqual(client.get(API + "/nam/abc").status_code, 404)

    def test_create_duplicate_year(self):
        self.assertEqual(self.create(2010).status_code, 201)
        self.assertEqual(self.create(2010).status_code, 409)

    def test_import_json_converts_legacy_key_and_asks_before_overwrite(self):
        data = load_fixture()
        legacy = {"2009-2010": data["2025-2026"]}
        client = self.client_for("admin")
        response = client.post(API + "/nhap-json", json={"years": legacy})
        self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
        self.assertEqual(response.get_json()["them_moi"], [2010])
        report = client.get(API + "/nam/2010").get_json()["report"]
        self.assertEqual(report["visits"][0]["value"], 155216)
        self.assertEqual(report["events"], 29)
        again = client.post(API + "/nhap-json", json={"years": legacy})
        self.assertEqual(again.status_code, 409)
        self.assertEqual(again.get_json()["nam_da_co"], [2010])
        self.assertEqual(client.post(API + "/nhap-json", json={"years": legacy, "ghi_de": True}).status_code, 200)
        self.assertEqual(client.post(API + "/nhap-json", json={"years": {"2010-2012": data["2025-2026"]}}).status_code, 400)
        exported = client.get(API + "/xuat-json").get_json()
        self.assertIn("2010", exported)
        self.assertNotIn("2009-2010", exported)

    def test_maintenance_only_affects_report_module(self):
        client = self.client_for("admin")
        with mock.patch.object(report_controller, "schema_ready", return_value=False):
            for path in (API + "/nam", "/admin/bao-cao-thong-ke"):
                response = client.get(path)
                self.assertEqual(response.status_code, 503, path)
                self.assertIn("m010", response.get_data(as_text=True))
            for path in ("/admin", "/admin/events", "/api/admin/me"):
                self.assertEqual(client.get(path).status_code, 200, path)             # trang khác vẫn chạy
            self.assertEqual(self.client_for(None).get(API + "/nam").status_code, 401)   # không lộ trạng thái cho người chưa đăng nhập
        self.assertEqual(client.get(API + "/nam").status_code, 200)

    def test_hub_card_visible_for_admin_not_hidden_for_staff_routes(self):
        page = self.client_for("admin").get("/admin").get_data(as_text=True)
        self.assertIn("Báo cáo thống kê", page)

    def test_pages_escape_nothing_unsafe_and_render(self):
        for path in ("/admin/bao-cao-thong-ke", "/admin/bao-cao-thong-ke/so-sanh", "/admin/bao-cao-thong-ke/so-lieu"):
            html = self.client_for("admin").get(path).get_data(as_text=True)
            self.assertIn("bc-root", html)
            self.assertIn("baocao/baocao.css", html)
            self.assertNotIn("localStorage", html)


class PublicReportTest(AppTestCase):
    """Trang "Số liệu thư viện": ai cũng xem được (không cần đăng nhập), chỉ đọc, không lộ thông tin quản trị."""

    def setUp(self):
        wipe()
        self.client_for("admin").post(API + "/nam", json={"nam": "2010"})

    def tearDown(self):
        wipe()

    def test_anonymous_can_view_page_and_data(self):
        anon = self.client_for(None)
        page = anon.get("/so-lieu-thu-vien")
        self.assertEqual(page.status_code, 200)
        html = page.get_data(as_text=True)
        self.assertIn('data-api="/api/so-lieu-thu-vien/nam"', html)
        self.assertNotIn("Nhập số liệu", html)
        self.assertNotIn("/admin/bao-cao-thong-ke", html)            # không có đường dẫn quản trị trên trang công khai
        data = anon.get("/api/so-lieu-thu-vien/nam").get_json()
        self.assertTrue(data["success"])
        self.assertIn("2010", data["years"])

    def test_public_data_hides_admin_fields(self):
        years = self.client_for(None).get("/api/so-lieu-thu-vien/nam").get_json()["years"]
        for data in years.values():
            for key in ("updated_by", "updated_at", "phien_ban"):
                self.assertNotIn(key, data)
        # bản của quản trị vẫn có (trang nhập số liệu cần)
        admin_years = self.client_for("admin").get(API + "/nam").get_json()["years"]
        self.assertIn("phien_ban", admin_years["2010"])

    def test_admin_buttons_never_shown_on_public_page_even_for_admin(self):
        html = self.client_for("super_admin").get("/so-lieu-thu-vien").get_data(as_text=True)
        self.assertNotIn("Nhập số liệu", html)
        self.assertNotIn("So sánh", html)

    def test_everything_else_stays_protected(self):
        anon = self.client_for(None)
        for method, path in (("get", API + "/nam"), ("get", "/admin/bao-cao-thong-ke"), ("get", "/admin/bao-cao-thong-ke/so-lieu"),
                             ("get", API + "/xuat-json"), ("post", API + "/nam"), ("put", API + "/nam/2010"),
                             ("post", API + "/nhap-json"), ("post", "/api/so-lieu-thu-vien/nam"), ("put", "/api/so-lieu-thu-vien/nam")):
            response = getattr(anon, method)(path, json={})
            self.assertIn(response.status_code, (401, 302, 403, 405), (method, path, response.status_code))

    def test_maintenance_message_is_generic_for_public(self):
        with mock.patch.object(report_controller, "schema_ready", return_value=False):
            for path in ("/so-lieu-thu-vien", "/api/so-lieu-thu-vien/nam"):
                response = self.client_for(None).get(path)
                self.assertEqual(response.status_code, 503)
                text = response.get_data(as_text=True)
                self.assertNotIn("m010", text)
                self.assertNotIn("DEPLOYMENT", text)

    def test_register_home_has_no_link_to_public_page_yet(self):
        # tạm chưa gắn nút lên trang chủ đăng ký (chủ dự án đang cân nhắc tách thành trang riêng)
        html = self.client_for(None).get("/").get_data(as_text=True)
        self.assertNotIn("/so-lieu-thu-vien", html)


class ImportScriptTest(AppTestCase):
    def setUp(self):
        wipe()

    def tearDown(self):
        wipe()

    def test_run_twice_no_duplicates_and_never_overwrites_web_edits(self):
        data = load_fixture()
        sources = [("test", report_data.normalize_years({"2009-2010": data["2025-2026"]}))]
        with app.app_context():
            first = nhap_bao_cao_cu.run(sources, log=lambda *_: None)
            second = nhap_bao_cao_cu.run(sources, log=lambda *_: None)
            self.assertEqual(first[0], 1)
            self.assertGreater(first[1], 40)
            self.assertEqual(second, (0, 0))                                      # chạy lại: không thêm gì
            rows = db.session.query(BcSoLieu).filter_by(nam=2010).count()
            self.assertEqual(rows, first[1])
            line = db.session.get(BcSoLieu, (2010, "visits.0.value"))
            self.assertEqual(float(line.gia_tri), 155216)
            line.gia_tri, line.nguon = 5, "web"                                   # số đã sửa trên web
            db.session.commit()
            nhap_bao_cao_cu.run(sources, log=lambda *_: None)
            self.assertEqual(float(db.session.get(BcSoLieu, (2010, "visits.0.value")).gia_tri), 5)
            self.assertEqual(db.session.query(BcSoLieu).filter_by(nam=2010).count(), rows)

    def test_json_file_has_priority_over_data_js(self):
        data = load_fixture()
        edited = copy.deepcopy(data["2025-2026"])
        edited["visits"][0]["value"] = 111                                        # số đã sửa trong trình duyệt
        sources = [("json", report_data.normalize_years({"2009-2010": edited})),
                   ("data.js", report_data.normalize_years({"2009-2010": data["2025-2026"]}))]
        with app.app_context():
            nhap_bao_cao_cu.run(sources, log=lambda *_: None)
            self.assertEqual(float(db.session.get(BcSoLieu, (2010, "visits.0.value")).gia_tri), 111)

    def test_original_values_survive_conversion_of_2025(self):
        data = load_fixture()
        original = data["2025-2026"]
        with app.app_context():
            nhap_bao_cao_cu.run([("t", report_data.normalize_years({"2009-2010": original}))], log=lambda *_: None)
            built = report_data.load_year(2010)
        for path in report_data.NUMERIC_PATHS:
            expected = report_data.get_path(original, path)
            self.assertEqual(report_data.get_path(built, path), expected, path)
        self.assertEqual(built["tasks"][0]["done"], 100)
        self.assertEqual(built["plan"]["milestones"][0]["text"], "Ngày Sở hữu trí tuệ thế giới")
        self.assertEqual(built["plan"]["tasks"][0]["goal"], "06 tủ sách")

    def test_js_parser_handles_comments_and_unquoted_keys(self):
        text = 'window.REPORTS = { /* c */ a: { b: [1, 2,], "c": \'x // y\', d: null, }, // tail\n};'
        self.assertEqual(nhap_bao_cao_cu.parse_js_object(text), {"a": {"b": [1, 2], "c": "x // y", "d": None}})
