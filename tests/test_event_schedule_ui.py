"""Form tạo/sửa sự kiện: nhập thời gian (static/js/event-schedule.js).

Phần tĩnh luôn chạy. Phần chạy JS dùng Playwright + trình duyệt thật (Edge/Chromium), phục vụ trang bằng chính Flask test
client (không mở cổng mạng, dùng DB test); thiếu Playwright/trình duyệt thì tự bỏ qua."""
import json
import re
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from event_checkin.models import db
from event_checkin.models.event import Event
from event_checkin.utils.timezone import now_vn_naive
from tests.base import AppTestCase, app

ROOT = Path(__file__).resolve().parent.parent
WEEKDAYS = ["Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm", "Thứ Sáu", "Thứ Bảy", "Chủ nhật"]

try:
    from playwright.sync_api import sync_playwright
except Exception:  # noqa: BLE001
    sync_playwright = None


class StaticTemplateTest(AppTestCase):
    def test_form_keeps_field_names_and_avoids_locale_dependent_inputs(self):
        html = self.client_for("admin").get("/admin/events").get_data(as_text=True)
        form = html[html.index('id="eventForm"'):html.index("</form>", html.index('id="eventForm"'))]
        for name in ("ngay_bat_dau", "ngay_ket_thuc", "thoi_gian_mo_dang_ky", "thoi_gian_dong_dang_ky"):
            self.assertRegex(form, rf'<input type="hidden" name="{name}">')
        self.assertNotIn("datetime-local", form)
        self.assertNotIn('type="time"', form)
        self.assertEqual(form.count('id="evTimeList"'), 1)
        options = re.findall(r'<option value="(\d\d:\d\d)">', form[form.index('id="evTimeList"'):])
        self.assertEqual(options[0], "07:00")
        self.assertEqual(options[:2], ["07:00", "07:15"])
        self.assertIn("21:00", options)
        self.assertNotIn("21:15", options)
        self.assertEqual(len([o for o in options if o.endswith(("00", "15", "30", "45"))]), 57)


