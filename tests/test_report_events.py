"""Số sự kiện / lượt đăng ký của module Báo cáo thống kê: quy tắc đếm, biên ngày, tham số sai, quyền, Excel, riêng tư.

Dùng tháng 3/2090 (xa tương lai, không đụng sự kiện thật/thử khác trong DB thử); mọi dữ liệu tạo ra được xóa khi xong."""
from datetime import datetime, timedelta
from io import BytesIO
from unittest import mock

from openpyxl import load_workbook
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from event_checkin.models.audit_log import AuditLog
from event_checkin.models.event import Event
from event_checkin.models.registration import STATUS_CANCELLED, Registration
from event_checkin.models.user import User
from event_checkin.utils import report_data, report_events
from tests.base import AppTestCase, app, db

FROM, TO = "2090-03-01", "2090-03-31"
URL = "/api/bao-cao-thong-ke/su-kien"
# "Bây giờ" cố định (sau mọi sự kiện thử) để kết quả không phụ thuộc đồng hồ máy; test từng mốc dùng at().
NOW = datetime(2090, 6, 1, 12, 0, 0)


class ReportEventsTest(AppTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        tag = cls.suffix.upper()
        cls.codes = [f"RP{tag}{i}" for i in range(1, 5)]
        spec = [  # (khóa, tên, bắt đầu, số người đăng ký active, số đăng ký đã hủy)
            ("before", "Trước kỳ", datetime(2090, 2, 28, 23, 59, 59), [0], 0),
            ("first", "=HYPERLINK(\"http://x\")Đầu kỳ", datetime(2090, 3, 1, 0, 0, 0), [0, 1], 1),
            ("mid", "Giữa kỳ (nhiều ngày)", datetime(2090, 3, 15, 8, 0), [0, 2, 3], 0),
            ("empty", "Không ai đăng ký", datetime(2090, 3, 20, 8, 0), [], 0),
            ("last", "Cuối kỳ", datetime(2090, 3, 31, 23, 59, 59), [0], 0),
            ("after", "Sau kỳ", datetime(2090, 4, 1, 0, 0, 0), [0], 0),
        ]
        with app.app_context():
            for index, code in enumerate(cls.codes):
                db.session.add(User(ma_cbsv=code, ho_ten=f"Tên bí mật {index}{tag}", email=f"bimat{index}{tag.lower()}@example.com"))
            db.session.flush()
            cls.event_ids = {}
            for key, name, begins, people, cancelled in spec:
                event = Event(
                    ten_su_kien=f"{name} {tag}" if not name.startswith("=") else name, dia_diem="x",
                    ngay_bat_dau=begins, ngay_ket_thuc=begins + timedelta(days=2), thang=begins.month, nam=begins.year,
                    thoi_gian_mo_dang_ky=begins - timedelta(days=30), thoi_gian_dong_dang_ky=begins - timedelta(days=1),
                    created_by=cls.accounts["super_admin"][0],
                )
                db.session.add(event)
                db.session.flush()
                cls.event_ids[key] = event.id
                for person in people:
                    db.session.add(Registration(ma_cbsv=cls.codes[person], event_id=event.id))
                if cancelled:
                    db.session.add(Registration(ma_cbsv=cls.codes[3], event_id=event.id, trang_thai=STATUS_CANCELLED))
            db.session.commit()

    @classmethod
    def tearDownClass(cls):
        with app.app_context():
            ids = list(cls.event_ids.values())
            Registration.query.filter(Registration.event_id.in_(ids)).delete(synchronize_session=False)
            Event.query.filter(Event.id.in_(ids)).delete(synchronize_session=False)
            User.query.filter(User.ma_cbsv.in_(cls.codes)).delete(synchronize_session=False)
            db.session.commit()
        super().tearDownClass()

    def setUp(self):
        super().setUp()
        self.at(NOW)

    def at(self, moment):
        """Đặt giờ Việt Nam hiện tại của module báo cáo (đổi được nhiều lần trong một test)."""
        for target in ("event_checkin.utils.report_events.now_vn_naive", "event_checkin.utils.report_data.now_vn_naive"):
            patcher = mock.patch(target, return_value=moment)
            patcher.start()
            self.addCleanup(patcher.stop)

    def _make_event(self, name, begins, status="upcoming", people=(0,)):
        with app.app_context():
            event = Event(ten_su_kien=name, dia_diem="x", ngay_bat_dau=begins, ngay_ket_thuc=begins + timedelta(days=1),
                          thang=begins.month, nam=begins.year, thoi_gian_mo_dang_ky=begins - timedelta(days=30),
                          thoi_gian_dong_dang_ky=begins - timedelta(days=1), trang_thai=status,
                          created_by=self.accounts["super_admin"][0])
            db.session.add(event)
            db.session.flush()
            for person in people:
                db.session.add(Registration(ma_cbsv=self.codes[person], event_id=event.id))
            db.session.commit()
            event_id = event.id
        self.addCleanup(self._drop_event, event_id)
        return event_id

    @staticmethod
    def _drop_event(event_id):
        with app.app_context():
            Registration.query.filter_by(event_id=event_id).delete()
            Event.query.filter_by(id=event_id).delete()
            db.session.commit()

    def get(self, role="admin", frm=FROM, to=TO, path=URL):
        return self.client_for(role).get(f"{path}?from={frm}&to={to}")

    # ---- quy tắc đếm ----
    def test_boundaries_zero_registrations_cancelled_and_multi_person(self):
        data = self.get().get_json()
        names = [item["ten_su_kien"] for item in data["events"]]
        self.assertEqual(len(names), 4)                    # first, mid, empty, last; before/after nằm ngoài kỳ
        self.assertEqual(data["total_events"], 4)
        counts = {item["id"]: item["luot_dang_ky"] for item in data["events"]}
        self.assertEqual(counts[self.event_ids["first"]], 2)   # đăng ký đã hủy không tính
        self.assertEqual(counts[self.event_ids["mid"]], 3)
        self.assertEqual(counts[self.event_ids["empty"]], 0)   # sự kiện 0 đăng ký vẫn tính
        self.assertEqual(counts[self.event_ids["last"]], 1)    # 23:59:59 ngày cuối vẫn thuộc kỳ
        self.assertEqual(data["total_registrations"], 6)       # người 0 đăng ký 3 sự kiện tính 3 lượt
        self.assertNotIn(self.event_ids["before"], counts)
        self.assertNotIn(self.event_ids["after"], counts)

    def test_only_started_events_are_counted(self):
        # Mốc "bây giờ" quyết định: sự kiện chưa bắt đầu không tính, đúng lúc bắt đầu thì tính (<=).
        self.at(datetime(2090, 3, 15, 7, 59, 59))
        data = self.get().get_json()
        self.assertEqual((data["total_events"], data["total_registrations"]), (1, 2))      # chỉ "first"
        self.at(datetime(2090, 3, 15, 8, 0, 0))                                            # đúng giờ bắt đầu của "mid"
        data = self.get().get_json()
        self.assertEqual((data["total_events"], data["total_registrations"]), (2, 5))
        self.at(datetime(2090, 3, 31, 23, 59, 59))                                         # "last" vừa bắt đầu
        self.assertEqual(self.get().get_json()["total_events"], 4)
        self.at(datetime(2090, 2, 1))                                                      # cả kỳ còn ở tương lai
        data = self.get().get_json()
        self.assertEqual((data["total_events"], data["total_registrations"], data["events"]), (0, 0, []))
        # tháng chưa tới vẫn có dòng, bằng 0
        self.assertEqual([(m["events"], m["registrations"]) for m in data["months"]], [(0, 0)])

    def test_ongoing_and_ended_events_are_counted(self):
        # "mid" kéo dài 2 ngày: lúc đang diễn ra (16/3) và sau khi kết thúc (1/6) đều tính
        self.at(datetime(2090, 3, 16, 12, 0))
        self.assertIn(self.event_ids["mid"], [e["id"] for e in self.get().get_json()["events"]])
        self.at(NOW)
        self.assertIn(self.event_ids["mid"], [e["id"] for e in self.get().get_json()["events"]])

    def test_cancelled_and_draft_events_and_their_registrations_are_not_counted(self):
        before = self.get().get_json()
        cancelled = self._make_event("Sự kiện đã hủy", datetime(2090, 3, 10, 9, 0), status="cancelled", people=(0, 1, 2))
        draft = self._make_event("Sự kiện nháp", datetime(2090, 3, 11, 9, 0), status="Draft", people=(0,))
        ok = self._make_event("Sự kiện bình thường", datetime(2090, 3, 12, 9, 0), status="ended", people=(0, 1))
        data = self.get().get_json()
        ids = [e["id"] for e in data["events"]]
        self.assertNotIn(cancelled, ids)
        self.assertNotIn(draft, ids)
        self.assertIn(ok, ids)
        self.assertEqual((data["total_events"], data["total_registrations"]),
                         (before["total_events"] + 1, before["total_registrations"] + 2))
        self.assertEqual(sum(m["events"] for m in data["months"]), data["total_events"])
        # cùng quy tắc ở năm tự động (năm báo cáo 2089 = 01/10/2089 – 30/09/2090)
        with app.app_context():
            self.assertEqual(report_events.year_totals(2089, now=NOW), (data["total_events"] + 2, data["total_registrations"] + 2))

    def test_one_person_counts_once_per_event_and_db_forbids_duplicates(self):
        # database đã có unique (ma_cbsv, event_id): không thể có 2 dòng đăng ký của cùng một người trong một sự kiện
        with app.app_context():
            db.session.add(Registration(ma_cbsv=self.codes[0], event_id=self.event_ids["mid"]))
            with self.assertRaises(IntegrityError):
                db.session.flush()
            db.session.rollback()
            indexes = [row for row in db.session.execute(text("SHOW INDEX FROM registrations"))
                       if row[2] == "uq_registrations_user_event" and row[1] == 0]
            self.assertEqual(sorted(row[4] for row in indexes), ["event_id", "ma_cbsv"])
        data = self.get().get_json()
        self.assertEqual({e["id"]: e["luot_dang_ky"] for e in data["events"]}[self.event_ids["mid"]], 3)
        # cách đếm là DISTINCT theo người: đối chiếu với SQL đếm người khác nhau
        with app.app_context():
            expected = db.session.execute(text(
                "SELECT COUNT(DISTINCT r.event_id, r.ma_cbsv) FROM registrations r JOIN events e ON e.id = r.event_id "
                "WHERE r.trang_thai = 'active' AND e.ngay_bat_dau >= '2090-03-01' AND e.ngay_bat_dau < '2090-04-01'")).scalar()
        self.assertEqual(data["total_registrations"], expected)

    def test_year_totals_use_the_same_rules_and_cutoff(self):
        with app.app_context():
            self.assertEqual(report_events.year_totals(2089, now=NOW), (6, 8))
            self.assertEqual(report_events.year_totals(2089, now=datetime(2090, 3, 15, 8, 0)), (3, 6))
            self.assertEqual(report_events.year_totals(2089, now=datetime(2089, 10, 1)), (0, 0))

    def test_api_and_excel_say_data_as_of(self):
        self.at(datetime(2090, 3, 20, 8, 0))
        data = self.get().get_json()
        self.assertEqual(data["tinh_den"], "20/03/2090 08:00")
        workbook = load_workbook(BytesIO(self.get(path=URL + "/xuat-excel").data))
        summary = [str(row[0]) for row in workbook["Tổng hợp"].iter_rows(values_only=True) if row[0]]
        self.assertIn("Số liệu tính đến: 20/03/2090 08:00 (giờ Việt Nam)", summary)
        self.assertEqual(workbook["Tổng hợp"]["B6"].value, 3)          # first, mid, empty đã bắt đầu; last chưa

    def test_months_include_zero_months(self):
        data = self.get(frm="2090-02-01", to="2090-05-31").get_json()
        by_month = {m["month"]: m for m in data["months"]}
        self.assertEqual(list(by_month), ["2090-02", "2090-03", "2090-04", "2090-05"])
        self.assertEqual((by_month["2090-02"]["events"], by_month["2090-02"]["registrations"]), (1, 1))
        self.assertEqual((by_month["2090-03"]["events"], by_month["2090-03"]["registrations"]), (4, 6))
        self.assertEqual((by_month["2090-04"]["events"], by_month["2090-04"]["registrations"]), (1, 1))
        self.assertEqual((by_month["2090-05"]["events"], by_month["2090-05"]["registrations"]), (0, 0))   # tháng bằng 0 vẫn có

    def test_matches_direct_sql(self):
        data = self.get().get_json()
        with app.app_context():
            events, regs = db.session.execute(text(
                "SELECT COUNT(DISTINCT e.id), COUNT(r.id) FROM events e "
                "LEFT JOIN registrations r ON r.event_id = e.id AND r.trang_thai = 'active' "
                "WHERE e.ngay_bat_dau >= '2090-03-01 00:00:00' AND e.ngay_bat_dau < '2090-04-01 00:00:00'")).one()
        self.assertEqual((data["total_events"], data["total_registrations"]), (events, regs))

    def test_empty_period_has_zeros_not_errors(self):
        data = self.get(frm="2091-01-01", to="2091-01-31").get_json()
        self.assertEqual((data["total_events"], data["total_registrations"], data["events"]), (0, 0, []))

    # ---- tham số sai ----
    def test_bad_parameters_return_400_in_vietnamese(self):
        for frm, to in [("2090-3-1", TO), (FROM, "31/03/2090"), ("abc", TO), ("", TO), (FROM, ""),
                        ("2090-02-30", TO), (TO, FROM), (FROM, "2090-03-01'; DROP TABLE events;--")]:
            response = self.get(frm=frm, to=to)
            self.assertEqual(response.status_code, 400, (frm, to))
            self.assertFalse(response.get_json()["success"])
            self.assertTrue(any(ch in response.get_json()["message"] for ch in "ăâêôơưđ"), response.get_json())
        self.assertEqual(self.client_for("admin").get(URL).status_code, 400)
        self.assertEqual(self.get(frm="2000-01-01", to="2090-01-01").status_code, 400)   # quá dài

    # ---- quyền: chưa đăng nhập / staff / admin / super_admin ----
    def test_permissions_for_four_groups(self):
        for path in (URL, URL + "/xuat-excel"):
            self.assertEqual(self.get(role=None, path=path).status_code, 401, path)
            self.assertEqual(self.get(role="staff", path=path).status_code, 403, path)
            self.assertEqual(self.get(role="admin", path=path).status_code, 200, path)
            self.assertEqual(self.get(role="super_admin", path=path).status_code, 200, path)
        for path in ("/admin/bao-cao-thong-ke", "/admin/bao-cao-thong-ke/so-sanh", "/admin/bao-cao-thong-ke/so-lieu"):
            self.assertEqual(self.client_for().get(path).status_code, 302, path)           # chuyển tới trang đăng nhập
            staff = self.client_for("staff").get(path)
            self.assertEqual(staff.status_code, 302, path)
            self.assertNotIn("bao-cao", staff.headers["Location"])                           # về trang của staff
            self.assertEqual(self.client_for("admin").get(path).status_code, 200, path)
            self.assertEqual(self.client_for("super_admin").get(path).status_code, 200, path)

    # ---- riêng tư + Excel ----
    def test_no_personal_data_in_api_or_excel(self):
        body = self.get().get_data(as_text=True)
        for secret in ("Tên bí mật", "bimat", "@example.com", self.codes[0]):
            self.assertNotIn(secret, body)
        response = self.get(path=URL + "/xuat-excel")
        self.assertIn("spreadsheetml", response.mimetype)
        workbook = load_workbook(BytesIO(response.data))
        everything = " ".join(str(cell.value) for sheet in workbook for row in sheet.iter_rows() for cell in row if cell.value is not None)
        for secret in ("Tên bí mật", "bimat", "@example.com", self.codes[0]):
            self.assertNotIn(secret, everything)

    def test_excel_shows_period_exported_time_and_keeps_formula_text(self):
        workbook = load_workbook(BytesIO(self.get(path=URL + "/xuat-excel").data))
        summary = [row[0] for row in workbook["Tổng hợp"].iter_rows(values_only=True) if row[0]]
        self.assertTrue(any("01/03/2090 – 31/03/2090" in str(cell) for cell in summary))
        self.assertTrue(any("Xuất lúc:" in str(cell) and "giờ Việt Nam" in str(cell) for cell in summary))
        rows = list(workbook["Danh sách sự kiện"].iter_rows())
        self.assertEqual(len(rows) - 1, 4)
        formula_cells = [row[1] for row in rows[1:] if str(row[1].value).startswith("=")]
        self.assertEqual(len(formula_cells), 1)
        self.assertEqual(formula_cells[0].data_type, "s")       # chữ, không phải công thức
        self.assertEqual(workbook["Tổng hợp"]["B6"].value, 4)
        self.assertEqual(workbook["Tổng hợp"]["B7"].value, 6)

    def test_excel_export_is_audited(self):
        self.get(path=URL + "/xuat-excel")
        with app.app_context():
            self.assertTrue(AuditLog.query.filter(AuditLog.action == "export.report_events",
                                                  AuditLog.created_at >= self.started_at).count() >= 1)
