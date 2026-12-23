"""API công khai /api/public/events + widget + trang iframe. Chạy trên DB test (xem tests/base.py).

DB test có thể đã có sự kiện khác, nên các test thứ tự chỉ xét sự kiện do chính test tạo (nhận ra bằng id)
và kiểm tra quy tắc chung (đang/sắp diễn ra đứng trước đã kết thúc) trên toàn kết quả."""
import json
import time
from datetime import timedelta

from event_checkin.controllers import public_api_controller as api
from event_checkin.models import db
from event_checkin.models.event import Event
from event_checkin.utils.timezone import now_vn_naive
from tests.base import AppTestCase, app

FIELDS = {"id", "title", "start", "end", "location", "image", "url", "status"}


class PublicApiTest(AppTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.old_config = {k: app.config.get(k) for k in ("EVENT_SITE_URL", "PUBLIC_API_RATE_LIMIT")}
        app.config["EVENT_SITE_URL"] = "https://events.example.test"
        app.config["PUBLIC_API_RATE_LIMIT"] = 100000
        cls.ids = {}
        now = now_vn_naive().replace(microsecond=0)
        h = timedelta(hours=1)
        specs = {                                   # tên: (bắt đầu, kết thúc, địa điểm, hình)
            "ended_old": (now - 400 * h, now - 399 * h, "Phòng cũ", None),
            "ended_new": (now - 300 * h, now - 299 * h, "Phòng mới", "events/ảnh có dấu & khoảng trắng.png"),
            "ongoing": (now - 1 * h, now + 1 * h, None, "events/event_1_abc.png"),
            "up_far": (now + 9000 * h, now + 9002 * h, "Hội trường", None),
            "up_near": (now + 8000 * h, now + 8001 * h, "Hội trường A", ""),
        }
        with app.app_context():
            for name, (start, end, place, image) in specs.items():
                event = Event(
                    ten_su_kien=f"Thử API công khai {name} {cls.suffix}", ngay_bat_dau=start, ngay_ket_thuc=end,
                    dia_diem=place, hinh=image, thang=start.month, nam=start.year,
                    thoi_gian_mo_dang_ky=start - 24 * h, thoi_gian_dong_dang_ky=start, created_by=cls.accounts["super_admin"][0],
                )
                db.session.add(event)
                db.session.flush()
                cls.ids[name] = event.id
            db.session.commit()

    @classmethod
    def tearDownClass(cls):
        with app.app_context():
            Event.query.filter(Event.id.in_(list(cls.ids.values()))).delete(synchronize_session=False)
            db.session.commit()
        app.config.update(cls.old_config)
        api.clear_cache()
        super().tearDownClass()

    def setUp(self):
        api.clear_cache()
        api.public_api_limiter.reset()
        self.client = app.test_client()

    def get(self, query=""):
        return self.client.get("/api/public/events" + query)

    def mine(self, response):
        wanted = {v: k for k, v in self.ids.items()}
        return [(wanted[e["id"]], e) for e in response.get_json()["events"] if e["id"] in wanted]

    # ---- giới hạn limit ----
    def test_limit_default_and_invalid_values(self):
        total = self.total_events()
        for query, expect in (("", min(4, total)), ("?limit=0", min(4, total)), ("?limit=abc", min(4, total)),
                              ("?limit=999", min(4, total)), ("?limit=-3", min(4, total)), ("?limit=1", 1),
                              ("?limit=10", min(10, total)), ("?limit=11", min(4, total)), ("?limit=2", min(2, total))):
            response = self.get(query)
            self.assertEqual(response.status_code, 200, query)
            self.assertEqual(len(response.get_json()["events"]), expect, query)

    def total_events(self):
        with app.app_context():
            return Event.query.count()

    # ---- hình dạng dữ liệu ----
    def test_response_has_exactly_the_documented_fields_and_no_login_needed(self):
        response = self.get("?limit=10")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(set(response.get_json()), {"events"})
        for event in response.get_json()["events"]:
            self.assertEqual(set(event), FIELDS)
            self.assertIn(event["status"], ("upcoming", "ongoing", "ended"))
        self.assertNotIn("set-cookie", {k.lower() for k in response.headers.keys()})

    def test_times_are_iso_with_vietnam_offset_and_not_shifted(self):
        mine = dict(self.mine(self.get("?limit=10")))
        with app.app_context():
            event = db.session.get(Event, self.ids["up_near"])
            expected = event.ngay_bat_dau.strftime("%Y-%m-%dT%H:%M:%S") + "+07:00"
        self.assertEqual(mine["up_near"]["start"], expected)
        self.assertTrue(mine["up_near"]["end"].endswith("+07:00"))

    def test_status_ongoing_upcoming_ended(self):
        mine = dict(self.mine(self.get("?limit=10")))
        self.assertEqual(mine["ongoing"]["status"], "ongoing")
        self.assertEqual(mine["up_near"]["status"], "upcoming")
        self.assertEqual(mine["ended_new"]["status"], "ended")

    def test_empty_image_becomes_null_and_other_fields_null_or_full_url(self):
        mine = dict(self.mine(self.get("?limit=10")))
        self.assertIsNone(mine["up_near"]["image"])         # hinh = ""
        self.assertIsNone(mine["up_far"]["image"])          # hinh = NULL
        self.assertIsNone(mine["ongoing"]["location"])
        self.assertEqual(mine["ongoing"]["image"], "https://events.example.test/static/events/event_1_abc.png")
        self.assertEqual(mine["up_near"]["url"], f"https://events.example.test/events/{self.ids['up_near']}/register")

    def test_image_path_is_percent_encoded_for_vietnamese_and_spaces(self):
        image = dict(self.mine(self.get("?limit=10")))["ended_new"]["image"]
        self.assertEqual(image, "https://events.example.test/static/events/%E1%BA%A3nh%20c%C3%B3%20d%E1%BA%A5u%20%26%20kho%E1%BA%A3ng%20tr%E1%BA%AFng.png")
        self.assertNotIn(" ", image)

    # ---- thứ tự ----
    def test_order_active_first_ascending_then_ended_newest_first(self):
        events = self.get("?limit=10").get_json()["events"]
        statuses = [e["status"] for e in events]
        self.assertEqual(statuses, sorted(statuses, key=lambda s: s == "ended"), "đang/sắp diễn ra phải đứng trước đã kết thúc")
        active = [e for e in events if e["status"] != "ended"]
        self.assertEqual([e["start"] for e in active], sorted(e["start"] for e in active))
        ended = [e for e in events if e["status"] == "ended"]
        self.assertEqual([e["start"] for e in ended], sorted((e["start"] for e in ended), reverse=True))
        order = [name for name, _ in self.mine(self.get("?limit=10"))]
        self.assertLess(order.index("ongoing"), order.index("up_near"))
        self.assertLess(order.index("up_near"), order.index("up_far"))
        if "ended_new" in order and "ended_old" in order:
            self.assertLess(order.index("ended_new"), order.index("ended_old"))

    def test_tops_up_with_ended_events_when_few_upcoming(self):
        with app.app_context():
            active = Event.query.filter(Event.ngay_ket_thuc >= now_vn_naive()).count()
            total = Event.query.count()
        limit = 10
        events = self.get(f"?limit={limit}").get_json()["events"]
        self.assertEqual(len(events), min(limit, total))
        self.assertEqual(sum(1 for e in events if e["status"] != "ended"), min(active, limit))
        if active < limit:
            self.assertTrue(any(e["status"] == "ended" for e in events) or total == active)

    # ---- header, cache, CORS ----
    def test_cors_and_cache_headers_only_on_public_routes(self):
        response = self.get()
        self.assertEqual(response.headers["Access-Control-Allow-Origin"], "*")
        self.assertNotIn("Access-Control-Allow-Credentials", response.headers)
        self.assertEqual(response.headers["Cache-Control"], "public, max-age=60")
        other = self.client.get("/api/events")
        self.assertNotIn("Access-Control-Allow-Origin", other.headers)
        self.assertNotIn("Content-Security-Policy", other.headers)
        self.assertNotIn("Access-Control-Allow-Origin", self.client.get("/").headers)

    def test_preflight_options_works(self):
        response = self.client.open("/api/public/events", method="OPTIONS")
        self.assertIn(response.status_code, (200, 204))
        self.assertEqual(response.headers["Access-Control-Allow-Origin"], "*")

    def test_server_cache_per_limit_for_60_seconds(self):
        calls = []
        original = api._build_payload
        api._build_payload = lambda limit: (calls.append(limit), original(limit))[1]
        try:
            self.get("?limit=2"); self.get("?limit=2"); self.get("?limit=3"); self.get("?limit=2")
        finally:
            api._build_payload = original
        self.assertEqual(calls, [2, 3])
        # hết hạn -> truy vấn lại
        with api._cache_lock:
            for key, (expires, body) in list(api._cache.items()):
                api._cache[key] = (time.monotonic() - 1, body)
        self.get("?limit=2")

    def test_error_returns_generic_500_and_is_not_cached(self):
        original = api._build_payload

        def boom(limit):
            raise RuntimeError("chi tiết nội bộ: mật khẩu DB")
        api._build_payload = boom
        try:
            with self.assertLogs(app.logger, level="ERROR"):
                response = self.get()
            self.assertEqual(response.status_code, 500)
            self.assertNotIn("mật khẩu", response.get_data(as_text=True))
            self.assertEqual(response.headers["Access-Control-Allow-Origin"], "*")
            self.assertNotIn("max-age=60", response.headers.get("Cache-Control", ""))
        finally:
            api._build_payload = original
        self.assertEqual(self.get().status_code, 200, "lỗi trước đó không được cache")

    def test_rate_limit_is_separate_and_returns_429(self):
        app.config["PUBLIC_API_RATE_LIMIT"] = 3
        try:
            codes = [self.get().status_code for _ in range(5)]
        finally:
            app.config["PUBLIC_API_RATE_LIMIT"] = 100000
        self.assertEqual(codes, [200, 200, 200, 429, 429])
        self.assertEqual(self.get("?limit=1").status_code, 200)   # đã đặt lại bộ đếm ở setUp -> chỉ test này bị chặn

    def test_sql_injection_in_limit_is_harmless(self):
        response = self.get("?limit=1;DROP TABLE events")
        self.assertEqual(response.status_code, 200)
        self.assertGreater(self.total_events(), 0)

    # ---- widget và iframe ----
    def test_widget_js_served_with_js_type_and_reads_src(self):
        response = self.client.get("/api/public/events/widget.js")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.headers["Content-Type"].startswith("application/javascript"))
        text = response.get_data(as_text=True)
        self.assertIn("data-cilm-events", text)
        self.assertIn("script.src", text)
        self.assertNotIn("innerHTML", text)
        self.assertNotIn("127.0.0.1", text)
        self.assertNotIn("http://localhost", text)

    def test_embed_page_is_frameable_only_here(self):
        response = self.client.get("/api/public/events/embed")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.headers["Content-Type"].startswith("text/html"))
        self.assertEqual(response.headers["Content-Security-Policy"], "frame-ancestors *")
        self.assertNotIn("X-Frame-Options", response.headers)
        self.assertIn("data-cilm-events", response.get_data(as_text=True))

    # ---- trang chi tiết với sự kiện đã kết thúc ----
    def test_detail_page_of_ended_event_is_viewable(self):
        response = self.client.get(f"/events/{self.ids['ended_old']}/register")
        self.assertEqual(response.status_code, 200)
        self.assertIn(f"Thử API công khai ended_old {self.suffix}", response.get_data(as_text=True))


