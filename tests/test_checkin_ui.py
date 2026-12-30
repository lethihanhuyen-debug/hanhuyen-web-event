"""Trang check-in chạy JS thật: form tại chỗ và quét camera (luồng video giả chứa ảnh QR do server tạo)."""
from unittest import mock

from tests.base import app
from tests.browser import BrowserTestCase
from tests.test_walk_in import WalkInBase

from event_checkin.utils import qr

FAKE_CAMERA = """
(() => {
  const image = new Image();
  image.src = %r;
  const canvas = document.createElement('canvas');
  canvas.width = canvas.height = 480;
  const context = canvas.getContext('2d');
  setInterval(() => {
    context.fillStyle = '#fff';
    context.fillRect(0, 0, 480, 480);
    if (image.complete) context.drawImage(image, 40, 40, 400, 400);
  }, 50);
  Object.defineProperty(navigator, 'mediaDevices', { value: { getUserMedia: async () => canvas.captureStream(20) } });
})();
"""


class CheckinUiTest(WalkInBase, BrowserTestCase):
    def open_checkin(self, camera_image=None):
        client = self.client_for("staff")
        if camera_image:
            page = self.open_page(f"/checkin/{self.event_id}", client=client)
            page.add_init_script(FAKE_CAMERA % camera_image)
            page.reload()
            page.wait_for_load_state("load")
            return page
        return self.open_page(f"/checkin/{self.event_id}", client=client, width=390)

    def test_walk_in_flow(self):
        code = f"{self.prefix}U1"
        with mock.patch.dict(app.config, {"CSRF_ENABLED": True}):
            page = self.open_checkin()
            self.assertFalse(page.is_visible("#walkInForm"))
            page.fill("#checkinInput", code)
            page.press("#checkinInput", "Enter")
            page.wait_for_selector("#walkInOpen", state="visible")
            self.assertIn("chưa đăng ký", page.inner_text("#checkinResult"))
            self.assertEqual(self.records("U1"), [])              # không tự tạo
            page.click("#walkInOpen")
            page.fill("#walkInForm [name=ho_ten]", "Khách Màn Hình")
            page.fill("#walkInForm [name=email]", "a@gmail.com")
            page.select_option("#walkInForm [name=don_vi_id]", str(self.don_vi_id))
            page.select_option("#walkInForm [name=chuc_vu]", "Sinh viên")
            page.click("#walkInForm [type=submit]")
            page.wait_for_selector("#walkInError", state="visible")
            page.fill("#walkInForm [name=email]", "u1@hcmussh.edu.vn")
            page.click("#walkInForm [type=submit]")
            page.wait_for_selector("#walkInForm", state="hidden")
            self.assertIn("Khách Màn Hình", page.inner_text("#checkinResult"))
            page.wait_for_function("document.querySelector('[data-stat=walk]').textContent === '1'")
        self.assertEqual([r[0] for r in self.records("U1")], ["walk_in"])
        self.assertFalse(page.evaluate("document.documentElement.scrollWidth > document.documentElement.clientWidth"))
        self.assertEqual(page.js_errors, [])

    def test_camera_reads_server_qr_once(self):
        code, token = self.add_registration("U2")
        page = self.open_checkin(camera_image=qr.png_data_url(qr.qr_png(token)))
        page.click("#cameraToggle")
        page.wait_for_function("document.querySelector('#checkinResult').textContent.includes(%r)" % code, timeout=15000)
        page.wait_for_timeout(1500)                   # mã còn trước camera: không ghi thêm
        self.assertEqual(len(self.records("U2")), 1)
        page.click("#cameraToggle")
        self.assertFalse(page.is_visible("#cameraVideo"))
        self.assertEqual(page.js_errors, [])
