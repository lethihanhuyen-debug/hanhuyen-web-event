"""Số sự kiện / lượt đăng ký của năm báo cáo (report_events.year_totals): chỉ đếm đã bắt đầu, bỏ hủy/nháp, mỗi người 1 lượt/sự kiện.

Dùng năm báo cáo 2090 (01/10/2089 – 30/09/2090, xa tương lai, không đụng sự kiện thật/thử khác trong DB thử); mọi dữ liệu tạo ra được xóa khi xong."""
from datetime import datetime, timedelta
from unittest import mock

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from event_checkin.models.event import Event
from event_checkin.models.registration import STATUS_CANCELLED, Registration
from event_checkin.models.user import User
from event_checkin.utils import report_events
from tests.base import AppTestCase, app, db

YEAR = 2090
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

    def totals(self):
        with app.app_context():
            return report_events.year_totals(YEAR)      # giờ "bây giờ" lấy từ self.at()

    # ---- quy tắc đếm ----
    def test_counts_events_and_registrations_of_the_year(self):
        # 6 sự kiện thử nằm trong năm báo cáo 2090; đăng ký đã hủy không tính, sự kiện 0 đăng ký vẫn tính,
        # người 0 đăng ký 4 sự kiện tính 4 lượt (before 1 + first 2 + mid 3 + empty 0 + last 1 + after 1 = 8)
        self.assertEqual(self.totals(), (6, 8))

    def test_year_boundaries(self):
        with app.app_context():
            self.assertEqual(report_events.year_totals(2089), (0, 0))      # 01/10/2088 – 30/09/2089: không có sự kiện nào
            self.assertEqual(report_events.year_totals(2091), (0, 0))

    def test_only_started_events_are_counted(self):
        # Mốc "bây giờ" quyết định: sự kiện chưa bắt đầu không tính, đúng lúc bắt đầu thì tính (<=).
        self.at(datetime(2090, 3, 15, 7, 59, 59))
        self.assertEqual(self.totals(), (2, 3))              # before + first
        self.at(datetime(2090, 3, 15, 8, 0, 0))              # đúng giờ bắt đầu của "mid"
        self.assertEqual(self.totals(), (3, 6))
        self.at(datetime(2090, 3, 31, 23, 59, 59))           # "last" vừa bắt đầu
        self.assertEqual(self.totals(), (5, 7))
        self.at(datetime(2089, 10, 1))                       # cả năm còn ở tương lai
        self.assertEqual(self.totals(), (0, 0))

    def test_ongoing_and_ended_events_are_counted(self):
        # "mid" kéo dài 2 ngày: lúc đang diễn ra (16/3) và sau khi kết thúc (1/6) đều tính
        self.at(datetime(2090, 3, 16, 12, 0))
        self.assertEqual(self.totals(), (3, 6))
        self.at(NOW)
        self.assertEqual(self.totals(), (6, 8))

    def test_cancelled_and_draft_events_and_their_registrations_are_not_counted(self):
        before = self.totals()
        self._make_event("Sự kiện đã hủy", datetime(2090, 3, 10, 9, 0), status="cancelled", people=(0, 1, 2))
        self._make_event("Sự kiện nháp", datetime(2090, 3, 11, 9, 0), status="Draft", people=(0,))
        self._make_event("Sự kiện bình thường", datetime(2090, 3, 12, 9, 0), status="ended", people=(0, 1))
        self.assertEqual(self.totals(), (before[0] + 1, before[1] + 2))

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
        # cách đếm là DISTINCT theo người: đối chiếu với SQL đếm người khác nhau
        with app.app_context():
            expected = db.session.execute(text(
                "SELECT COUNT(DISTINCT r.event_id, r.ma_cbsv) FROM registrations r JOIN events e ON e.id = r.event_id "
                "WHERE r.trang_thai = 'active' AND e.ngay_bat_dau >= '2089-10-01' AND e.ngay_bat_dau < '2090-10-01'")).scalar()
        self.assertEqual(self.totals()[1], expected)
