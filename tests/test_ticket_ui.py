"""Phiếu xác nhận trên trang đăng ký (chạy JS thật)."""
import time
from datetime import timedelta
from unittest import mock

from tests.base import app, db, test_don_vi_id
from tests.browser import BrowserTestCase

from event_checkin.controllers import register_controller
from event_checkin.models.event import Event
from event_checkin.models.registration import Registration
from event_checkin.models.user import User
from event_checkin.utils.timezone import now_vn_naive


class TicketUiTest(BrowserTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        test_don_vi_id()
        with app.app_context():
            now = now_vn_naive()
            event = Event(ten_su_kien=f"Phiếu {cls.suffix}", dia_diem="Phòng 1", ngay_bat_dau=now + timedelta(days=3),
                          ngay_ket_thuc=now + timedelta(days=3, hours=2), thang=now.month, nam=now.year,
                          thoi_gian_mo_dang_ky=now - timedelta(days=1), thoi_gian_dong_dang_ky=now + timedelta(days=2),
                          created_by=cls.accounts["admin"][0])
            db.session.add(event)
            db.session.commit()
            cls.event_id = event.id
        cls.code = f"PH{cls.suffix}".upper()

    @classmethod
    def tearDownClass(cls):
        with app.app_context():
            Registration.query.filter_by(event_id=cls.event_id).delete()
            User.query.filter_by(ma_cbsv=cls.code).delete()
            Event.query.filter_by(id=cls.event_id).delete()
            db.session.commit()
        super().tearDownClass()

    def test_register_shows_ticket_with_download_and_print(self):
        register_controller.register_limiter.reset()
        page = self.open_page(f"/events/{self.event_id}/register", width=390)
        page.fill("#ma_cbsv", self.code)
        page.fill("#ho_ten", "Người Phiếu")
        page.select_option("#don_vi", index=1)
        page.select_option("#chuc_vu", "Sinh viên")
        page.fill("#email", "a@gmail.com")
        page.click("#registerForm button[type=submit]")
        self.assertIn("@hcmussh.edu.vn", page.inner_text("#err_email"))       # trình duyệt báo trước khi gửi
        page.fill("#email", f"{self.code.lower()}@hcmussh.edu.vn")
        page.click("#registerForm button[type=submit]")
        page.wait_for_selector("#registerTicket .ticket")
        text = page.inner_text("#registerTicket")
        for value in ("Người Phiếu", self.code, "Phòng 1", f"Phiếu {self.suffix}", "lưu lại mã QR"):
            self.assertIn(value, text)
        self.assertNotIn("đã gửi", page.inner_text("#registerCard").lower())
        self.assertFalse(page.is_visible("#registerForm"))
        self.assertEqual(page.get_attribute("#registerTicket a[download]", "download"), f"ma-qr-{self.code}.png")
        self.assertTrue(page.get_attribute("#registerTicket a[download]", "href").startswith("data:image/png;base64,"))
        page.evaluate("() => { window.print = () => { window.__printed = document.querySelector('#ticketPrintRoot').innerText; }; }")
        page.click("#registerTicket button:has-text('In / Lưu PDF')")
        self.assertIn(self.code, page.evaluate("window.__printed"))
        page.emulate_media(media="print")
        self.assertTrue(page.is_visible("#ticketPrintRoot .ticket__qr"))
        self.assertFalse(page.is_visible("#siteHeader"))
        page.emulate_media(media="screen")
        page.evaluate("window.dispatchEvent(new Event('afterprint'))")
        page.click("text=Đăng ký cho người khác")
        self.assertTrue(page.is_visible("#registerForm"))
        self.assertEqual(page.locator(".ticket").count(), 0)
        self.assertEqual(page.js_errors, [])


class MyEventsUiTest(BrowserTestCase):
    def test_tickets_render_and_logout(self):
        email = f"ui{self.suffix}@hcmussh.edu.vn"
        code = f"UI{self.suffix}".upper()
        with app.app_context():
            now = now_vn_naive()
            event = Event(ten_su_kien=f"Vé {self.suffix}", ngay_bat_dau=now + timedelta(days=3),
                          ngay_ket_thuc=now + timedelta(days=3, hours=2), thang=now.month, nam=now.year,
                          thoi_gian_mo_dang_ky=now - timedelta(days=1), thoi_gian_dong_dang_ky=now + timedelta(days=2),
                          created_by=self.accounts["admin"][0])
            db.session.add_all([event, User(ma_cbsv=code, ho_ten="Người Xem", email=email)])
            db.session.flush()
            db.session.add(Registration(ma_cbsv=code, event_id=event.id, email=email))
            db.session.commit()
            event_id = event.id
        try:
            with mock.patch.dict(app.config, {"GOOGLE_CLIENT_ID": "x.apps.googleusercontent.com", "CSRF_ENABLED": True}):
                client = self.client_for(None)
                with client.session_transaction() as session:
                    session["participant"] = {"email": email, "at": int(time.time())}
                page = self.open_page("/su-kien-cua-toi", client=client, width=390)
                page.wait_for_selector(".ticket")
                self.assertIn(code, page.inner_text("#myTickets"))
                self.assertFalse(page.evaluate("document.documentElement.scrollWidth > document.documentElement.clientWidth"))
                page.click("#myLogout")
                page.wait_for_selector("#googleButton", state="attached")
                self.assertEqual(page.locator(".ticket").count(), 0)
                self.assertEqual(page.js_errors, [])
        finally:
            with app.app_context():
                Registration.query.filter_by(event_id=event_id).delete()
                User.query.filter_by(ma_cbsv=code).delete()
                Event.query.filter_by(id=event_id).delete()
                db.session.commit()
