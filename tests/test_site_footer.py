"""Chân trang dùng chung: nội dung Trung tâm, liên kết gọi/email/Facebook, năm tự cập nhật, có mặt ở mọi trang."""
import re
from unittest import mock

from event_checkin.utils.timezone import now_vn_naive
from tests.base import AppTestCase, app


class SiteFooterTest(AppTestCase):
    PAGES = ("/", "/admin/login", "/admin/forgot-password")

    def footer(self, client, url):
        html = client.get(url).get_data(as_text=True)
        self.assertEqual(html.count("<footer class=\"site-footer\">"), 1, url)
        return html[html.index('<footer class="site-footer">'):html.index("</footer>")]

    def test_content_verbatim_on_public_and_admin_pages(self):
        anon = app.test_client()
        admin = self.client_for("admin")
        footers = [self.footer(anon, url) for url in self.PAGES] + [self.footer(admin, url) for url in ("/admin", "/admin/events")]
        for html in footers:
            for text in ("Trung tâm Thông tin, Thư viện và Bảo tàng", "Trường Đại học Khoa học Xã hội và Nhân văn, <span class=\"nw\">ĐHQG-HCM</span>",
                         "Địa chỉ", "Liên hệ", "Cơ sở Sài Gòn:", "10 - 12 Đinh Tiên Hoàng, P. Sài Gòn, TP. HCM",
                         "Cơ sở Linh Xuân:", 'Khu đô thị <span class="nw">ĐHQG-HCM</span>, P. Linh Xuân, TP. HCM',
                         "Bàn tư vấn thông tin cơ sở Linh Xuân:", "(028) 3724 6028", "Hotline/Zalo:", "0977 257 763",
                         "cilm@hcmussh.edu.vn", "Cổng sự kiện CILM"):
                self.assertIn(text, html)
            self.assertIn('href="tel:+842837246028"', html)
            self.assertIn('href="tel:+84977257763"', html)
            self.assertIn('href="mailto:cilm@hcmussh.edu.vn"', html)
            self.assertIn("<address", html)
            self.assertNotIn("<i>", html.replace('<i class="site-footer__blob', ""))
            for svg in re.findall(r"<svg[^>]*>", html):
                self.assertIn('aria-hidden="true"', svg)

    def test_event_detail_page_also_has_footer(self):
        with app.app_context():
            from event_checkin.models.event import Event
            event = Event.query.first()
        if event is None:
            self.skipTest("DB thử chưa có sự kiện")
        self.footer(app.test_client(), f"/events/{event.id}/register")

    def test_year_updates_automatically(self):
        with mock.patch("event_checkin.utils.timezone.now_vn_naive", lambda: now_vn_naive().replace(year=2031)):
            self.assertIn("© 2031 CILM", self.footer(app.test_client(), "/"))
        self.assertIn(f"© {now_vn_naive().year} CILM", self.footer(app.test_client(), "/"))

    def test_facebook_link_only_when_configured_and_opens_safely(self):
        with mock.patch.dict(app.config, {"CILM_FACEBOOK_URL": ""}):
            self.assertNotIn("Kết nối cùng CILM", self.footer(app.test_client(), "/"))
        with mock.patch.dict(app.config, {"CILM_FACEBOOK_URL": "https://www.facebook.com/trang-thu"}):
            html = self.footer(app.test_client(), "/")
        self.assertRegex(html, r'<a href="https://www\.facebook\.com/trang-thu" target="_blank" rel="noopener noreferrer">')
        self.assertIn("Kết nối cùng CILM", html)

    def test_default_facebook_link_is_the_official_page(self):
        html = self.footer(app.test_client(), "/")
        self.assertIn('href="https://www.facebook.com/hcmussh.cilm" target="_blank" rel="noopener noreferrer"', html)

    def test_phone_and_email_are_not_broken_across_lines(self):
        html = self.footer(app.test_client(), "/")
        for value in ("(028) 3724 6028", "0977 257 763", "cilm@hcmussh.edu.vn"):
            self.assertIn(f'<span class="nw">{value}</span>', html)
        css = open("event_checkin/static/css/style.css", encoding="utf-8").read()
        self.assertRegex(css, r"\.site-footer \.nw \{ white-space: nowrap; \}")

    def test_footer_frame_is_wider_than_page_and_page_max_unchanged(self):
        css = open("event_checkin/static/css/style.css", encoding="utf-8").read()
        self.assertIn("--footer-max: 1680px", css)
        self.assertIn("--footer-pad: clamp(16px, 4vw, 64px)", css)
        self.assertIn("--page-max: 1120px;", css)                      # khổ của header/banner/nội dung không đổi
        self.assertIn("grid-template-columns: minmax(0, 1.3fr) minmax(0, 1.2fr) minmax(0, 1fr)", css)
        html = self.footer(app.test_client(), "/")
        self.assertIn('<path d="M18 2h-3a5 5 0 0 0-5 5v3H7v4h3v8h4v-8h3l1-4h-4V7a1 1 0 0 1 1-1h3z">', html)   # icon Facebook
        self.assertNotIn("LINK FACEBOOK", html)