class LegacyBadRegistrationTimeTest(AppTestCase):
    def test_server_rejects_saving_old_event_whose_registration_closes_after_start(self):
        now = now_vn_naive().replace(second=0, microsecond=0)
        start = now + timedelta(days=3)
        with app.app_context():
            event = Event(ten_su_kien="[THU-LICH] Đóng muộn cũ", ngay_bat_dau=start, ngay_ket_thuc=start + timedelta(hours=2), thang=start.month,
                          nam=start.year, trang_thai="upcoming", created_by=self.accounts["admin"][0],
                          thoi_gian_mo_dang_ky=now - timedelta(hours=1), thoi_gian_dong_dang_ky=start + timedelta(hours=1))
            db.session.add(event)
            db.session.commit()
            event_id = event.id
        try:
            payload = {"ten_su_kien": "[THU-LICH] Đóng muộn cũ", "ngay_bat_dau": start.strftime("%Y-%m-%dT%H:%M"),
                       "ngay_ket_thuc": (start + timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M"),
                       "thoi_gian_mo_dang_ky": (now - timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M"),
                       "thoi_gian_dong_dang_ky": (start + timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M")}
            response = self.client_for("admin").put(f"/api/admin/events/{event_id}", json=payload)
            self.assertEqual(response.status_code, 400)
            self.assertEqual(response.get_json()["message"], "Thời gian đóng đăng ký phải trước hoặc bằng lúc sự kiện bắt đầu.")
        finally:
            with app.app_context():
                db.session.delete(db.session.get(Event, event_id))
                db.session.commit()


@unittest.skipIf(sync_playwright is None, "chưa cài Playwright")
class ScheduleBrowserTest(AppTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.pw = sync_playwright().start()
        cls.browser = None
        for kwargs in ({"channel": "msedge"}, {}):
            try:
                cls.browser = cls.pw.chromium.launch(**kwargs)
                break
            except Exception:  # noqa: BLE001
                continue

    @classmethod
    def tearDownClass(cls):
        if cls.browser:
            cls.browser.close()
        cls.pw.stop()
        super().tearDownClass()

    def setUp(self):
        if not self.browser:
            self.skipTest("không có trình duyệt cho Playwright")
        self.created = []
        self.requests = []

    def tearDown(self):
        with app.app_context():
            for event_id in self.created:
                event = db.session.get(Event, event_id)
                if event:
                    db.session.delete(event)
            db.session.commit()

    def page(self, width=1440, timezone="Asia/Ho_Chi_Minh", init_script=None):
        client = self.client_for("admin")
        context = self.browser.new_context(viewport={"width": width, "height": 900}, timezone_id=timezone, locale="en-US")
        page = context.new_page()
        if init_script:
            page.add_init_script(init_script)
        requests = self.requests

        def handle(route):
            request = route.request
            url = request.url
            if not url.startswith("http://testserver"):
                return route.abort()           # CDN (cropper...) không cần cho test
            path = url[len("http://testserver"):]
            headers = {k: v for k, v in request.headers.items() if k.lower() in ("content-type", "x-csrf-token")}
            body = request.post_data_buffer
            if request.method != "GET":
                requests.append((request.method, path, request.post_data))
            response = client.open(path, method=request.method, data=body, headers=headers)
            route.fulfill(status=response.status_code, headers={k: v for k, v in response.headers.items() if k.lower() != "content-length"},
                          body=response.get_data())

        page.route("**/*", handle)
        page.goto("http://testserver/admin/events")
        page.click("#openEventForm")
        self.context = context
        return page

    def fill_time(self, page, selector, text):
        page.fill(selector, text)
        page.press(selector, "Enter")

    def hidden(self, page):
        return page.evaluate("""() => Object.fromEntries(['ngay_bat_dau','ngay_ket_thuc','thoi_gian_mo_dang_ky','thoi_gian_dong_dang_ky']
            .map(n => [n, document.querySelector('#eventForm [name=' + n + ']').value]))""")

    def future_day(self, days=20):
        return (now_vn_naive() + timedelta(days=days)).date()

    def test_time_typing_formats(self):
        page = self.page()
        cases = {"8": "08:00", "8h": "08:00", "8h30": "08:30", "0830": "08:30", "830": "08:30", "8:30": "08:30", "8.30": "08:30",
                 "20": "20:00", "2030": "20:30", "08:30:00": "08:30", "23h59": "23:59", "": "", "24": None, "8h75": None,
                 "abc": None, "8 pm": None, "12345": None}
        for raw, expected in cases.items():
            self.assertEqual(page.evaluate("t => EventSchedule.parseTime(t)", raw), expected, raw)
        for raw, expected in (("8h30", "08:30"), ("0830", "08:30"), ("8", "08:00"), ("20h", "20:00")):
            page.fill("#evStartTime", raw)
            page.press("#evStartTime", "Enter")
            self.assertEqual(page.input_value("#evStartTime"), expected)
        page.fill("#evStartTime", "99")
        page.press("#evStartTime", "Enter")
        self.assertIn("không hợp lệ", page.inner_text("#errStartTime"))
        self.assertEqual(self.requests, [])      # Enter chốt giờ, KHÔNG gửi form

    def test_each_typing_style_gives_expected_time(self):
        page = self.page()
        for raw, expected in (("8", "08:00"), ("8h", "08:00"), ("8h30", "08:30"), ("830", "08:30"), ("0830", "08:30"),
                              ("8:30", "08:30"), ("8.30", "08:30")):
            page.fill("#evStartTime", raw)
            page.press("#evStartTime", "Enter")
            self.assertEqual(page.input_value("#evStartTime"), expected, raw)
            page.fill("#evStartDate", self.future_day().isoformat())
            self.assertEqual(page.evaluate("document.querySelector('#eventForm [name=ngay_bat_dau]').value"), f"{self.future_day()}T{expected}", raw)

    def test_single_day_values_summary_and_defaults(self):
        page = self.page(timezone="America/New_York")         # múi giờ máy khác Việt Nam: kết quả không được lệch
        day = self.future_day()
        page.fill("#evStartDate", day.isoformat())
        self.fill_time(page, "#evStartTime", "8h30")
        self.fill_time(page, "#evEndTime", "11")
        hidden = self.hidden(page)
        self.assertEqual(hidden["ngay_bat_dau"], f"{day}T08:30")
        self.assertEqual(hidden["ngay_ket_thuc"], f"{day}T11:00")
        self.assertEqual(hidden["thoi_gian_dong_dang_ky"], f"{day}T08:30")       # mặc định: khi sự kiện bắt đầu
        opened = datetime.fromisoformat(hidden["thoi_gian_mo_dang_ky"])
        self.assertLess(abs((opened - now_vn_naive()).total_seconds()), 180)      # "Mở ngay" tính theo giờ Việt Nam
        self.assertGreater(opened, now_vn_naive() - timedelta(seconds=30))
        expected = f"Sự kiện: {WEEKDAYS[day.weekday()]}, {day:%d/%m/%Y}, 08:30 – 11:00 (2 giờ 30 phút)"
        self.assertEqual(page.inner_text("#evSummary"), expected)
        self.assertEqual(page.inner_text("#regSummary"), f"Đăng ký: từ bây giờ đến 08:30 ngày {day:%d/%m/%Y}")
        self.assertFalse(page.is_visible("#evEndDateWrap"))
        for mode, delta in (("hour", timedelta(hours=1)), ("day", timedelta(days=1))):
            page.select_option("#regCloseMode", mode)
            self.assertEqual(self.hidden(page)["thoi_gian_dong_dang_ky"], (datetime.combine(day, datetime.min.time()) + timedelta(hours=8, minutes=30) - delta).strftime("%Y-%m-%dT%H:%M"))
        # đổi giờ sự kiện -> giờ đóng tự tính lại
        self.fill_time(page, "#evStartTime", "9")
        self.assertEqual(self.hidden(page)["thoi_gian_dong_dang_ky"], (datetime.combine(day, datetime.min.time()) + timedelta(hours=9) - timedelta(days=1)).strftime("%Y-%m-%dT%H:%M"))

    def test_custom_registration_is_not_overwritten_when_event_time_changes(self):
        page = self.page()
        day = self.future_day()
        page.fill("#evStartDate", day.isoformat())
        self.fill_time(page, "#evStartTime", "9")
        self.fill_time(page, "#evEndTime", "12")
        page.select_option("#regCloseMode", "custom")
        self.assertTrue(page.is_visible("#regCloseDate"))
        page.fill("#regCloseDate", (day - timedelta(days=2)).isoformat())
        self.fill_time(page, "#regCloseTime", "17h")
        self.fill_time(page, "#evStartTime", "10")
        self.assertEqual(self.hidden(page)["thoi_gian_dong_dang_ky"], f"{day - timedelta(days=2)}T17:00")
        page.select_option("#regOpenMode", "custom")
        self.assertTrue(page.is_visible("#regOpenDate"))

    def test_multi_day(self):
        page = self.page()
        day = self.future_day()
        page.fill("#evStartDate", day.isoformat())
        self.fill_time(page, "#evStartTime", "8")
        self.fill_time(page, "#evEndTime", "17")
        page.check("#evMulti")
        self.assertTrue(page.is_visible("#evEndDate"))
        page.fill("#evEndDate", (day + timedelta(days=1)).isoformat())
        hidden = self.hidden(page)
        self.assertEqual(hidden["ngay_ket_thuc"], f"{day + timedelta(days=1)}T17:00")
        self.assertIn(f"{(day + timedelta(days=1)):%d/%m/%Y} 17:00", page.inner_text("#evSummary"))
        self.assertIn("1 ngày 9 giờ", page.inner_text("#evSummary"))
        # ô ngày trong phần Chương trình hiện ra, giới hạn theo ngày sự kiện và mặc định là ngày đầu
        page.click("#addProgramRow")
        self.assertTrue(page.is_visible("#programRows input[type=date]"))
        self.assertEqual(page.input_value("#programRows input[type=date]"), day.isoformat())
        self.assertEqual(page.get_attribute("#programRows input[type=date]", "max"), (day + timedelta(days=1)).isoformat())
        page.uncheck("#evMulti")
        self.assertFalse(page.is_visible("#programRows input[type=date]"))
        self.assertEqual(self.hidden(page)["ngay_ket_thuc"], f"{day}T17:00")

    def test_blocking_errors_and_warnings(self):
        page = self.page()
        day = self.future_day()
        page.fill("input[name=ten_su_kien]", "[THU-LICH] Lỗi giờ")
        page.fill("#evStartDate", day.isoformat())
        self.fill_time(page, "#evStartTime", "10")
        self.fill_time(page, "#evEndTime", "9")
        self.assertIn("Giờ kết thúc phải sau giờ bắt đầu", page.inner_text("#errEndTime"))
        self.assertEqual(page.get_attribute("#evEndTime", "aria-invalid"), "true")
        page.click("#submitEventForm")
        self.assertEqual(self.requests, [])
        self.assertEqual(page.evaluate("document.activeElement.id"), "evEndTime")        # con trỏ nhảy tới ô sai
        # quá khứ (tạo mới)
        page.fill("#evStartDate", (now_vn_naive() - timedelta(days=2)).date().isoformat())
        self.fill_time(page, "#evEndTime", "11")
        self.assertIn("quá khứ", page.inner_text("#errStartDate"))
        # chỉ nhắc, vẫn lưu được
        page.fill("#evStartDate", day.isoformat())
        self.fill_time(page, "#evStartTime", "5h30")
        self.fill_time(page, "#evEndTime", "22")
        warn = page.inner_text("#evWarn")
        self.assertIn("trước 06:00", warn)
        self.assertIn("sau 21:00", warn)
        self.assertIn("hơn 12 giờ", warn)
        self.assertEqual(page.inner_text("#errEndTime"), "")
        self.assertIsNone(page.get_attribute("#evEndTime", "aria-invalid"))
        # đóng đăng ký trước mở đăng ký
        self.fill_time(page, "#evStartTime", "9")
        self.fill_time(page, "#evEndTime", "12")
        page.select_option("#regOpenMode", "custom")
        page.fill("#regOpenDate", (day - timedelta(days=1)).isoformat())
        self.fill_time(page, "#regOpenTime", "10")
        page.select_option("#regCloseMode", "custom")
        page.fill("#regCloseDate", (day - timedelta(days=1)).isoformat())
        self.fill_time(page, "#regCloseTime", "8")
        self.assertIn("Đóng đăng ký phải sau thời gian mở đăng ký", page.inner_text("#errRegClose"))
        # đóng sau khi sự kiện bắt đầu: BÁO LỖI, không cho lưu (server cũng từ chối)
        page.fill("input[name=ten_su_kien]", "[THU-LICH] Đóng muộn")
        page.fill("#regCloseDate", day.isoformat())
        self.fill_time(page, "#regCloseTime", "10")
        self.assertEqual(page.inner_text("#errRegClose"), "Đăng ký phải đóng trước hoặc đúng lúc sự kiện bắt đầu.")
        self.requests.clear()
        page.click("#submitEventForm")
        page.wait_for_timeout(500)
        self.assertEqual(self.requests, [])
        self.assertEqual(page.evaluate("document.activeElement.id"), "regCloseTime")
        self.fill_time(page, "#regCloseTime", "9")                    # đúng lúc bắt đầu thì hợp lệ
        self.assertEqual(page.inner_text("#errRegClose"), "")
        # mở đăng ký sau khi sự kiện bắt đầu cũng bị server từ chối
        page.fill("#regOpenDate", day.isoformat())
        self.fill_time(page, "#regOpenTime", "9h30")
        self.assertIn("Mở đăng ký phải trước hoặc đúng lúc", page.inner_text("#errRegOpen"))

    def test_open_now_is_computed_when_saving_not_when_opening_form(self):
        context_offset = "window.__offset = 0; const D = Date; window.Date = class extends D { constructor(...a) { if (a.length) super(...a); else super(D.now() + window.__offset); } static now() { return D.now() + window.__offset; } };"
        page = self.page(init_script=context_offset)
        day = self.future_day(10)
        page.fill("input[name=ten_su_kien]", "[THU-LICH] Mở ngay lúc lưu")
        page.fill("#evStartDate", day.isoformat())
        self.fill_time(page, "#evStartTime", "9")
        self.fill_time(page, "#evEndTime", "12")
        before = datetime.fromisoformat(self.hidden(page)["thoi_gian_mo_dang_ky"])
        page.evaluate("window.__offset = 25 * 60 * 1000")          # 25 phút sau, form vẫn mở
        page.click("#submitEventForm")
        page.wait_for_timeout(1500)
        post = [r for r in self.requests if r[0] == "POST" and r[1] == "/api/admin/events"]
        self.assertEqual(len(post), 1, self.requests)
        sent = datetime.fromisoformat(json.loads(post[0][2])["thoi_gian_mo_dang_ky"])
        self.assertGreaterEqual(sent - before, timedelta(minutes=24))
        with app.app_context():
            event = Event.query.filter_by(ten_su_kien="[THU-LICH] Mở ngay lúc lưu").first()
            if event:
                self.created.append(event.id)

    def test_save_new_event_end_to_end(self):
        page = self.page()
        day = self.future_day(10)
        page.fill("input[name=ten_su_kien]", "[THU-LICH] Sự kiện một ngày")
        page.fill("#evStartDate", day.isoformat())
        self.fill_time(page, "#evStartTime", "8h30")
        self.fill_time(page, "#evEndTime", "1100")
        page.click("#submitEventForm")
        page.wait_for_timeout(1500)
        post = [r for r in self.requests if r[0] == "POST" and r[1] == "/api/admin/events"]
        self.assertEqual(len(post), 1, self.requests)
        body = json.loads(post[0][2])
        self.assertEqual((body["ngay_bat_dau"], body["ngay_ket_thuc"], body["thoi_gian_dong_dang_ky"]), (f"{day}T08:30", f"{day}T11:00", f"{day}T08:30"))
        with app.app_context():
            event = Event.query.filter_by(ten_su_kien="[THU-LICH] Sự kiện một ngày").first()
            self.assertIsNotNone(event)
            self.created.append(event.id)
            self.assertEqual(event.ngay_bat_dau, datetime.combine(day, datetime.min.time()) + timedelta(hours=8, minutes=30))
            self.assertEqual(event.ngay_ket_thuc, datetime.combine(day, datetime.min.time()) + timedelta(hours=11))

    def make_event(self, start, end, open_, close):
        with app.app_context():
            event = Event(ten_su_kien="[THU-LICH] Sự kiện cũ", ngay_bat_dau=start, ngay_ket_thuc=end, thang=start.month, nam=start.year,
                          trang_thai="upcoming", created_by=self.accounts["admin"][0], thoi_gian_mo_dang_ky=open_, thoi_gian_dong_dang_ky=close)
            db.session.add(event)
            db.session.commit()
            self.created.append(event.id)
            return event.id

    def edit(self, page, event_id):
        page.evaluate("id => [...document.querySelectorAll('.js-edit-event')].find(b => JSON.parse(b.dataset.event).id === id).click()", event_id)

    def test_edit_old_event_shows_saved_times_and_saves_unchanged(self):
        today = datetime.combine(now_vn_naive().date(), datetime.min.time())
        cases = [
            (today + timedelta(days=5, hours=14, minutes=45), today + timedelta(days=5, hours=16, minutes=20), False),
            (today + timedelta(days=8, hours=8), today + timedelta(days=9, hours=17), True),
        ]
        for start, end, multi in cases:
            open_ = today - timedelta(hours=3, minutes=-7)
            close = start - timedelta(hours=2, minutes=13)     # giờ đăng ký "lẻ", không khớp bộ chọn nhanh
            event_id = self.make_event(start, end, open_, close)
            self.requests.clear()
            page = self.page()
            self.edit(page, event_id)
            self.assertEqual(page.input_value("#evStartDate"), start.date().isoformat())
            self.assertEqual(page.input_value("#evStartTime"), start.strftime("%H:%M"))
            self.assertEqual(page.input_value("#evEndTime"), end.strftime("%H:%M"))
            self.assertEqual(page.is_checked("#evMulti"), multi)
            self.assertEqual(page.input_value("#regOpenMode"), "custom")
            self.assertEqual(page.input_value("#regCloseMode"), "custom")
            self.assertEqual(page.input_value("#regCloseTime"), close.strftime("%H:%M"))
            self.assertEqual(self.hidden(page), {
                "ngay_bat_dau": start.strftime("%Y-%m-%dT%H:%M"), "ngay_ket_thuc": end.strftime("%Y-%m-%dT%H:%M"),
                "thoi_gian_mo_dang_ky": open_.strftime("%Y-%m-%dT%H:%M"), "thoi_gian_dong_dang_ky": close.strftime("%Y-%m-%dT%H:%M")})
            page.click("#submitEventForm")
            page.wait_for_timeout(1500)
            put = [r for r in self.requests if r[0] == "PUT"]
            self.assertEqual(len(put), 1, self.requests)
            body = json.loads(put[0][2])
            self.assertEqual(body["ngay_bat_dau"], start.strftime("%Y-%m-%dT%H:%M"))
            self.assertEqual(body["ngay_ket_thuc"], end.strftime("%Y-%m-%dT%H:%M"))
            self.assertEqual(body["thoi_gian_mo_dang_ky"], open_.strftime("%Y-%m-%dT%H:%M"))
            self.assertEqual(body["thoi_gian_dong_dang_ky"], close.strftime("%Y-%m-%dT%H:%M"))
            with app.app_context():
                saved = db.session.get(Event, event_id)
                self.assertEqual((saved.ngay_bat_dau, saved.ngay_ket_thuc, saved.thoi_gian_mo_dang_ky, saved.thoi_gian_dong_dang_ky),
                                 (start, end, open_.replace(second=0, microsecond=0), close))
            self.context.close()

    def test_layout_at_375_and_1440_and_keyboard(self):
        for width in (375, 1440):
            page = self.page(width=width)
            self.assertFalse(page.evaluate("document.documentElement.scrollWidth > document.documentElement.clientWidth"), width)
            boxes = page.evaluate("""() => ['evStartDate','evStartTime','evEndTime'].map(id => { const r = document.getElementById(id).getBoundingClientRect(); return [r.top, r.left, r.right, r.width]; })""")
            self.assertTrue(all(b[3] > 60 for b in boxes), boxes)
            if width == 1440:
                self.assertEqual(len({round(b[0]) for b in boxes}), 1, "Ngày, Từ giờ, Đến giờ phải cùng một hàng")
            self.context.close()
        # bàn phím: Tab đi qua ô ngày -> giờ bắt đầu -> giờ kết thúc, gõ giờ rồi Tab thì tự chuẩn hóa
        page = self.page()
        page.focus("#evStartDate")
        for _ in range(4):
            if page.evaluate("document.activeElement.id") == "evStartTime":
                break
            page.keyboard.press("Tab")
        self.assertEqual(page.evaluate("document.activeElement.id"), "evStartTime")
        page.keyboard.type("0830")
        page.keyboard.press("Tab")
        self.assertEqual(page.input_value("#evStartTime"), "08:30")
        self.assertEqual(page.evaluate("document.activeElement.id"), "evEndTime")
        self.assertTrue(page.evaluate("document.getElementById('evStartTime').list.options.length") == 57)


@unittest.skipIf(sync_playwright is None, "chưa cài Playwright")
class DetailLayoutBrowserTest(AppTestCase):
    """Bố cục trang chi tiết: hai cột 60/40 từ 1024px, một cột (form trước ảnh) dưới 1024px, form dính / không dính, thanh nút điện thoại."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.pw = sync_playwright().start()
        cls.browser = None
        for kwargs in ({"channel": "msedge"}, {}):
            try:
                cls.browser = cls.pw.chromium.launch(**kwargs)
                break
            except Exception:  # noqa: BLE001
                continue

    @classmethod
    def tearDownClass(cls):
        if cls.browser:
            cls.browser.close()
        cls.pw.stop()
        super().tearDownClass()

    def setUp(self):
        if not self.browser:
            self.skipTest("không có trình duyệt cho Playwright")
        now = now_vn_naive().replace(second=0, microsecond=0)
        start = now + timedelta(days=3)
        with app.app_context():
            event = Event(ten_su_kien="[THU-CT] Bố cục chi tiết", ngay_bat_dau=start, ngay_ket_thuc=start + timedelta(hours=3), thang=start.month,
                          nam=start.year, trang_thai="upcoming", created_by=self.accounts["admin"][0], dia_diem="Hội trường A", co_so="Linh Xuân",
                          mo_ta="Giới thiệu.", cho_phep_cau_hoi=True, thoi_gian_mo_dang_ky=now - timedelta(hours=1), thoi_gian_dong_dang_ky=start - timedelta(hours=1))
            db.session.add(event)
            db.session.commit()
            self.event_id = event.id

    def tearDown(self):
        with app.app_context():
            event = db.session.get(Event, self.event_id)
            if event:
                db.session.delete(event)
            db.session.commit()

    def open(self, width, height=800):
        client = app.test_client()
        page = self.browser.new_context(viewport={"width": width, "height": height}).new_page()

        def handle(route):
            url = route.request.url
            if not url.startswith("http://testserver"):
                return route.abort()
            response = client.get(url[len("http://testserver"):])
            route.fulfill(status=response.status_code, headers={k: v for k, v in response.headers.items() if k.lower() != "content-length"},
                          body=response.get_data())

        page.route("**/*", handle)
        page.goto(f"http://testserver/events/{self.event_id}/register")
        page.wait_for_load_state("load")
        return page

    def boxes(self, page):
        return page.evaluate("""() => { const r = s => { const b = document.querySelector(s).getBoundingClientRect(); return [b.left, b.top + scrollY, b.width, b.height]; };
            return {left: r('#detailLeft'), top: r('.detail-top'), aside: r('#detailAside'), rest: r('.detail-rest'),
                    over: document.documentElement.scrollWidth > document.documentElement.clientWidth}; }""")

    def test_two_columns_from_1024_42_58_gap_40_aligned_at_top(self):
        for width in (1024, 1440):
            page = self.open(width, height=1400)
            box = self.boxes(page)
            self.assertFalse(box["over"])
            self.assertLess(box["left"][0], box["aside"][0])                           # thông tin bên trái, form bên phải
            self.assertAlmostEqual(box["top"][1], box["aside"][1], delta=2)            # hai cột bắt đầu ngang nhau
            gap = box["aside"][0] - (box["left"][0] + box["left"][2])
            self.assertAlmostEqual(gap, 40, delta=1)
            self.assertAlmostEqual(box["left"][2] / (box["left"][2] + box["aside"][2]), 0.42, delta=0.005)

    def test_single_column_below_1024_title_info_form_then_content(self):
        for width in (375, 768):
            page = self.open(width)
            box = self.boxes(page)
            self.assertFalse(box["over"])
            self.assertAlmostEqual(box["top"][0], box["aside"][0], delta=1)
            self.assertLess(box["top"][1], box["aside"][1])                            # tên + thông tin trước form
            self.assertLess(box["aside"][1] + box["aside"][3], box["rest"][1] + 1)     # giới thiệu... sau form
            self.assertEqual(page.evaluate("document.querySelectorAll('.event-media').length"), 0)   # không ảnh: không có vùng ảnh

    def test_shorter_column_sticks_below_header_unless_taller_than_screen(self):
        page = self.open(1440, height=1300)
        page.evaluate("document.querySelector('.detail-rest').style.minHeight = '3500px'")     # cột trái dài -> form ngắn hơn -> form dính
        page.evaluate("window.scrollTo(0, 900)")
        page.wait_for_timeout(300)
        self.assertTrue(page.evaluate("document.getElementById('detailAside').classList.contains('is-stuck')"))
        top = page.evaluate("document.getElementById('detailAside').getBoundingClientRect().top")
        header = page.evaluate("document.querySelector('.site-header').getBoundingClientRect().bottom")
        self.assertGreaterEqual(top, header)                                           # không bị header che
        self.assertLess(top, header + 40)                                              # nhưng đang dính theo
        short = self.open(1440, height=500)                                            # màn thấp: form cao hơn phần còn lại -> không dính
        short.evaluate("document.querySelector('.detail-rest').style.minHeight = '3500px'")
        short.evaluate("window.dispatchEvent(new Event('resize'))")
        short.wait_for_timeout(300)
        self.assertFalse(short.evaluate("document.getElementById('detailAside').classList.contains('is-stuck')"))
        short.evaluate("window.scrollTo(0, 2200)")
        self.assertLess(short.evaluate("document.getElementById('detailAside').getBoundingClientRect().bottom"), 0)   # cuộn đi được
        left = self.open(1440, height=1300)                                            # form dài hơn cột trái -> cột trái dính
        self.assertTrue(left.evaluate("document.getElementById('detailLeft').classList.contains('is-stuck')"))

    def test_submit_button_visible_without_scrolling_at_1440x900(self):
        page = self.open(1440, height=900)
        bottom = page.evaluate("document.querySelector('.reg-submit').getBoundingClientRect().bottom")
        self.assertLessEqual(bottom, 900)
        self.assertEqual(page.evaluate("getComputedStyle(document.body).backgroundColor"), "rgb(255, 255, 255)")
        self.assertEqual(page.evaluate("getComputedStyle(document.querySelector('.detail-title')).fontSize"), "32px")

    def test_field_sizes_one_column_below_640_and_select_arrow(self):
        wide = self.open(1024, height=1400)
        self.assertEqual(wide.evaluate("getComputedStyle(document.getElementById('ma_cbsv')).height"), "46px")
        self.assertEqual(wide.evaluate("getComputedStyle(document.getElementById('ma_cbsv')).borderRadius"), "10px")
        self.assertEqual(wide.evaluate("getComputedStyle(document.querySelector('.reg-submit')).height"), "48px")
        self.assertIn("14px", wide.evaluate("getComputedStyle(document.getElementById('chuc_vu')).backgroundPosition"))
        rows = wide.evaluate("""() => { const y = id => Math.round(document.getElementById(id).getBoundingClientRect().top);
            return {ma: y('ma_cbsv'), ten: y('ho_ten'), dv: y('don_vi'), dt: y('chuc_vu'), sdt: y('so_dien_thoai'), email: y('email')}; }""")
        self.assertEqual(rows["ma"], rows["ten"])                                      # hàng 1: Mã số | Họ tên
        self.assertGreater(rows["dv"], rows["ma"])                                     # hàng 2: Đơn vị
        self.assertEqual(rows["dt"], rows["sdt"])                                      # hàng 3: Đối tượng | SĐT
        self.assertGreater(rows["email"], rows["dt"])                                  # hàng 4: Email
        narrow = self.open(375)
        ys = narrow.evaluate("['ma_cbsv','ho_ten','chuc_vu','so_dien_thoai'].map(id => Math.round(document.getElementById(id).getBoundingClientRect().top))")
        self.assertEqual(ys, sorted(set(ys)))                                          # mỗi ô một hàng

    def test_errors_show_under_fields_and_question_opens_on_error_or_content(self):
        page = self.open(1024, height=1400)
        toggle = page.locator("#questionToggle")
        self.assertEqual(toggle.get_attribute("aria-expanded"), "false")
        self.assertTrue(page.locator("#questionBox").is_hidden())
        toggle.click()                                                                  # bấm mới mở
        self.assertTrue(page.locator("#cau_hoi").is_visible())
        self.assertEqual(page.evaluate("document.getElementById('cau_hoi').rows"), 3)
        toggle.click()
        self.assertTrue(page.locator("#questionBox").is_hidden())
        page.evaluate("document.getElementById('cau_hoi').value = 'Câu hỏi thử'")      # gõ sẵn nội dung rồi gửi form còn thiếu -> báo lỗi + tự mở
        page.click(".reg-submit")
        self.assertGreaterEqual(page.locator(".reg-card .field-error").count(), 4)     # lỗi hiện ngay dưới từng ô
        self.assertTrue(page.locator("#questionBox").is_visible())
        self.assertEqual(page.locator("#registerForm [aria-invalid=true]").count(), page.locator(".reg-card .field-error").count())

    def test_mobile_sticky_bar_hides_while_form_is_visible(self):
        page = self.open(375, height=700)
        page.evaluate("document.querySelector('.detail-rest').style.minHeight = '3000px'")
        page.evaluate("window.scrollTo(0, 0)")
        page.wait_for_timeout(500)
        self.assertTrue(page.evaluate("document.getElementById('regSticky').classList.contains('is-hidden')"))   # form đang hiện
        page.evaluate("window.scrollTo(0, 2200)")
        page.wait_for_timeout(500)
        self.assertFalse(page.evaluate("document.getElementById('regSticky').classList.contains('is-hidden')"))
        self.assertIsNone(page.query_selector("#registerCta"))
