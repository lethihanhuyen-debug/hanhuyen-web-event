"""Giao diện trang chủ theo mẫu CILM: các id/chức năng cũ vẫn còn, CSS chỉ nạp ở trang chủ và được giới hạn phạm vi."""
import re
import unittest
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

from event_checkin.controllers import register_controller
from event_checkin.models import db
from event_checkin.models import event as event_module
from event_checkin.models.event import Event
from tests.base import AppTestCase, app

CSS = Path(app.static_folder) / "register-theme" / "home.css"
FILTER_IDS = ["eventSearchInput", "eventMonthFilter", "eventCoSoFilter", "eventStatusFilter", "eventRangeFilter", "eventGroups",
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
        self.assertIn('Khám phá <span class="cm-grad">sự kiện</span> tại CILM', html)   # tiêu đề cố định, không đổi theo slide
        self.assertNotIn('id="heroTitle"', html)
        self.assertIn('id="heroCta"', html)
        if 'id="heroSlider"' in html:  # chỉ có khi DB có sự kiện
            for cls in ("cm-slide__title", "cm-slide__info", "cm-slide__cta"):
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
        css = re.sub(r"@(?:media|supports)[^{]*\{", "", css)
        for sel in re.findall(r"([^{}]+)\{[^{}]*\}", css):
            for part in sel.split(","):
                part = part.strip()
                if part:
                    self.assertTrue(part.startswith((".cm-", ".cm-home")), f"selector chưa giới hạn phạm vi: {part}")


@contextmanager
def fake_now(moment):
    """Đặt "bây giờ" (giờ Việt Nam) cho cả trang chủ lẫn Event.computed_status, để thử các tình huống theo ngày."""
    with mock.patch.object(register_controller, "now_vn_naive", lambda: moment), \
            mock.patch.object(event_module, "now_vn_naive", lambda: moment):
        yield


class HomeFeatureTest(AppTestCase):
    """Sự kiện nổi bật, lọc theo ngày/tuần/tháng, dải lịch tuần, bố cục thẻ. Dữ liệu thử nằm ở năm 2090 (không đụng sự
    kiện thật), tạo rồi xóa trong test."""

    NOW = datetime(2090, 6, 14, 12, 0)          # thứ Tư 14/06/2090; tuần thứ Hai 12/06 .. Chủ nhật 18/06

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.ids = {}
        specs = {                                  # tên: (bắt đầu, kết thúc, mô tả, cơ sở, địa điểm, hình)
            "dang": (datetime(2090, 6, 14, 10), datetime(2090, 6, 14, 14), "Mô tả đang diễn ra", "Linh Xuân", "Phòng A", "events/x.png"),
            "gan": (datetime(2090, 6, 16, 9), datetime(2090, 6, 16, 11), "", "Sài Gòn", None, None),
            "xa": (datetime(2090, 6, 22, 9), datetime(2090, 6, 22, 11), None, "Khác", "Hội trường Lớn <b>X</b>", None),
            "da_qua": (datetime(2090, 6, 1, 9), datetime(2090, 6, 1, 11), "Đã xong", "Khác", None, None),
            "nhieu_ngay": (datetime(2090, 6, 15, 8), datetime(2090, 6, 17, 17), "Ba ngày", "Linh Xuân", None, None),
            "t1": (datetime(2090, 1, 10, 9), datetime(2090, 1, 10, 11), "Tháng một", "Linh Xuân", None, None),
            "t2a": (datetime(2090, 2, 10, 9), datetime(2090, 2, 10, 11), "Hai A", "Linh Xuân", None, None),
            "t2b": (datetime(2090, 2, 12, 9), datetime(2090, 2, 12, 11), "Hai B", "Linh Xuân", None, None),
            "t3a": (datetime(2090, 3, 10, 9), datetime(2090, 3, 10, 11), "Ba A", "Linh Xuân", None, None),
            "t3b": (datetime(2090, 3, 11, 9), datetime(2090, 3, 11, 11), "Ba B", "Linh Xuân", None, None),
            "t3c": (datetime(2090, 3, 12, 9), datetime(2090, 3, 12, 11), "Ba C", "Linh Xuân", None, None),
            "xss": (datetime(2090, 4, 5, 9), datetime(2090, 4, 5, 11), "Mô tả <img src=x onerror=alert(1)>", "Linh Xuân", None, None),
        }
        with app.app_context():
            for name, (start, end, desc, co_so, place, image) in specs.items():
                title = "<script>alert(1)</script> XSS" if name == "xss" else f"Thử trang chủ {name} {cls.suffix}"
                event = Event(ten_su_kien=title, ngay_bat_dau=start, ngay_ket_thuc=end, mo_ta=desc, co_so=co_so,
                              dia_diem=place, hinh=image, thang=start.month, nam=start.year,
                              thoi_gian_mo_dang_ky=start - timedelta(days=2), thoi_gian_dong_dang_ky=start,
                              created_by=cls.accounts["super_admin"][0],
                              so_luong_toi_da=200 if name == "dang" else None)
                db.session.add(event)
                db.session.flush()
                cls.ids[name] = event.id
            db.session.commit()

    @classmethod
    def tearDownClass(cls):
        with app.app_context():
            Event.query.filter(Event.id.in_(list(cls.ids.values()))).delete(synchronize_session=False)
            db.session.commit()
        super().tearDownClass()

    def search(self, **params):
        with fake_now(self.NOW):
            return app.test_client().get("/api/events/search", query_string=params).get_json()["data"]

    def mine(self, html):
        return [name for name, event_id in self.ids.items() if f"/events/{event_id}/register" in html]

    # ---- 1. sự kiện nổi bật ----
    def test_hero_priority_ongoing_then_nearest_upcoming_and_no_ended(self):
        with app.test_request_context(), fake_now(self.NOW):
            events = register_controller._hero_events()
            label = register_controller._hero_label(events)
        self.assertEqual([e["id"] for e in events], [self.ids["dang"], self.ids["nhieu_ngay"], self.ids["gan"]])
        self.assertEqual(events[0]["status"], "ongoing")
        self.assertNotIn("ended", {e["status"] for e in events})
        self.assertEqual(label, "SỰ KIỆN NỔI BẬT")

    def test_hero_shows_latest_ended_only_when_nothing_ongoing_or_upcoming(self):
        with app.test_request_context(), fake_now(datetime(2099, 1, 1)):
            events = register_controller._hero_events()
            label = register_controller._hero_label(events)
        self.assertTrue(events)
        self.assertEqual({e["status"] for e in events}, {"ended"})
        self.assertEqual(label, "SỰ KIỆN VỪA QUA")
        with app.app_context():
            starts = [db.session.get(Event, e["id"]).ngay_bat_dau for e in events]
        self.assertEqual(starts, sorted(starts, reverse=True))        # mới nhất trước
        with fake_now(datetime(2099, 1, 1)):
            html = app.test_client().get("/").get_data(as_text=True)
        self.assertIn("SỰ KIỆN VỪA QUA", html)
        self.assertNotIn("SỰ KIỆN NỔI BẬT", html)

    # ---- 4. lọc ----
    def test_filter_day_includes_multi_day_events(self):
        got = self.mine(self.search(day="2090-06-16")["html"])
        self.assertEqual(sorted(got), ["gan", "nhieu_ngay"])
        self.assertEqual(self.mine(self.search(day="2090-06-14")["html"]), ["dang"])
        self.assertEqual(self.mine(self.search(day="2090-06-19")["html"]), [])

    def test_filter_this_week_starts_monday_and_this_month(self):
        week = sorted(self.mine(self.search(range="week")["html"]))
        self.assertEqual(week, ["dang", "gan", "nhieu_ngay"])            # 12/06..18/06; "xa" (22/06) và "da_qua" (01/06) ngoài tuần
        month = sorted(self.mine(self.search(range="month")["html"]))
        self.assertEqual(month, sorted(["dang", "gan", "xa", "da_qua", "nhieu_ngay"]))

    def test_filters_combine_and_empty_result_count(self):
        data = self.search(range="week", status="ongoing")
        self.assertEqual(self.mine(data["html"]), ["dang"])
        data = self.search(range="month", co_so="Sài Gòn", q=self.suffix)
        self.assertEqual(self.mine(data["html"]), ["gan"])
        data = self.search(day="2090-06-14", q="khong-co-gi-khop")
        self.assertEqual(data["count"], 0)
        data = self.search(month="2090-6", range="week", q=f"dang {self.suffix}")   # tháng + tuần + từ khóa
        self.assertEqual(self.mine(data["html"]), ["dang"])
        self.assertEqual(self.search(day="khong-phai-ngay", q="khong-co-gi-khop")["count"], 0)   # ngày sai: bỏ qua bộ lọc ngày, vẫn lọc từ khóa

    # ---- 6. dải lịch tuần ----
    def test_week_strip_api(self):
        with fake_now(self.NOW):
            data = app.test_client().get("/api/events/week").get_json()["data"]
        self.assertEqual((data["start"], data["end"], data["today"]), ("2090-06-12", "2090-06-18", "2090-06-14"))
        self.assertEqual([d["weekday"] for d in data["days"]], list(range(7)))     # thứ Hai .. Chủ nhật
        self.assertEqual([d["is_today"] for d in data["days"]].count(True), 1)
        counts = {d["date"]: d["count"] for d in data["days"]}
        self.assertEqual(counts["2090-06-14"], 1)
        self.assertEqual(counts["2090-06-16"], 2)                                   # sự kiện 1 ngày + sự kiện nhiều ngày
        self.assertEqual(counts["2090-06-17"], 1)
        self.assertEqual(counts["2090-06-13"], 0)
        self.assertEqual((data["prev"], data["next"]), ("2090-06-05", "2090-06-19"))
        with fake_now(self.NOW):
            other = app.test_client().get("/api/events/week?start=2090-06-21").get_json()["data"]    # thứ Tư -> tuần 19..25
            bad = app.test_client().get("/api/events/week?start=abc").get_json()["data"]
        self.assertEqual(other["start"], "2090-06-19")
        self.assertEqual(bad["start"], "2090-06-12")

    def test_week_api_is_rate_limited_with_public_api_setting(self):
        from unittest import mock
        from event_checkin.controllers.register_controller import week_limiter
        week_limiter.reset()
        self.addCleanup(week_limiter.reset)
        with mock.patch.dict(app.config, {"PUBLIC_API_RATE_LIMIT": 3}):
            codes = [app.test_client().get("/api/events/week").status_code for _ in range(5)]
            blocked = app.test_client().get("/api/events/week")
        self.assertEqual(codes, [200, 200, 200, 429, 429])
        self.assertEqual(blocked.headers.get("Retry-After"), "60")
        self.assertFalse(blocked.get_json()["success"])
        self.assertEqual(app.config["PUBLIC_API_RATE_LIMIT"], 300)               # mặc định không đổi

    def test_card_shows_registration_deadline_only_while_open(self):
        with fake_now(self.NOW):
            open_html = self.search(month="2090-6")["html"]
        # "gan": đang mở đăng ký (mở 14/06 09:00, đóng 16/06 09:00) -> có hạn; "dang"/"da_qua": đã đóng -> không hiện
        self.assertIn("Hạn đăng ký: 09:00 16/06/2090", open_html)
        self.assertEqual(open_html.count("Hạn đăng ký:"), open_html.count("Hạn đăng ký: 09:00 16/06/2090")
                         + open_html.count("Hạn đăng ký: 08:00 15/06/2090"))
        self.assertNotIn("Hạn đăng ký: 10:00 14/06/2090", open_html)             # "dang" đã đóng
        self.assertNotIn("Hạn đăng ký: 09:00 01/06/2090", open_html)             # "da_qua"
        self.assertNotIn("Hạn đăng ký: 09:00 22/06/2090", open_html)             # "xa" chưa mở

    def test_home_controls_have_accessible_names_and_banner_can_pause(self):
        html = app.test_client().get("/").get_data(as_text=True)
        for needle in ('aria-label="Tìm kiếm sự kiện theo tên"', 'id="eventMonthFilter" class="filter-select" aria-label=',
                       'id="eventCoSoFilter" class="filter-select" aria-label='):
            self.assertIn(needle, html)
        with fake_now(self.NOW):
            html = app.test_client().get("/").get_data(as_text=True)
        self.assertNotIn("heroPause", html)                      # không có nút tạm dừng/tiếp tục
        self.assertNotIn("setInterval", html)                    # banner KHÔNG tự chạy (chỉ đổi khi bấm mũi tên/chấm/phím/vuốt)
        for needle in ('aria-label="Sự kiện trước"', 'aria-label="Sự kiện sau"', 'role="group" aria-label="Chọn sự kiện nổi bật"'):
            self.assertIn(needle, html)

    def test_register_form_shows_inline_errors_with_summary(self):
        with fake_now(self.NOW):
            html = app.test_client().get(f"/events/{self.ids['gan']}/register").get_data(as_text=True)
        self.assertIn('<form id="registerForm" class="form-grid" novalidate>', html)
        for needle in ('id="registerMessage" class="message" tabindex="-1"', "showErrorSummary", "setFieldError", "Chọn đơn vị."):
            self.assertIn(needle, html)

    def _hero_html(self, now):
        with fake_now(now):
            html = app.test_client().get("/").get_data(as_text=True)
        start = html.index('class="cm-banner')
        return html[start:html.index('<div class="cm-strip">', start)]

    def test_hero_card_shows_date_box_time_place_and_button(self):
        hero = self._hero_html(self.NOW)
        for needle in ('class="cm-date"', 'class="cm-date__dow">', 'class="cm-date__day">', 'class="cm-date__mon">Tháng 6<', "cm-slide__info", "cm-slide__cta", "Xem chi tiết",
                       "SỰ KIỆN NỔI BẬT"):
            self.assertIn(needle, hero)
        self.assertNotIn("event-media", hero)                         # poster không phải ảnh nền, không còn ô thay thế
        self.assertNotIn("SỰ KIỆN VỪA QUA", hero)
        self.assertIn('class="cm-date__day">14<', hero)

    def test_hero_card_links_are_not_nested_and_arrows_dots_only_with_several_events(self):
        for now in (self.NOW, datetime(2095, 1, 1, 9, 0)):
            hero = self._hero_html(now)
            for slide in re.findall(r'<a class="cm-slide.*?</a>', hero, flags=re.S):
                self.assertNotIn("<a ", slide[3:])                    # cả thẻ là MỘT link
                self.assertNotIn("<button", slide)
        hero = self._hero_html(self.NOW)
        self.assertEqual(hero.count('data-goto='), hero.count('<a class="cm-slide'))
        self.assertIn('id="heroPrev"', hero)

    def test_hero_of_past_events_label_and_no_duplicate_ended_chip(self):
        hero = self._hero_html(datetime(2095, 1, 1, 9, 0))           # mọi sự kiện thử đều đã qua
        self.assertIn("SỰ KIỆN VỪA QUA", hero)
        self.assertNotIn("cm-status", hero)
        self.assertNotIn("Đã kết thúc", hero)
        self.assertNotIn("Còn ", hero)                               # sự kiện đã qua không hiện số chỗ còn lại

    def test_banner_background_image_present_or_blue_fallback(self):
        import tempfile
        from event_checkin.utils import home_banner
        from tests.test_home_banner import png_bytes
        with tempfile.TemporaryDirectory() as folder:
            old = app.config["EVENT_IMAGE_DIR"]
            app.config["EVENT_IMAGE_DIR"] = folder
            try:
                none = self._hero_html(self.NOW)
                self.assertIn('class="cm-banner" id="homeBanner"', none)     # chưa có ảnh: nền xanh (CSS #0B4F8A), không thẻ img
                self.assertNotIn("<img", none[:none.index("cm-banner__inner")])
                with app.test_request_context():
                    home_banner.save(png_bytes(1920, 700))
                with fake_now(self.NOW):
                    html = app.test_client().get("/").get_data(as_text=True)
                self.assertIn('<section class="cm-banner has-image"', html)
                self.assertRegex(html, r'<img src="/static/events/home-banner\.png\?v=\d+"')   # kèm phiên bản theo thời gian sửa file
            finally:
                app.config["EVENT_IMAGE_DIR"] = old

    def test_event_card_placeholder_has_date_and_card_markup_is_stable(self):
        html = self.search(month="2090-6")["html"]
        self.assertIn('class="event-media__ph"', html)
        self.assertIn("<span>14/06/2090</span>", html)
        self.assertIn("<span>15/06 – 17/06/2090</span>", html)       # sự kiện nhiều ngày

    def test_week_starts_on_monday_when_today_is_sunday(self):
        with fake_now(datetime(2090, 6, 18, 8, 0)):
            data = app.test_client().get("/api/events/week").get_json()["data"]
        self.assertEqual(data["start"], "2090-06-12")
        self.assertTrue(data["days"][6]["is_today"])

    # ---- 5. danh sách ----
    def test_month_label_has_year_and_grid_follows_event_count(self):
        for month, expected in (("2090-1", 1), ("2090-2", 2), ("2090-3", 3)):
            html = self.search(month=month)["html"]
            self.assertIn(f"Tháng {month.split('-')[1]}/2090", html)
            self.assertEqual(len(self.mine(html)), expected, month)
            self.assertIn(f"cm-grid--{expected}", html, month)

    def test_missing_description_is_hidden_and_location_other_rules(self):
        html = self.search(month="2090-6")["html"]
        card = lambda name: html.split(f"/events/{self.ids[name]}/register", 1)[1].split("</article>")[0]
        self.assertNotIn("Chưa có mô tả", html)
        self.assertNotIn("cm-card__desc", card("gan"))                    # mô tả rỗng
        self.assertNotIn("cm-card__desc", card("xa"))                     # mô tả NULL
        self.assertNotIn("Mô tả đang diễn ra", card("dang"))             # thẻ theo mẫu mới: không hiện mô tả
        self.assertIn("T4 • 14 TH6", card("dang"))                        # ngày dạng "T4 • 14 TH6" + giờ
        self.assertIn("Phòng A - Cơ sở Linh Xuân", card("dang"))
        self.assertIn("0/200 đã đăng ký", card("dang"))               # có giới hạn: "đã đăng ký/tối đa" + thanh mức
        self.assertIn("cm-progress", card("dang"))
        self.assertIn("Không giới hạn", card("gan"))
        self.assertNotIn("cm-progress", card("gan"))
        self.assertIn("Sài Gòn", card("gan"))                             # cơ sở thường: hiện cơ sở
        self.assertIn("Hội trường Lớn", card("xa"))                       # "Khác" + có địa điểm: hiện địa điểm cụ thể
        self.assertNotIn("Khác", card("da_qua"))                          # "Khác" + không có địa điểm: ẩn dòng địa điểm
        self.assertNotIn("Chưa cập nhật", card("da_qua"))

    def test_event_data_is_escaped(self):
        html = self.search(month="2090-4")["html"]
        self.assertNotIn("<script>alert(1)</script>", html)
        self.assertNotIn("<img src=x", html)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", html)
        locations = self.search(month="2090-6")["html"]
        self.assertNotIn("<b>X</b>", locations)
        self.assertIn("&lt;b&gt;X&lt;/b&gt;", locations)

    # ---- trang chủ có đủ phần tử mới ----
    def test_home_has_quick_filters_week_strip_and_clear_button(self):
        html = app.test_client().get("/").get_data(as_text=True)
        for needle in ('id="eventQuickFilters"', 'id="eventRangeFilter"', '<option value="week">Tuần này</option>', '<option value="month">Tháng này</option>',
                       'id="eventStatusFilter"', '<option value="upcoming">Sắp diễn ra</option>', '<option value="ongoing">Đang diễn ra</option>', '<option value="ended">Đã kết thúc</option>', 'id="eventClearFilters"',
                       'id="eventWeek"', 'id="weekDays"', 'id="weekPrev"', 'id="weekNext"', 'id="eventEmptyClear"'):
            self.assertIn(needle, html)


class CardStatusStyleTest(unittest.TestCase):
    """Thẻ sắp/đang diễn ra nổi bật hơn thẻ đã kết thúc (chỉ đổi màu, không đổi chữ/bố cục)."""

    def test_css_rules(self):
        css = open("event_checkin/static/register-theme/home.css", encoding="utf-8").read()
        self.assertIn('.cm-card:not([data-status="ended"]) { border-color: #9CC3E3; }', css)
        self.assertIn('.cm-card:not([data-status="ended"]) .cm-card__when strong { color: #C2410C; font-weight: 700; }', css)
        self.assertIn('.cm-card:not([data-status="ended"]) .cm-card__link { background: #0B4F8A;', css)
        self.assertNotIn('[data-status="ended"] .cm-card__link', css)        # thẻ đã kết thúc giữ kiểu cũ
        self.assertNotIn("opacity", css[css.index('.cm-card:not([data-status="ended"]) { border-color'):])


class FilterAndWeekStripTest(AppTestCase):
    """Nhãn/thứ tự ô lọc, kiểu ô đang lọc, kiểu ngày trên lịch tuần, nút "Hôm nay"."""

    def test_filter_order_labels_and_aria(self):
        html = app.test_client().get("/").get_data(as_text=True)
        order = [html.index(f'id="{i}"') for i in ("eventStatusFilter", "eventRangeFilter", "eventMonthFilter", "eventCoSoFilter")]
        self.assertEqual(order, sorted(order))                                           # Trạng thái, Khoảng thời gian, Tháng, Cơ sở
        for label, aria in (("Trạng thái", "Lọc theo trạng thái"), ("Khoảng thời gian", "Lọc theo khoảng thời gian"),
                            ("Tháng", "Lọc theo tháng"), ("Cơ sở", "Lọc theo cơ sở")):
            self.assertRegex(html, rf'aria-label="{aria}">\s*<option value="[^"]*">{label}</option>')
        self.assertNotIn("Tất cả tháng", html)

    def test_week_css_and_markup(self):
        css = Path("event_checkin/static/register-theme/home.css").read_text(encoding="utf-8")
        self.assertIn(".cm-week__day.is-today { background: #fff; border: 2px solid #0B74C4;", css)
        self.assertIn("background: #0B4F8A; border-color: #0B4F8A; color: #fff; }", css)
        self.assertNotIn("cm-c-yellow)", css[css.index(".cm-week__day.is-today {"):css.index(".cm-week__day.is-today {") + 400])
        self.assertIn(".filter-select.is-filtering { border-color: #0B74C4; background-color: #E6F2FB;", css)
        self.assertIn("font-weight: 600", css[css.index(".filter-select.is-filtering"):][:200])
        html = app.test_client().get("/").get_data(as_text=True)
        self.assertIn('id="weekToday"', html)
        script = html[html.index("function renderWeek"):]
        for needle in ("aria-current', 'date'", "'Hôm nay'", "aria-pressed"):
            self.assertIn(needle, html)
        self.assertIn("monthFilter.value = 'all'", script)                                  # chọn khoảng thời gian/ngày thì tháng về mặc định