class IframeAdminPageTest(AppTestCase):
    """Trang "Nhúng sự kiện (iframe)" nằm trong Khóa API, chỉ super_admin."""

    def test_only_super_admin_can_open(self):
        for role in ("admin", "staff"):
            response = self.client_for(role).get("/admin/api-key/iframe")
            self.assertIn(response.status_code, (302, 403), role)
        self.assertIn(self.client_for(None).get("/admin/api-key/iframe").status_code, (302, 401, 403))
        response = self.client_for("super_admin").get("/admin/api-key/iframe")
        self.assertEqual(response.status_code, 200)
        text = response.get_data(as_text=True)
        self.assertIn("/api/public/events/embed", text)
        self.assertIn("/api/public/events/widget.js", text)
        self.assertNotIn("Access-Control-Allow-Origin", response.headers)      # trang quản trị không nới CORS

    def test_button_on_api_key_page_leads_to_it(self):
        text = self.client_for("super_admin").get("/admin/api-key").get_data(as_text=True)
        self.assertIn("/admin/api-key/iframe", text)

    def test_page_uses_configured_site_url(self):
        old = app.config.get("EVENT_SITE_URL")
        app.config["EVENT_SITE_URL"] = "https://events.example.test"
        try:
            text = self.client_for("super_admin").get("/admin/api-key/iframe").get_data(as_text=True)
        finally:
            app.config["EVENT_SITE_URL"] = old
        self.assertIn("https://events.example.test", text)
