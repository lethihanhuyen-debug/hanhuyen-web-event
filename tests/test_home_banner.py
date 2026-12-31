"""Banner trang chủ: ảnh nền do admin tải (utils/home_banner.py, /admin/home-banner) và băng chiếu sự kiện (không tự chạy).

Ảnh banner thử luôn ghi vào thư mục tạm (đổi app.config["EVENT_IMAGE_DIR"]), không đụng static/events thật."""
import io
import os
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

from PIL import Image

from event_checkin.models import db
from event_checkin.models.event import Event
from event_checkin.utils import home_banner
from event_checkin.utils.csrf import CSRF_MESSAGE
from event_checkin.utils.event_image import ImageRejected
from tests.base import AppTestCase, app
from tests.test_home_page import fake_now

ROOT = Path(__file__).resolve().parent.parent
try:
    from playwright.sync_api import sync_playwright
except Exception:  # noqa: BLE001
    sync_playwright = None


def image_bytes(width, height, fmt="PNG", color=(40, 90, 160)):
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), color).save(buffer, fmt)
    return buffer.getvalue()


def png_bytes(width, height):
    return image_bytes(width, height, "PNG")


class TempDirCase(AppTestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.saved_dir = app.config["EVENT_IMAGE_DIR"]
        app.config["EVENT_IMAGE_DIR"] = self.folder.name
        self.dir = Path(self.folder.name)

    def tearDown(self):
        app.config["EVENT_IMAGE_DIR"] = self.saved_dir
        self.folder.cleanup()

    def files(self):
        return sorted(p.name for p in self.dir.iterdir())


class HomeBannerStorageTest(TempDirCase):
    def test_save_current_version_and_blur_warning(self):
        with app.test_request_context():
            self.assertIsNone(home_banner.current())
            info = home_banner.save(png_bytes(1920, 700))
            self.assertIsNone(info["warning"])
            now = home_banner.current()
            self.assertEqual((now["name"], now["width"], now["height"]), ("home-banner.png", 1920, 700))
            self.assertRegex(now["url"], r"^/static/events/home-banner\.png\?v=\d+$")
            old_version = now["url"]
            os.utime(self.dir / "home-banner.png", (1_900_000_000, 1_900_000_000))        # sửa file -> link đổi (không dính cache)
            self.assertNotEqual(home_banner.current()["url"], old_version)
            small = home_banner.save(png_bytes(1200, 400))                                 # nhỏ hơn 1600: chỉ nhắc, vẫn cho tải
            self.assertEqual(small["warning"], "Ảnh có thể bị mờ")
            self.assertEqual(home_banner.current()["warning"], "Ảnh có thể bị mờ")
            self.assertEqual(self.files(), ["home-banner.png"])

    def test_changing_extension_leaves_exactly_one_image(self):
        with app.test_request_context():
            home_banner.save(png_bytes(1920, 700))
            home_banner.save(image_bytes(1920, 700, "JPEG"))
            self.assertEqual(self.files(), ["home-banner.jpg"])
            home_banner.save(image_bytes(1920, 700, "WEBP"))
            self.assertEqual(self.files(), ["home-banner.webp"])

    def test_failed_upload_keeps_current_image_and_leaves_no_temp_file(self):
        with app.test_request_context():
            home_banner.save(png_bytes(1920, 700))
            before = (self.dir / "home-banner.png").read_bytes()
            for bad in (b"khong phai anh", b"", png_bytes(1920, 700)[:200], b"x" * (home_banner.MAX_BYTES + 1)):
                with self.assertRaises(ImageRejected):
                    home_banner.save(bad)
            with mock.patch("event_checkin.utils.home_banner.os.replace", side_effect=OSError("đầy ổ đĩa")):
                with self.assertRaises(OSError):
                    home_banner.save(image_bytes(1920, 700, "JPEG"))
            self.assertEqual((self.dir / "home-banner.png").read_bytes(), before)
            self.assertEqual(self.files(), ["home-banner.png"])           # không còn file tạm, không có ảnh jpg dở

    def test_rejects_over_3mb_with_clear_message(self):
        with app.test_request_context(), self.assertRaises(ImageRejected) as caught:
            home_banner.save(b"x" * (3 * 1024 * 1024 + 1))
        self.assertIn("3MB", str(caught.exception))

    def test_delete_removes_everything(self):
        with app.test_request_context():
            home_banner.save(png_bytes(1920, 700))
            (self.dir / f".{home_banner.STEM}.abc.tmp").write_bytes(b"do")
            self.assertEqual(home_banner.delete(), 1)
            self.assertIsNone(home_banner.current())
            self.assertEqual(self.files(), [])
            self.assertEqual(home_banner.delete(), 0)

    def test_cleanup_tools_skip_banner_files(self):
        """m008 (dọn ảnh thừa trong static/events) không được xóa home-banner (kể cả file tạm)."""
        from event_checkin.migrations import m008_event_image_size as m008
        (self.dir / "home-banner.png").write_bytes(b"1")
        (self.dir / ".home-banner.zz.tmp").write_bytes(b"1")
        (self.dir / "thua.png").write_bytes(b"1")
        with app.app_context(), db.engine.connect() as connection:
            self.assertEqual([p.name for p in m008.orphan_files(connection)], ["thua.png"])
        self.assertTrue(home_banner.is_banner_file("home-banner.webp"))
        self.assertFalse(home_banner.is_banner_file("event_1.png"))

    def test_no_other_code_deletes_unreferenced_files_in_static_events(self):
        """Quét mã: chỗ duy nhất duyệt thư mục ảnh sự kiện để xóa file thừa là m008, và nó đã loại trừ home-banner."""
        hits = []
        for path in (ROOT / "event_checkin").rglob("*.py"):
            text = path.read_text(encoding="utf-8")
            if ("iterdir" in text or "listdir" in text) and "image_root" in text or "EVENT_IMAGE_DIR" in text and "unlink" in text:
                hits.append(path.name)
        self.assertEqual(sorted(set(hits) - {"home_banner.py", "event_image.py", "config.py"}), ["m008_event_image_size.py"])
        self.assertIn("is_banner_file", (ROOT / "event_checkin" / "migrations" / "m008_event_image_size.py").read_text(encoding="utf-8"))


class HomeBannerAdminTest(TempDirCase):
    def upload(self, client, data, name="a.png", **kw):
        return client.post("/api/admin/home-banner", data={"banner": (io.BytesIO(data), name)}, content_type="multipart/form-data", **kw)

    def test_permissions(self):
        for role, expected in (("staff", (302, 403)), ("admin", (200,)), ("super_admin", (200,))):
            self.assertIn(self.client_for(role).get("/admin/home-banner").status_code, expected, role)
        anonymous = self.client_for()
        self.assertEqual(self.upload(anonymous, png_bytes(1920, 700)).status_code, 401)
        self.assertEqual(anonymous.delete("/api/admin/home-banner").status_code, 401)
        self.assertEqual(self.upload(self.client_for("staff"), png_bytes(1920, 700)).status_code, 403)
        self.assertEqual(self.client_for("staff").delete("/api/admin/home-banner").status_code, 403)
        self.assertEqual(self.files(), [])

    def test_upload_replace_error_and_delete_flow(self):
        admin = self.client_for("admin")
        r = self.upload(admin, png_bytes(1920, 700))
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        self.assertRegex(r.get_json()["data"]["url"], r"home-banner\.png\?v=\d+")
        self.assertIsNone(r.get_json()["warning"])
        r = self.upload(admin, image_bytes(1000, 400, "JPEG"), "b.jpg")                # nhỏ hơn 1600: vẫn lưu, kèm nhắc
        self.assertEqual((r.status_code, r.get_json()["warning"]), (200, "Ảnh có thể bị mờ"))
        self.assertEqual(self.files(), ["home-banner.jpg"])
        before = (self.dir / "home-banner.jpg").read_bytes()
        r = self.upload(admin, b"khong phai anh", "c.png")                             # lỗi: giữ nguyên ảnh đang dùng
        self.assertEqual(r.status_code, 400)
        self.assertEqual((self.dir / "home-banner.jpg").read_bytes(), before)
        self.assertEqual(admin.post("/api/admin/home-banner", data={}, content_type="multipart/form-data").status_code, 400)
        page = admin.get("/admin/home-banner").get_data(as_text=True)
        self.assertIn("home-banner.jpg?v=", page)
        for text in ("Máy tính", "Điện thoại", "Thẻ trắng che vùng này", "Chọn ảnh", "Xóa ảnh", "Ảnh có thể bị mờ"):
            self.assertIn(text, page)
        self.assertIn("confirmAsync('Xóa ảnh banner?", page)                           # nút Xóa hỏi lại trước khi xóa
        self.assertEqual(admin.delete("/api/admin/home-banner").status_code, 200)
        self.assertEqual(self.files(), [])
        self.assertIn("Chưa có ảnh banner", admin.get("/admin/home-banner").get_data(as_text=True))

    def test_csrf_protected_and_hub_card(self):
        admin = self.client_for("admin")
        with mock.patch.dict(app.config, {"CSRF_ENABLED": True}):
            r = self.upload(admin, png_bytes(1920, 700))
            self.assertEqual((r.status_code, r.get_json()["message"]), (403, CSRF_MESSAGE))
            self.assertEqual(admin.delete("/api/admin/home-banner").status_code, 403)
            token = admin.get("/admin/home-banner").get_data(as_text=True).split('name="csrf-token" content="')[1].split('"')[0]
            self.assertEqual(self.upload(admin, png_bytes(1920, 700), headers={"X-CSRF-Token": token}).status_code, 200)
            self.assertEqual(admin.delete("/api/admin/home-banner", headers={"X-CSRF-Token": token}).status_code, 200)
        hub = admin.get("/admin").get_data(as_text=True)
        self.assertIn("Banner trang chủ", hub)
        self.assertIn("/admin/home-banner", hub)


@unittest.skipIf(sync_playwright is None, "chưa cài Playwright")
class HomeCarouselBrowserTest(TempDirCase):
    """Băng chiếu trên trang chủ trong trình duyệt thật: không tự chạy, mũi tên/chấm/bàn phím/vuốt, bố cục theo cỡ màn hình."""

    NOW = datetime(2090, 6, 10, 9, 0)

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
        super().setUp()
        if not self.browser:
            self.skipTest("không có trình duyệt cho Playwright")
        self.ids = []

    def tearDown(self):
        with app.app_context():
            for event_id in self.ids:
                event = db.session.get(Event, event_id)
                if event:
                    db.session.delete(event)
            db.session.commit()
        super().tearDown()

    def make_events(self, count=3, long_title=False):
        specs = [("Sự kiện A", datetime(2090, 6, 14, 8), datetime(2090, 6, 14, 12)),
                 ("Sự kiện B nhiều ngày", datetime(2090, 6, 15, 8), datetime(2090, 6, 17, 17)),
                 ("Sự kiện C", datetime(2090, 6, 20, 9), datetime(2090, 6, 20, 11))][:count]
        with app.app_context():
            for name, start, end in specs:
                title = ("Tên sự kiện rất dài " * 12) if long_title else f"{name} {self.suffix}"
                event = Event(ten_su_kien=title, ngay_bat_dau=start, ngay_ket_thuc=end, thang=start.month, nam=start.year, trang_thai="upcoming",
                              created_by=self.accounts["admin"][0], co_so="Linh Xuân", so_luong_toi_da=100,
                              thoi_gian_mo_dang_ky=start - timedelta(days=3), thoi_gian_dong_dang_ky=start - timedelta(hours=1))
                db.session.add(event)
                db.session.commit()
                self.ids.append(event.id)

    def open(self, width, height=900, touch=False):
        context = self.browser.new_context(viewport={"width": width, "height": height}, has_touch=touch)
        page = context.new_page()
        client = app.test_client()

        def handle(route):
            url = route.request.url
            if not url.startswith("http://testserver"):
                return route.abort()
            with fake_now(self.NOW):
                response = client.get(url[len("http://testserver"):])
            route.fulfill(status=response.status_code, headers={k: v for k, v in response.headers.items() if k.lower() != "content-length"},
                          body=response.get_data())

        page.route("**/*", handle)
        page.goto("http://testserver/")
        page.evaluate("document.getElementById('introSplash') && document.getElementById('introSplash').remove()")
        page.add_style_tag(content="*, *::before, *::after { animation: none !important; transition: none !important; }")   # đo bố cục, không đo giữa chừng hiệu ứng
        page.wait_for_timeout(100)
        return page

    def active(self, page):
        return page.evaluate("Number(document.querySelector('.cm-slide.is-active').dataset.slide)")

    def test_no_autoplay_arrows_dots_and_keyboard(self):
        self.make_events(3)
        page = self.open(1440)
        self.assertEqual(self.active(page), 0)
        page.wait_for_timeout(7000)                                                     # trước đây tự chuyển sau 6 giây
        self.assertEqual(self.active(page), 0)
        titles = page.evaluate("[...document.querySelectorAll('.cm-slide__title')].map(e => e.textContent)")
        self.assertIn("Sự kiện A", titles[0])
        self.assertIn("nhiều ngày", titles[1])
        page.click("#heroNext")
        self.assertEqual(self.active(page), 1)
        self.assertIn("/events/", page.get_attribute("#heroCta", "href"))              # nút trái theo sự kiện đang hiện
        page.click("#heroPrev")
        page.click("#heroPrev")
        self.assertEqual(self.active(page), 2)                                          # vòng về cuối
        page.click("#heroDots .cm-dot >> nth=1")
        self.assertEqual(self.active(page), 1)
        self.assertEqual(page.get_attribute("#heroDots .cm-dot >> nth=1", "aria-current"), "true")
        self.assertEqual(page.get_attribute("#heroPrev", "aria-label"), "Sự kiện trước")
        self.assertEqual(page.get_attribute("#heroNext", "aria-label"), "Sự kiện sau")
        box = page.evaluate("(() => { const b = document.getElementById('heroNext').getBoundingClientRect(); return [b.width, b.height]; })()")
        self.assertGreaterEqual(min(box), 44)                                            # vùng bấm 44px
        # bàn phím: Tab tới nút, Enter; mũi tên trái/phải trên chấm
        page.focus("#heroPrev")
        page.keyboard.press("Enter")
        self.assertEqual(self.active(page), 0)
        page.focus("#heroDots .cm-dot >> nth=0")
        page.keyboard.press("ArrowRight")
        self.assertEqual(self.active(page), 1)
        page.keyboard.press("ArrowLeft")
        self.assertEqual(self.active(page), 0)
        page.focus("#heroNext")
        page.keyboard.press("Space")
        self.assertEqual(self.active(page), 1)
        self.assertEqual(page.evaluate("document.querySelectorAll('.cm-slide:not(.is-active)[tabindex=\"-1\"]').length"), 2)   # Tab chỉ vào thẻ đang hiện

    def test_only_card_changes_background_stays(self):
        self.make_events(3)
        from event_checkin.utils import home_banner
        with app.test_request_context():
            home_banner.save(png_bytes(1920, 700))
        page = self.open(1440)
        src = page.get_attribute(".cm-banner__bg img", "src")
        box = page.evaluate("JSON.stringify(document.querySelector('.cm-banner__bg').getBoundingClientRect())")
        page.click("#heroNext")
        self.assertEqual(page.get_attribute(".cm-banner__bg img", "src"), src)
        self.assertEqual(page.evaluate("JSON.stringify(document.querySelector('.cm-banner__bg').getBoundingClientRect())"), box)

    def test_one_event_hides_arrows_and_dots(self):
        self.make_events(1)
        page = self.open(1440)
        self.assertEqual(page.locator("#heroPrev, #heroNext, #heroDots").count(), 0)
        self.assertEqual(page.locator(".cm-slide").count(), 1)

    def test_layout_desktop_and_phone(self):
        self.make_events(3)
        from event_checkin.utils import home_banner
        with app.test_request_context():
            home_banner.save(png_bytes(1920, 700))
        for width in (1440, 1920):
            page = self.open(width)
            m = page.evaluate("""() => { const r = s => document.querySelector(s).getBoundingClientRect();
                return {bw: r('.cm-banner').width, bh: r('.cm-banner').height, top: r('.cm-banner').top, header: document.querySelector('.site-header').getBoundingClientRect().bottom,
                        card: r('.cm-hcard').width, fit: getComputedStyle(document.querySelector('.cm-banner__bg img')).objectFit,
                        over: document.documentElement.scrollWidth > document.documentElement.clientWidth,
                        title: getComputedStyle(document.querySelector('.cm-slide__title')).fontSize, label: getComputedStyle(document.querySelector('.cm-hcard__label')).color}; }""")
            self.assertEqual(m["bw"], width)                                            # rộng 100% màn hình
            self.assertEqual(m["bh"], 520)
            self.assertAlmostEqual(m["top"], m["header"], delta=1)                      # sát dưới header
            self.assertEqual((m["card"], m["fit"], m["title"], m["label"]), (440, "cover", "22px", "rgb(194, 65, 12)"))
            self.assertFalse(m["over"])
        for width in (375, 768):
            page = self.open(width, height=800, touch=True)
            m = page.evaluate("""() => { const r = s => document.querySelector(s).getBoundingClientRect();
                return {bgBottom: r('.cm-banner__bg').bottom, copyRight: r('.cm-banner__copy').right, cardLeft: r('.cm-hcard').left,
                        cardBottom: r('.cm-hcard').bottom, arrows: getComputedStyle(document.getElementById('heroNext')).display,
                        over: document.documentElement.scrollWidth > document.documentElement.clientWidth}; }""")
            self.assertLessEqual(m["copyRight"], m["cardLeft"])                          # 2 cột như máy tính
            self.assertLessEqual(m["cardBottom"], m["bgBottom"])                         # thẻ nằm trọn trên ảnh banner
            self.assertEqual(m["arrows"], "none")                                        # ẩn mũi tên trên điện thoại
            self.assertFalse(m["over"])

    def test_search_box_lives_in_banner_above_card(self):
        self.make_events(3)
        for width in (1024, 1440, 1920):
            page = self.open(width)
            self.assertEqual(page.locator("#eventSearchInput").count(), 1)               # di chuyển, không nhân đôi
            self.assertEqual(page.locator(".cm-banner #eventSearchInput").count(), 1)
            self.assertEqual(page.locator(".filter-panel #eventSearchInput, .search-box").count(), 0)
            m = page.evaluate("""() => { const r = s => document.querySelector(s).getBoundingClientRect();
                return {s: r('.cm-search'), c: r('.cm-hcard'), h: r('.header-container > :last-child'), nav: document.querySelector('.cm-nav').getBoundingClientRect(),
                        font: getComputedStyle(document.getElementById('eventSearchInput')).fontSize, btn: getComputedStyle(document.querySelector('.cm-search__btn')).backgroundColor,
                        label: document.getElementById('eventSearchInput').getAttribute('aria-label'), ph: document.getElementById('eventSearchInput').placeholder}; }""")
            self.assertEqual((m["s"]["width"], m["s"]["height"], m["c"]["width"]), (440, 48, 440))
            self.assertAlmostEqual(m["c"]["top"] - m["s"]["bottom"], 16, delta=1)
            self.assertAlmostEqual(m["s"]["right"], m["h"]["right"], delta=1)           # mép phải thẳng hàng với nút Đăng xuất
            self.assertAlmostEqual(m["c"]["right"], m["h"]["right"], delta=1)
            self.assertEqual((m["font"], m["btn"]), ("16px", "rgb(11, 79, 138)"))
            self.assertEqual(m["ph"], "Tìm kiếm sự kiện theo tên...")
            self.assertTrue(m["label"])
            if width >= 1280:
                self.assertLessEqual(m["c"]["bottom"], 520 + 92)                       # không đè dải chấm tròn

    def test_search_placeholder_is_not_clipped(self):
        self.make_events(3)
        for width in (375, 768, 1440):
            page = self.open(width, height=800, touch=width < 800)
            m = page.evaluate("""() => { const i = document.getElementById('eventSearchInput'); const cs = getComputedStyle(i);
                const c = document.createElement('canvas').getContext('2d'); c.font = cs.fontWeight + ' ' + getComputedStyle(i, '::placeholder').fontSize + ' ' + cs.fontFamily;
                return {text: c.measureText(i.placeholder).width, room: i.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight)}; }""")
            self.assertLessEqual(m["text"], m["room"], width)

    def test_search_enter_scrolls_to_list_and_shows_escaped_summary(self):
        self.make_events(3)
        page = self.open(1440)
        page.fill("#eventSearchInput", "Sự kiện A")
        page.wait_for_timeout(700)
        self.assertEqual(page.evaluate("scrollY"), 0)                                    # gõ chữ: trang không tự nhảy
        page.press("#eventSearchInput", "Enter")
        page.wait_for_timeout(1200)
        gap = page.evaluate("document.getElementById('su-kien').getBoundingClientRect().top - document.querySelector('.site-header').getBoundingClientRect().bottom")
        self.assertGreaterEqual(gap, 0)                                                   # không bị header che
        self.assertLess(gap, 40)
        self.assertIn("Kết quả cho “Sự kiện A”", page.inner_text("#eventResultText"))
        self.assertRegex(page.inner_text("#eventResultText"), r"\(\d+ sự kiện\)")
        page.fill("#eventSearchInput", "<img src=x onerror=alert(1)>")
        page.click(".cm-search__btn")
        page.wait_for_timeout(1000)
        self.assertEqual(page.locator("#eventResultBar img").count(), 0)                 # từ khóa được escape
        self.assertIn("Không tìm thấy sự kiện nào cho “<img src=x onerror=alert(1)>”", page.inner_text("#eventResultText"))
        self.assertFalse(page.evaluate("document.getElementById('eventEmptyState').hidden"))
        page.click("#eventSearchClear")
        page.wait_for_timeout(800)
        self.assertTrue(page.evaluate("document.getElementById('eventResultBar').hidden"))
        self.assertEqual(page.input_value("#eventSearchInput"), "")

    def test_tab_order_reaches_search_then_card(self):
        self.make_events(3)
        page = self.open(1440)
        page.focus("#heroCta")
        page.keyboard.press("Tab")
        page.keyboard.press("Tab")
        self.assertEqual(page.evaluate("document.activeElement.id"), "eventSearchInput")
        page.keyboard.press("Tab")
        self.assertEqual(page.evaluate("document.activeElement.className"), "cm-search__btn")

    def test_swipe_changes_event_on_phone(self):
        """Vuốt ngang trên thẻ: dùng TouchEvent thật dựng bằng JS (ổn định hơn giả lập ngón tay qua CDP)."""
        self.make_events(3)
        page = self.open(375, height=800, touch=True)
        swipe = """([x1, x2, y]) => {
            const el = document.getElementById('heroSlider');
            const touch = (x) => new Touch({ identifier: 1, target: el, clientX: x, clientY: y });
            el.dispatchEvent(new TouchEvent('touchstart', { touches: [touch(x1)], changedTouches: [touch(x1)], bubbles: true, cancelable: true }));
            el.dispatchEvent(new TouchEvent('touchend', { touches: [], changedTouches: [touch(x2)], bubbles: true, cancelable: true }));
        }"""
        page.evaluate(swipe, [300, 80, 400])                                             # vuốt sang trái -> sự kiện sau
        self.assertEqual(self.active(page), 1)
        page.wait_for_timeout(450)
        page.evaluate(swipe, [80, 300, 400])                                             # vuốt sang phải -> sự kiện trước
        self.assertEqual(self.active(page), 0)
        page.evaluate(swipe, [200, 180, 400])                                            # vuốt ngắn (< 40px): không đổi
        self.assertEqual(self.active(page), 0)
        # hướng chéo, chủ yếu dọc (dx=-70, dy=200): không đổi
        page.evaluate("""() => { const el = document.getElementById('heroSlider'); const t = (x, y) => new Touch({ identifier: 1, target: el, clientX: x, clientY: y });
            el.dispatchEvent(new TouchEvent('touchstart', { touches: [t(200, 100)], changedTouches: [t(200, 100)], bubbles: true }));
            el.dispatchEvent(new TouchEvent('touchend', { touches: [], changedTouches: [t(130, 300)], bubbles: true })); }""")
        self.assertEqual(self.active(page), 0)

    def test_long_title_is_clamped_to_two_lines_and_multi_day_text(self):
        self.make_events(3, long_title=True)
        page = self.open(1440)
        h = page.evaluate("document.querySelector('.cm-slide.is-active .cm-slide__title').getBoundingClientRect().height")
        self.assertLessEqual(h, 22 * 1.3 * 3 + 1)                                        # tối đa 3 dòng, cỡ 22px
        page.click("#heroNext")
        text = page.inner_text(".cm-slide.is-active .cm-slide__info")
        self.assertIn("08:00 ngày 15/06 – 17:00 ngày 17/06/2090", text)                  # nhiều ngày ghi cả khoảng
        self.assertIn("Còn 100 chỗ", text)
        self.assertEqual(page.inner_text(".cm-slide.is-active .cm-date__day"), "15")
