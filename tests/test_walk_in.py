"""Check-in bằng QR và check-in tại chỗ; walk-in không bị mất ở chứng chỉ, quay số, thống kê, danh sách, xuất file."""
import csv
from datetime import timedelta
from io import BytesIO, StringIO
from unittest import mock

from openpyxl import load_workbook

from tests.base import AppTestCase, app, db, test_don_vi_id

from event_checkin.certificates import mailer
from event_checkin.certificates.validators import validate_certificate_eligibility
from event_checkin.controllers.lucky_draw_controller import _participants
from event_checkin.models.checkin_record import CheckinRecord
from event_checkin.models.event import Event
from event_checkin.models.registration import Registration
from event_checkin.models.user import User
from event_checkin.utils import qr
from event_checkin.utils.kpi_totals import year_totals
from event_checkin.utils.timezone import now_vn_naive


def guest(key):
    """Họ tên thử không chứa chữ số (server từ chối họ tên có số)."""
    return "Khách " + key.translate(str.maketrans("0123456789", "abcdefghij"))


class WalkInBase(AppTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.don_vi_id = test_don_vi_id()
        cls.prefix = f"WI{cls.suffix}".upper()
        with app.app_context():
            now = now_vn_naive()
            ids = []
            for n in (1, 2):
                event = Event(ten_su_kien=f"Walk {n} {cls.suffix}", ngay_bat_dau=now - timedelta(hours=1),
                              ngay_ket_thuc=now + timedelta(hours=2), thang=now.month, nam=now.year,
                              so_luong_toi_da=1 if n == 1 else None,
                              thoi_gian_mo_dang_ky=now - timedelta(days=5), thoi_gian_dong_dang_ky=now - timedelta(days=1),
                              created_by=cls.accounts["admin"][0])
                db.session.add(event)
                db.session.flush()
                ids.append(event.id)
            db.session.commit()
            cls.event_id, cls.other_event_id = ids

    @classmethod
    def tearDownClass(cls):
        with app.app_context():
            ids = [cls.event_id, cls.other_event_id]
            CheckinRecord.query.filter(CheckinRecord.event_id.in_(ids)).delete(synchronize_session=False)
            Registration.query.filter(Registration.event_id.in_(ids)).delete(synchronize_session=False)
            User.query.filter(User.ma_cbsv.like(f"{cls.prefix}%")).delete(synchronize_session=False)
            Event.query.filter(Event.id.in_(ids)).delete(synchronize_session=False)
            db.session.commit()
        super().tearDownClass()

    def add_registration(self, key, event_id=None, **fields):
        """(mã, token QR) của một đăng ký mới."""
        code = f"{self.prefix}{key}"
        with app.app_context():
            if not db.session.get(User, code):
                db.session.add(User(ma_cbsv=code, ho_ten=f"Người {key}", email=f"{code.lower()}@hcmussh.edu.vn",
                                    chuc_vu="Sinh viên"))
                db.session.flush()
            item = Registration(ma_cbsv=code, event_id=event_id or self.event_id, **fields)
            db.session.add(item)
            db.session.commit()
            return code, item.qr_token

    def scan(self, text, client=None):
        return (client or self.client_for("staff")).post("/api/checkin", json={"ma_cbsv": text, "event_id": self.event_id})

    def walk_in(self, key, client=None, **changes):
        code = f"{self.prefix}{key}"
        return (client or self.client_for("staff")).post("/api/checkin/walk-in", json={
            "event_id": self.event_id, "ma_cbsv": code, "ho_ten": guest(key), "email": f"{code.lower()}@hcmussh.edu.vn",
            "don_vi_id": self.don_vi_id, "chuc_vu": "Sinh viên", **changes,
        })

    def records(self, key):
        with app.app_context():
            return [(r.checkin_type, r.email_override, r.cert_status) for r in CheckinRecord.query.filter_by(
                event_id=self.event_id, patron_code=f"{self.prefix}{key}").order_by(CheckinRecord.id)]

    def stats(self):
        return self.client_for("staff").get(f"/api/checkin/{self.event_id}/stats").get_json()


class QrCheckinTest(WalkInBase):
    def test_qr_checks_in_and_repeat_warns(self):
        code, token = self.add_registration("Q1")
        first = self.scan(qr.QR_PREFIX + token).get_json()
        self.assertTrue(first["success"], first)
        self.assertEqual((first["ma_cbsv"], first["ho_ten"], first["checkin_type"]), (code, "Người Q1", "pre_registered"))
        self.assertTrue(self.scan(f"evqr1:{token}").get_json()["already_checked_in"])   # tiền tố hoa/thường đều được
        self.assertTrue(self.scan(code.lower()).get_json()["already_checked_in"])
        self.assertEqual(len(self.records("Q1")), 3)

    def test_qr_errors_are_distinct(self):
        _, token = self.add_registration("Q2")
        _, other = self.add_registration("Q3", event_id=self.other_event_id)
        _, cancelled = self.add_registration("Q4", trang_thai="cancelled")
        cases = ((qr.QR_PREFIX + "khong-co", "qr_invalid", "không hợp lệ"), ("EVQR1:âbc", "qr_invalid", "bộ gõ"),
                 (qr.QR_PREFIX + token.swapcase(), "qr_invalid", "không hợp lệ"),
                 (qr.QR_PREFIX + other, "qr_wrong_event", f"Walk 2 {self.suffix}"),
                 (qr.QR_PREFIX + cancelled, "qr_cancelled", "đã bị hủy"))
        for text, code, part in cases:
            body = self.scan(text).get_json()
            self.assertEqual((body["success"], body["code"]), (False, code), text)
            self.assertIn(part, body["message"])
        self.assertEqual(self.records("Q2") + self.records("Q3") + self.records("Q4"), [])

    def test_checkin_posts_need_csrf(self):
        client = self.client_for("staff")
        with mock.patch.dict(app.config, {"CSRF_ENABLED": True}):
            self.assertEqual(self.scan("x", client).status_code, 403)
            self.assertEqual(self.walk_in("C1", client).status_code, 403)
            page = client.get(f"/checkin/{self.event_id}").get_data(as_text=True)
            token = page.split('name="csrf-token" content="')[1].split('"')[0]
            response = client.post("/api/checkin", json={"ma_cbsv": "x", "event_id": self.event_id},
                                   headers={"X-CSRF-Token": token})
            self.assertEqual(response.status_code, 404)


class WalkInTest(WalkInBase):
    def test_not_registered_offers_walk_in_but_creates_nothing(self):
        body = self.scan(f"{self.prefix}N1").get_json()
        self.assertEqual((body["code"], body["can_walk_in"]), ("not_registered", True))
        with app.app_context():
            self.assertIsNone(db.session.get(User, f"{self.prefix}N1"))
        self.assertEqual(self.records("N1"), [])

    def test_validation(self):
        for changes in ({"ho_ten": ""}, {"email": ""}, {"don_vi_id": ""}, {"chuc_vu": ""}, {"email": "a@gmail.com"},
                        {"email": "sai"}, {"ho_ten": "Ab 1"}, {"ma_cbsv": "a b"}, {"ma_cbsv": "a/b"},
                        {"don_vi_id": 999999999}):
            response = self.walk_in("V1", **changes)
            self.assertEqual(response.status_code, 400, changes)
        self.assertEqual(self.walk_in("V2", chuc_vu="Ngoài trường", email="v2@gmail.com").status_code, 200)
        self.assertEqual(self.records("V1"), [])

    def test_new_person_counted_everywhere_but_not_as_registration(self):
        code = f"{self.prefix}N2"
        with app.app_context():
            slots = db.session.get(Event, self.event_id).registration_count
            totals = year_totals(2027)
        before = self.stats()
        response = self.walk_in("N2")
        self.assertEqual(response.status_code, 200, response.get_json())
        self.assertEqual(response.get_json()["checkin_type"], "walk_in")
        repeat = self.scan(code.lower()).get_json()          # quét lại: không đòi đăng ký
        self.assertTrue(repeat["already_checked_in"], repeat)
        self.assertEqual([r[0] for r in self.records("N2")], ["walk_in", "walk_in"])
        after = self.stats()
        self.assertEqual(after["tai_cho"], before["tai_cho"] + 1)
        self.assertEqual((after["dang_ky"], after["check_in"]), (before["dang_ky"], before["check_in"]))
        with app.app_context():
            self.assertEqual(Registration.query.filter_by(ma_cbsv=code).count(), 0)
            self.assertEqual(db.session.get(Event, self.event_id).registration_count, slots)
            self.assertEqual(year_totals(2027), totals)
            self.assertEqual(db.session.get(User, code).ho_ten, guest("N2"))
            self.assertEqual(_participants(self.event_id)[code], guest("N2"))
            self.assertIn(code, mailer.select_targets(self.event_id))
            eligible, _, attendee = validate_certificate_eligibility(code, self.event_id)
            self.assertTrue(eligible)
            self.assertEqual(attendee.user.ho_ten, guest("N2"))

        admin = self.client_for("admin")
        base = f"/api/admin/events/{self.event_id}/checkins"
        data = admin.get(f"{base}?type=walk_in").get_json()
        self.assertIn(code, {row["patron_code"] for row in data["rows"]})
        self.assertEqual({row["checkin_type_label"] for row in data["rows"]}, {"Tại chỗ"})
        self.assertGreaterEqual(data["counts"]["walk_in"], 1)
        others = admin.get(f"{base}?type=pre_registered").get_json()["rows"]
        self.assertNotIn(code, {row["patron_code"] for row in others})

        sheet = load_workbook(BytesIO(admin.get(f"{base}/export?type=walk_in").data)).active
        rows = list(sheet.iter_rows(values_only=True))
        self.assertEqual(rows[0][-1], "Loại check-in")
        self.assertIn((code, "Tại chỗ"), {(row[1], row[-1]) for row in rows[1:]})

        lines = list(csv.reader(StringIO(admin.get("/admin/export/csv").get_data(as_text=True))))
        self.assertEqual(lines[0][-1], "Loại")
        mine = [line for line in lines if line[1] == code]
        self.assertEqual([(line[2], line[-2], line[-1]) for line in mine], [(guest("N2"), "Đã check-in", "Tại chỗ")])

        staff_page = self.client_for("staff").get(f"/staff/events/{self.event_id}").get_data(as_text=True)
        self.assertIn(code, staff_page)
        self.assertNotIn(f"{code.lower()}@", staff_page)

    def test_certificate_is_generated_for_walk_in(self):
        from event_checkin.certificates import service

        code = f"{self.prefix}N3"
        self.walk_in("N3")
        with app.test_request_context(), mock.patch.object(service, "_render_certificate_file") as render:
            render.return_value = (app.config["CERTIFICATE_STORAGE_DIR"] / "2026" / f"{code}.pdf", "pdf")
            certificate, created = service.generate_certificate(code, event_id=self.event_id)
            self.assertTrue(created)
            self.assertEqual(render.call_args.args[0].user.ho_ten, guest("N3"))
            db.session.delete(certificate)
            db.session.commit()

    def test_existing_user_is_not_overwritten_and_typed_email_used(self):
        code = f"{self.prefix}E1"
        with app.app_context():
            db.session.add(User(ma_cbsv=code, ho_ten="Tên Cũ", email="cu@hcmussh.edu.vn", chuc_vu="Cán bộ"))
            db.session.commit()
        response = self.walk_in("E1", email="moi@hcmussh.edu.vn")
        self.assertEqual(response.get_json()["ho_ten"], "Tên Cũ")
        self.assertEqual(self.records("E1"), [("walk_in", "moi@hcmussh.edu.vn", "pending")])
        with app.app_context():
            user = db.session.get(User, code)
            self.assertEqual((user.ho_ten, user.email, user.chuc_vu), ("Tên Cũ", "cu@hcmussh.edu.vn", "Cán bộ"))
        rows = self.client_for("admin").get(f"/api/admin/events/{self.event_id}/checkins").get_json()["rows"]
        self.assertEqual([r["patron_email"] for r in rows if r["patron_code"] == code], ["moi@hcmussh.edu.vn"])

    def test_cancelled_person_can_walk_in_and_is_counted(self):
        code, _ = self.add_registration("H1", trang_thai="cancelled")
        with app.app_context():      # lượt quét trước khi bị hủy: vẫn bị loại
            db.session.add(CheckinRecord(event_id=self.event_id, patron_code=code,
                                         checkin_at=now_vn_naive() - timedelta(minutes=30)))
            db.session.commit()
        self.assertEqual(self.scan(code).get_json()["code"], "not_registered")
        response = self.walk_in("H1")
        self.assertEqual(response.status_code, 200, response.get_json())
        self.assertFalse(response.get_json()["already_checked_in"])
        admin = self.client_for("admin")
        admin.post(f"/api/admin/events/{self.event_id}/checkins/dedupe", json={})
        with app.app_context():
            self.assertIn(code, _participants(self.event_id))
            self.assertIn(code, mailer.select_targets(self.event_id))       # Lọc trùng không làm mất dòng tại chỗ
            self.assertTrue(validate_certificate_eligibility(code, self.event_id)[0])
            self.assertEqual(Registration.query.filter_by(ma_cbsv=code).one().trang_thai, "cancelled")

    def test_blocked_person_cannot_walk_in(self):
        code, _ = self.add_registration("H2", trang_thai="cancelled", chan_dang_ky_lai=True)
        body = self.scan(code).get_json()
        self.assertEqual(body["code"], "blocked")
        self.assertNotIn("can_walk_in", body)
        self.assertEqual(self.walk_in("H2").status_code, 403)
        self.assertEqual(self.records("H2"), [])
