"""Giao diện trang chủ theo mẫu CILM: các id/chức năng cũ vẫn còn, CSS chỉ nạp ở trang chủ và được giới hạn phạm vi."""
import re
from pathlib import Path

from tests.base import AppTestCase, app

CSS = Path(app.static_folder) / "register-theme" / "home.css"
FILTER_IDS = ["eventSearchInput", "eventMonthFilter", "eventCoSoFilter", "eventFilterTabs", "eventGroups",
              "eventEmptyState", "eventLoadMore", "loadMoreEvents", "eventLoadMoreMessage"]


class HomePageTest(AppTestCase):
    def test_home_keeps_filters_login_and_loads_theme(self):
        html = app.test_client().get("/").get_data(as_text=True)
        for i in FILTER_IDS:
            self.assertIn(f'id="{i}"', html)
        self.assertIn("register-theme/home.css", html)
        self.assertIn("cm-home", html)
        self.assertIn("/login", html)  # nút đăng nhập còn
        self.assertIn('href="https://hcmussh.edu.vn/cilm" target="_blank" rel="noopener noreferrer"', html)  # nút về thư viện
        self.assertNotIn("Giao diện minh họa", html)
        self.assertNotIn("chưa kết nối", html)

    def test_featured_slide_shows_event_info(self):
        html = app.test_client().get("/").get_data(as_text=True)
        if 'id="heroSlider"' in html:  # chỉ có khi DB có sự kiện
            self.assertIn('id="heroTitle"', html)  # tiêu đề lớn là tên sự kiện của banner
            for cls in ("cm-hero__name is-active", "hero-slide__title", "hero-slide__meta", "hero-slide__cta"):
                self.assertIn(cls, html)

    def test_api_returns_cards_and_keeps_json_shape(self):
        c = app.test_client()
        for url in ("/api/events/month-groups", "/api/events/search?status=all"):
            r = c.get(url)
            self.assertEqual(r.status_code, 200)
            self.assertIn("html", r.get_json()["data"])

    def test_css_not_loaded_on_other_pages(self):
        c = app.test_client()
        for url in ("/login",):
            self.assertNotIn("home.css", c.get(url).get_data(as_text=True))

    def test_css_rules_are_scoped(self):
        css = re.sub(r"/\*.*?\*/", "", CSS.read_text(encoding="utf-8"), flags=re.S)
        css = re.sub(r"@font-face\s*\{[^}]*\}", "", css)
        css = re.sub(r"@media[^{]*\{", "", css)
        for sel in re.findall(r"([^{}]+)\{[^{}]*\}", css):
            for part in sel.split(","):
                part = part.strip()
                if part:
                    self.assertTrue(part.startswith((".cm-", ".cm-home")), f"selector chưa giới hạn phạm vi: {part}")
