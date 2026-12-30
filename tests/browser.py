"""Chạy JS của trang bằng Playwright + trình duyệt thật, phục vụ bằng Flask test client (không mở cổng mạng)."""
import unittest

from tests.base import AppTestCase

try:
    from playwright.sync_api import sync_playwright
except Exception:  # noqa: BLE001
    sync_playwright = None

ORIGIN = "http://testserver"


@unittest.skipIf(sync_playwright is None, "chưa cài Playwright")
class BrowserTestCase(AppTestCase):
    browser = None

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

    def open_page(self, path, client=None, width=1280):
        """Mở trang; trả về page. Lỗi JS gom vào page.js_errors."""
        client = client or self.client_for(None)
        context = self.browser.new_context(viewport={"width": width, "height": 900})
        self.addCleanup(context.close)
        page = context.new_page()
        page.js_errors = []
        page.on("pageerror", lambda error: page.js_errors.append(str(error)))

        def handle(route):
            request = route.request
            if not request.url.startswith(ORIGIN):
                return route.abort()
            headers = {k: v for k, v in request.headers.items() if k.lower() in ("content-type", "x-csrf-token", "accept")}
            response = client.open(request.url[len(ORIGIN):], method=request.method, data=request.post_data_buffer,
                                   headers=headers)
            route.fulfill(status=response.status_code, body=response.get_data(),
                          headers={k: v for k, v in response.headers.items() if k.lower() != "content-length"})

        page.route("**/*", handle)
        page.goto(ORIGIN + path)
        page.wait_for_load_state("load")
        return page
