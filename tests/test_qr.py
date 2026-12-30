"""Mã QR khi đăng ký, email xác nhận chạy nền và migration m012. Không gửi email thật (mail.send bị giả lập)."""
from datetime import timedelta
from unittest import mock

from sqlalchemy import text

from tests.base import AppTestCase, app, db, test_don_vi_id

from event_checkin.controllers import register_controller
from event_checkin.extensions import mail
from event_checkin.migrations import m012_qr_va_walk_in as m012
from event_checkin.models.event import Event
from event_checkin.models.registration import Registration
from event_checkin.models.user import User
from event_checkin.utils import qr
from event_checkin.utils.ticket import wait_for_pending_emails
from event_checkin.utils.timezone import now_vn_naive

SMTP = {"MAIL_USERNAME": "gui@example.com", "MAIL_PASSWORD": "x"}


class QrTest(AppTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        with app.app_context():
            now = now_vn_naive()
            event = Event(ten_su_kien=f"QR <b>{cls.suffix}</b>", dia_diem="Hội trường D",
                          ngay_bat_dau=now + timedelta(days=3), ngay_ket_thuc=now + timedelta(days=3, hours=2),
                          thang=now.month, nam=now.year, thoi_gian_mo_dang_ky=now - timedelta(days=1),
                          thoi_gian_dong_dang_ky=now + timedelta(days=2), created_by=cls.accounts["admin"][0])
            db.session.add(event)
            db.session.commit()
            cls.event_id = event.id
        cls.prefix = f"QR{cls.suffix}".upper()

    @classmethod
    def tearDownClass(cls):
        with app.app_context():
            Registration.query.filter_by(event_id=cls.event_id).delete()
            User.query.filter(User.ma_cbsv.like(f"{cls.prefix}%")).delete(synchronize_session=False)
            Event.query.filter_by(id=cls.event_id).delete()
            db.session.commit()
        super().tearDownClass()

    def register(self, n, **extra):
        register_controller.register_limiter.reset()
        return self.client_for().post("/api/register", json={
            "ma_cbsv": f"{self.prefix}{n}", "ho_ten": "Người <i>Thử</i>", "email": f"{self.prefix.lower()}{n}@hcmussh.edu.vn",
            "chuc_vu": "Sinh viên", "don_vi_id": test_don_vi_id(), "event_id": self.event_id, **extra,
        })

    def row(self, n):
        with app.app_context():
            item = Registration.query.filter_by(event_id=self.event_id, ma_cbsv=f"{self.prefix}{n}").one()
            return item.qr_token, item.email

    def test_register_creates_token_email_and_sends_qr_mail(self):
        with mock.patch.dict(app.config, SMTP), mock.patch.object(mail, "send") as send:
            response = self.register(1)
            wait_for_pending_emails()
        self.assertEqual(response.status_code, 200, response.get_json())
        token, email = self.row(1)
        self.assertGreaterEqual(len(token), 32)
        self.assertEqual(email, f"{self.prefix.lower()}1@hcmussh.edu.vn")
        self.assertNotIn("qr_token", response.get_json()["data"])
        message = send.call_args.args[0]
        self.assertEqual(message.recipients, [email])
        attachment = message.attachments[0]
        self.assertEqual(attachment.data, qr.qr_png(token))
        self.assertEqual(attachment.headers["Content-ID"], "<evqr>")
        self.assertIn("check-in", message.body)
        self.assertNotIn("<i>", message.html)          # dữ liệu người dùng được escape
        self.assertNotIn(f"<b>{self.suffix}</b>", message.html)

    def test_register_response_has_ticket_without_public_url(self):
        ticket = self.register(9).get_json()["phieu"]
        token, email = self.row(9)
        self.assertEqual((ticket["ma_cbsv"], ticket["email"], ticket["dia_diem"]), (f"{self.prefix}9", email, "Hội trường D"))
        self.assertEqual(ticket["ho_ten"], "Người <i>Thử</i>")
        for key in ("don_vi", "ten_su_kien", "thoi_gian"):
            self.assertTrue(ticket[key], key)
        self.assertEqual(ticket["qr"], qr.png_data_url(qr.qr_png(token)))

    def test_mail_failure_does_not_fail_registration(self):
        with mock.patch.dict(app.config, SMTP), mock.patch.object(mail, "send", side_effect=OSError("mất mạng")), \
                self.assertLogs("event_checkin.utils.email_service", "ERROR"):
            response = self.register(2)
            wait_for_pending_emails()
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("email", response.get_json()["message"].lower())

    def test_honeypot_sends_nothing(self):
        with mock.patch.dict(app.config, SMTP), mock.patch.object(mail, "send") as send:
            response = self.register(3, ghi_chu_noi_bo="bot")
            wait_for_pending_emails()
        self.assertTrue(response.get_json()["success"])
        self.assertNotIn("phieu", response.get_json())
        send.assert_not_called()

    def test_token_kept_on_cancel_and_renewed_on_restore_and_reregister(self):
        self.register(4)
        first, _ = self.row(4)
        admin = self.client_for("admin")
        base = f"/api/admin/events/{self.event_id}/registrations"
        codes = {"codes": [f"{self.prefix}4"]}
        self.assertEqual(admin.post(f"{base}/cancel", json=codes).status_code, 200)
        self.assertEqual(self.row(4)[0], first)
        self.assertEqual(admin.post(f"{base}/restore", json=codes).status_code, 200)
        second, _ = self.row(4)
        self.assertNotEqual(second, first)
        admin.post(f"{base}/cancel", json=codes)
        self.assertEqual(self.register(4).status_code, 200)
        self.assertNotEqual(self.row(4)[0], second)

    def test_admin_outputs_never_contain_token(self):
        self.register(5)
        token, _ = self.row(5)
        admin = self.client_for("admin")
        for url in (f"/admin/events/{self.event_id}", "/admin", "/api/admin/dashboard", "/admin/export/csv",
                    f"/staff/events/{self.event_id}"):
            response = admin.get(url)
            self.assertNotIn(token.encode(), response.data, url)
        with app.app_context():
            self.assertNotIn(token, str(Registration.query.filter_by(qr_token=token).one().to_dict()))

    def test_token_column_is_case_sensitive(self):
        self.register(6)
        self.register(7)
        lower, upper = f"abc{self.suffix}xyz", f"ABC{self.suffix}XYZ"
        with app.app_context():
            for n, value in ((6, lower), (7, upper)):   # collation không phân biệt hoa thường thì UNIQUE sẽ chặn ở đây
                Registration.query.filter_by(event_id=self.event_id, ma_cbsv=f"{self.prefix}{n}").update({"qr_token": value})
            db.session.commit()
            self.assertEqual(Registration.query.filter_by(qr_token=upper).one().ma_cbsv, f"{self.prefix}7")
            self.assertIsNone(Registration.query.filter_by(qr_token=lower.capitalize()).first())

    def test_parse_qr(self):
        self.assertEqual(qr.parse_qr(" evqr1:AbC_-9 "), "AbC_-9")
        for bad in ("EVQR1:", "EVQR1:a b", "EVQR1:âbc", "ẺVQ1:abc", "2456090063"):
            self.assertIsNone(qr.parse_qr(bad), bad)

    def test_m012_backfills_old_rows_and_reruns_safely(self):
        self.register(8)
        with app.app_context():
            with db.engine.begin() as connection:
                connection.execute(text("UPDATE registrations SET qr_token = NULL, email = NULL "
                                        "WHERE event_id = :e AND ma_cbsv = :m"),
                                   {"e": self.event_id, "m": f"{self.prefix}8"})
            self.assertTrue(m012.problems())
            self.assertTrue(m012.migrate(dry_run=True))
            self.assertTrue(m012.problems())                 # xem trước không ghi gì
            with mock.patch.object(mail, "send") as send:    # sinh bù không gửi email
                m012.migrate()
            send.assert_not_called()
            self.assertEqual(m012.problems(), [])
            self.assertEqual(m012.migrate(), [])
        token, email = self.row(8)
        self.assertTrue(token)
        self.assertEqual(email, f"{self.prefix.lower()}8@hcmussh.edu.vn")
