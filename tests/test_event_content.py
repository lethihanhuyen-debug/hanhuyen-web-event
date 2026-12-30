"""Trang chi tiết sự kiện: chương trình, câu hỏi thường gặp, thêm vào Google Calendar, Open Graph, chia sẻ, CSRF, m011."""
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

from sqlalchemy import inspect

from event_checkin.models import db
from event_checkin.models.event import Event
from event_checkin.models.event_content import EventChuongTrinh, EventFaq, EventFaqSetting, FaqChung
from event_checkin.utils import calendar_links
from event_checkin.utils.csrf import CSRF_MESSAGE
from event_checkin.utils.timezone import now_vn_naive
from tests.base import AppTestCase, app

ROOT = Path(__file__).resolve().parent.parent


def iso(moment):
    return moment.strftime("%Y-%m-%dT%H:%M")


class ContentBase(AppTestCase):
    def setUp(self):
        self.created = []
        self.shared_backup = None
        with app.app_context():
            self.shared_backup = [(r.thu_tu, r.cau_hoi, r.tra_loi) for r in FaqChung.query.all()]
            FaqChung.query.delete()
            db.session.commit()
        self.client = self.client_for("admin")

    def tearDown(self):
        with app.app_context():
            for event_id in self.created:
                event = db.session.get(Event, event_id)
                if event:
                    db.session.delete(event)
            FaqChung.query.delete()
            for thu_tu, q, a in self.shared_backup:
                db.session.add(FaqChung(thu_tu=thu_tu, cau_hoi=q, tra_loi=a))
            db.session.commit()

    def payload(self, days=1, **extra):
        start = (now_vn_naive() + timedelta(days=5)).replace(hour=8, minute=0, second=0, microsecond=0)
        end = (start + timedelta(days=days - 1)).replace(hour=17)
        data = {
            "ten_su_kien": f"[THU-ND] Sự kiện {self.suffix}",
            "ngay_bat_dau": iso(start), "ngay_ket_thuc": iso(end),
            "thoi_gian_mo_dang_ky": iso(now_vn_naive() + timedelta(minutes=5)),
            "thoi_gian_dong_dang_ky": iso(start - timedelta(hours=1)),
            "mo_ta": "Dòng một\nDòng hai <b>không phải HTML</b>",
        }
        data.update(extra)
        return data, start

    def create(self, days=1, **extra):
        data, start = self.payload(days, **extra)
        response = self.client.post("/api/admin/events", json=data)
        if response.status_code == 200:
            self.created.append(response.get_json()["data"]["id"])
        return response, start

    def rows(self, event_id):
        with app.app_context():
            program = EventChuongTrinh.query.filter_by(event_id=event_id).order_by(EventChuongTrinh.thu_tu).all()
            faq = EventFaq.query.filter_by(event_id=event_id).order_by(EventFaq.thu_tu).all()
            return [r.noi_dung for r in program], [r.cau_hoi for r in faq]


class ProgramRulesTest(ContentBase):
    def test_single_day_program_saved_in_order_and_returned(self):
        response, _ = self.create(chuong_trinh=[
            {"gio_bat_dau": "09:00", "gio_ket_thuc": "10:00", "noi_dung": "Khai mạc", "dien_gia": "TS. A"},
            {"gio_bat_dau": "08:30", "noi_dung": "Đón khách"},
        ], faq_rieng=[{"cau_hoi": "Mang gì?", "tra_loi": "Thẻ sinh viên"}], dung_faq_chung=True)
        self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
        data = response.get_json()["data"]
        self.assertEqual([r["noi_dung"] for r in data["chuong_trinh"]], ["Khai mạc", "Đón khách"])  # giữ đúng thứ tự gửi lên
        self.assertEqual(data["chuong_trinh"][0]["gio_ket_thuc"], "10:00")
        self.assertIsNone(data["chuong_trinh"][0]["ngay"])
        self.assertTrue(data["dung_faq_chung"])
        self.assertEqual(data["faq_rieng"][0]["cau_hoi"], "Mang gì?")

    def test_validation_errors_and_nothing_saved(self):
        bad = [
            ([{"gio_bat_dau": "", "noi_dung": "x"}], "giờ bắt đầu"),
            ([{"gio_bat_dau": "25:00", "noi_dung": "x"}], "giờ bắt đầu không hợp lệ"),
            ([{"gio_bat_dau": "09:00", "gio_ket_thuc": "09:00", "noi_dung": "x"}], "giờ kết thúc phải sau"),
            ([{"gio_bat_dau": "09:00", "gio_ket_thuc": "08:00", "noi_dung": "x"}], "giờ kết thúc phải sau"),
            ([{"gio_bat_dau": "09:00", "noi_dung": " "}], "nội dung"),
            ([{"gio_bat_dau": "09:00", "noi_dung": "x" * 301}], "tối đa 300"),
            ([{"gio_bat_dau": "09:00", "noi_dung": "x", "dien_gia": "y" * 151}], "tối đa 150"),
            ([{"gio_bat_dau": "09:00", "noi_dung": "x"}] * 41, "tối đa 40"),
            ("không phải danh sách", "không hợp lệ"),
        ]
        for program, expected in bad:
            response, _ = self.create(chuong_trinh=program)
            self.assertEqual(response.status_code, 400, expected)
            self.assertIn(expected, response.get_json()["message"])
        with app.app_context():
            self.assertEqual(Event.query.filter(Event.ten_su_kien.like(f"%{self.suffix}")).count(), 0)

    def test_multi_day_requires_day_inside_range(self):
        _, start = self.payload(days=2)
        ok_day = start.date().isoformat()
        out_day = (start + timedelta(days=5)).date().isoformat()
        response, _ = self.create(days=2, chuong_trinh=[{"gio_bat_dau": "09:00", "noi_dung": "x"}])
        self.assertEqual(response.status_code, 400)
        self.assertIn("cần chọn ngày", response.get_json()["message"])
        response, _ = self.create(days=2, chuong_trinh=[{"ngay": out_day, "gio_bat_dau": "09:00", "noi_dung": "x"}])
        self.assertEqual(response.status_code, 400)
        self.assertIn("nằm ngoài thời gian sự kiện", response.get_json()["message"])
        response, _ = self.create(days=2, chuong_trinh=[{"ngay": ok_day, "gio_bat_dau": "09:00", "noi_dung": "x"}])
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["data"]["chuong_trinh"][0]["ngay"], ok_day)

    def test_faq_limits(self):
        for items, expected in (
            ([{"cau_hoi": "", "tra_loi": "a"}], "câu hỏi"),
            ([{"cau_hoi": "q", "tra_loi": ""}], "câu trả lời"),
            ([{"cau_hoi": "q" * 301, "tra_loi": "a"}], "tối đa 300"),
            ([{"cau_hoi": "q", "tra_loi": "a" * 2001}], "tối đa 2000"),
            ([{"cau_hoi": "q", "tra_loi": "a"}] * 31, "tối đa 30"),
        ):
            response, _ = self.create(faq_rieng=items)
            self.assertEqual(response.status_code, 400, expected)
            self.assertIn(expected, response.get_json()["message"])


class UpdateSemanticsTest(ContentBase):
    def setUp(self):
        super().setUp()
        response, self.start = self.create(chuong_trinh=[{"gio_bat_dau": "09:00", "noi_dung": "Mục 1"}],
                                           faq_rieng=[{"cau_hoi": "Q1", "tra_loi": "A1"}])
        self.assertEqual(response.status_code, 200)
        self.event_id = response.get_json()["data"]["id"]

    def update(self, **extra):
        data, _ = self.payload()
        data.update(extra)
        return self.client.put(f"/api/admin/events/{self.event_id}", json=data)

    def test_absent_fields_keep_content(self):
        response = self.update(mo_ta="Đổi mô tả")
        self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
        self.assertEqual(self.rows(self.event_id), (["Mục 1"], ["Q1"]))

    def test_empty_list_deletes_all_and_list_replaces(self):
        self.assertEqual(self.update(chuong_trinh=[], faq_rieng=[{"cau_hoi": "Q2", "tra_loi": "A2"}]).status_code, 200)
        self.assertEqual(self.rows(self.event_id), ([], ["Q2"]))

    def test_error_rolls_back_event_and_content(self):
        response = self.update(ten_su_kien="Tên mới không được lưu",
                               faq_rieng=[{"cau_hoi": "Q9", "tra_loi": "A9"}],
                               chuong_trinh=[{"gio_bat_dau": "09:00", "gio_ket_thuc": "08:00", "noi_dung": "sai"}])
        self.assertEqual(response.status_code, 400)
        with app.app_context():
            self.assertNotEqual(db.session.get(Event, self.event_id).ten_su_kien, "Tên mới không được lưu")
        self.assertEqual(self.rows(self.event_id), (["Mục 1"], ["Q1"]))

    def test_changing_dates_outside_program_is_error_not_deletion(self):
        # sự kiện 1 ngày -> 2 ngày: dòng cũ chưa có ngày => báo lỗi, không xóa dòng nào
        response = self.update(ngay_ket_thuc=iso(self.start + timedelta(days=1, hours=9)))
        self.assertEqual(response.status_code, 400)
        self.assertIn("cần chọn ngày", response.get_json()["message"])
        self.assertEqual(self.rows(self.event_id), (["Mục 1"], ["Q1"]))
        # ...nhưng vừa đổi ngày vừa gửi chương trình đã gán ngày thì lưu được trong cùng một lần
        response = self.update(ngay_ket_thuc=iso(self.start + timedelta(days=1, hours=9)),
                               chuong_trinh=[{"ngay": self.start.date().isoformat(), "gio_bat_dau": "09:00", "noi_dung": "Mục 1"}])
        self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
        # rút ngắn khoảng ngày làm dòng rơi ra ngoài => lỗi rõ ràng
        response = self.update(ngay_ket_thuc=iso(self.start.replace(hour=17)),
                               ngay_bat_dau=iso((self.start + timedelta(days=1)).replace(hour=8)))
        self.assertEqual(response.status_code, 400)

    def test_delete_event_removes_content(self):
        super_client = self.client_for("super_admin")
        self.assertEqual(super_client.delete(f"/api/admin/events/{self.event_id}").status_code, 200)
        self.created.remove(self.event_id)
        self.assertEqual(self.rows(self.event_id), ([], []))


class PermissionAndCsrfTest(ContentBase):
    def test_staff_cannot_write_or_open_faq_admin(self):
        staff = self.client_for("staff")
        data, _ = self.payload()
        self.assertEqual(staff.post("/api/admin/events", json=data).status_code, 403)
        self.assertEqual(staff.put("/api/admin/faq-chung", json={"items": []}).status_code, 403)
        self.assertEqual(staff.get("/admin/faq").status_code, 302)   # trang: chuyển về trang của staff, không vào được
        self.assertNotIn("Câu hỏi thường gặp chung", staff.get("/admin/faq", follow_redirects=True).get_data(as_text=True))
        self.assertEqual(self.client_for().put("/api/admin/faq-chung", json={"items": []}).status_code, 401)

    def test_csrf_missing_or_wrong_token_rejected_and_correct_accepted(self):
        data, _ = self.payload()
        with mock.patch.dict(app.config, {"CSRF_ENABLED": True}):
            r = self.client.post("/api/admin/events", json=data)
            self.assertEqual(r.status_code, 403)
            self.assertEqual(r.get_json()["message"], CSRF_MESSAGE)
            r = self.client.post("/api/admin/events", json=data, headers={"X-CSRF-Token": "sai"})
            self.assertEqual(r.status_code, 403)
            html = self.client.get("/admin/events").get_data(as_text=True)
            token = html.split('name="csrf-token" content="')[1].split('"')[0]
            self.assertTrue(token)
            r = self.client.post("/api/admin/events", json=data, headers={"X-CSRF-Token": token})
            self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
            event_id = r.get_json()["data"]["id"]
            self.created.append(event_id)
            self.assertEqual(self.client.put(f"/api/admin/events/{event_id}", json=data).status_code, 403)
            self.assertEqual(self.client.put(f"/api/admin/events/{event_id}", json=data, headers={"X-CSRF-Token": token}).status_code, 200)
            # route FAQ chung cũng kiểm tra
            self.assertEqual(self.client.put("/api/admin/faq-chung", json={"items": []}).status_code, 403)
            self.assertEqual(self.client.put("/api/admin/faq-chung", json={"items": []}, headers={"X-CSRF-Token": token}).status_code, 200)

    def test_token_from_another_session_rejected(self):
        with mock.patch.dict(app.config, {"CSRF_ENABLED": True}):
            token = self.client.get("/admin/events").get_data(as_text=True).split('name="csrf-token" content="')[1].split('"')[0]
            other = self.client_for("admin")
            r = other.put("/api/admin/faq-chung", json={"items": []}, headers={"X-CSRF-Token": token})
            self.assertEqual(r.status_code, 403)

    def test_public_pages_do_not_emit_csrf_meta_or_cookie(self):
        r = app.test_client().get("/")
        self.assertNotIn("csrf-token", r.get_data(as_text=True))
        self.assertNotIn("session=", r.headers.get("Set-Cookie", ""))


class SharedFaqTest(ContentBase):
    def test_shared_faq_crud_order_and_toggle(self):
        items = [{"cau_hoi": "Chung 1", "tra_loi": "A"}, {"cau_hoi": "Chung 2", "tra_loi": "B"}]
        r = self.client.put("/api/admin/faq-chung", json={"items": items})
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        self.assertEqual([i["cau_hoi"] for i in self.client.get("/api/admin/faq-chung").get_json()["data"]], ["Chung 1", "Chung 2"])
        self.assertEqual(self.client.get("/admin/faq").status_code, 200)
        # sự kiện tắt công tắc: không thấy; bật: thấy sau câu hỏi riêng
        resp, _ = self.create(faq_rieng=[{"cau_hoi": "Riêng 1", "tra_loi": "X"}])
        event_id = resp.get_json()["data"]["id"]
        html = app.test_client().get(f"/events/{event_id}/register").get_data(as_text=True)
        self.assertIn("Riêng 1", html)
        self.assertNotIn("Chung 1", html)
        data, _ = self.payload()
        self.client.put(f"/api/admin/events/{event_id}", json={**data, "dung_faq_chung": True})
        html = app.test_client().get(f"/events/{event_id}/register").get_data(as_text=True)
        self.assertLess(html.index("Riêng 1"), html.index("Chung 1"))
        self.assertLess(html.index("Chung 1"), html.index("Chung 2"))

    def test_shared_faq_limits_and_error_keeps_old(self):
        self.client.put("/api/admin/faq-chung", json={"items": [{"cau_hoi": "Cũ", "tra_loi": "A"}]})
        r = self.client.put("/api/admin/faq-chung", json={"items": [{"cau_hoi": "q", "tra_loi": "a"}] * 31})
        self.assertEqual(r.status_code, 400)
        self.assertEqual([i["cau_hoi"] for i in self.client.get("/api/admin/faq-chung").get_json()["data"]], ["Cũ"])
        self.assertEqual(self.client.put("/api/admin/faq-chung", json={"x": 1}).status_code, 400)


class PublicPageTest(ContentBase):
    def page(self, event_id):
        return app.test_client().get(f"/events/{event_id}/register").get_data(as_text=True)

    def test_sections_hidden_when_empty(self):
        resp, _ = self.create(mo_ta="")
        html = self.page(resp.get_json()["data"]["id"])
        for heading in ("Giới thiệu", "Chương trình", "Câu hỏi thường gặp"):
            self.assertNotIn(f">{heading}</h2>", html)

    def test_sections_shown_escaped_and_ordered(self):
        resp, _ = self.create(
            chuong_trinh=[{"gio_bat_dau": "09:00", "gio_ket_thuc": "10:15", "noi_dung": "<script>alert(1)</script>", "dien_gia": "TS. B"}],
            faq_rieng=[{"cau_hoi": "Hỏi <i>gì</i>?", "tra_loi": "Đáp <img src=x>"}])
        html = self.page(resp.get_json()["data"]["id"])
        self.assertNotIn("<script>alert(1)</script>", html)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", html)
        self.assertNotIn("<img src=x>", html)
        self.assertIn("09:00 – 10:15", html)
        self.assertIn("&lt;b&gt;không phải HTML&lt;/b&gt;", html)
        gioi_thieu, chuong_trinh, faq = (html.index(k) for k in (">Giới thiệu</h2>", ">Chương trình</h2>", ">Câu hỏi thường gặp</h2>"))
        self.assertTrue(gioi_thieu < chuong_trinh < faq)

    def test_multi_day_program_grouped_by_day(self):
        _, start = self.payload(days=2)
        d1, d2 = start.date(), (start + timedelta(days=1)).date()
        resp, _ = self.create(days=2, chuong_trinh=[
            {"ngay": d2.isoformat(), "gio_bat_dau": "09:00", "noi_dung": "Ngày hai"},
            {"ngay": d1.isoformat(), "gio_bat_dau": "14:00", "noi_dung": "Ngày một"}])
        html = self.page(resp.get_json()["data"]["id"])
        self.assertLess(html.index(d1.strftime("%d/%m/%Y")), html.index("Ngày một"))
        self.assertLess(html.index("Ngày một"), html.index(d2.strftime("%d/%m/%Y") + "</h3>"))
        self.assertLess(html.index(d2.strftime("%d/%m/%Y") + "</h3>"), html.index("Ngày hai"))

    def test_page_opens_if_content_tables_missing(self):
        resp, _ = self.create()
        with mock.patch("event_checkin.utils.event_content.EventChuongTrinh") as broken:
            broken.query.filter_by.side_effect = RuntimeError("thiếu bảng")
            r = app.test_client().get(f"/events/{resp.get_json()['data']['id']}/register")
        self.assertEqual(r.status_code, 200)

    def test_open_graph_tags(self):
        resp, _ = self.create(mo_ta="M" * 400)
        event_id = resp.get_json()["data"]["id"]
        html = self.page(event_id)
        self.assertIn('property="og:title"', html)
        self.assertIn(f'content="http://localhost/events/{event_id}/register"', html)
        self.assertIn('property="og:image" content="http://localhost/static/', html)
        description = html.split('property="og:description" content="')[1].split('"')[0]
        self.assertLessEqual(len(description), 160)
        self.assertTrue(description.endswith("…"))
        with mock.patch.dict(app.config, {"EVENT_SITE_URL": "https://su-kien.example.vn"}):
            self.assertIn(f'content="https://su-kien.example.vn/events/{event_id}/register"', self.page(event_id))

    def test_share_button_and_calendar_menu(self):
        resp, _ = self.create()
        html = self.page(resp.get_json()["data"]["id"])
        self.assertIn('id="shareBtn"', html)
        self.assertIn('aria-label="Chia sẻ sự kiện"', html)          # nút chỉ có biểu tượng nên phải có tên cho trình đọc màn hình
        self.assertIn("Thêm vào lịch", html)
        self.assertIn("calendar.google.com/calendar/render", html)


class CalendarTest(ContentBase):
    def test_google_calendar_link_is_direct_and_has_no_ics_file(self):
        resp, start = self.create(ten_su_kien="Hội thảo A & B", dia_diem="Phòng 1")
        event_id = resp.get_json()["data"]["id"]
        html = app.test_client().get(f"/events/{event_id}/register").get_data(as_text=True).replace("&amp;", "&")
        self.assertIn("Thêm vào lịch", html)
        self.assertNotIn(".ics", html)
        self.assertNotIn("cal-menu", html)
        link = html.split('href="https://calendar.google.com/calendar/render?')[1].split('"')[0]
        self.assertIn("action=TEMPLATE", link)
        self.assertIn("ctz=Asia%2FHo_Chi_Minh", link)
        self.assertIn(f"dates={start:%Y%m%dT%H%M%S}%2F", link)
        self.assertIn("text=H%E1%BB%99i%20th%E1%BA%A3o%20A%20%26%20B", link)
        self.assertEqual(app.test_client().get(f"/events/{event_id}/calendar.ics").status_code, 404)   # route .ics đã bỏ

    def test_no_calendar_button_for_ended_event(self):
        past_start = now_vn_naive() - timedelta(days=3)
        response, _ = self.create(da_to_chuc="1", so_dang_ky_nhap_tay="5",
                                  ngay_bat_dau=iso(past_start), ngay_ket_thuc=iso(past_start + timedelta(hours=3)))
        self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
        html = app.test_client().get(f"/events/{response.get_json()['data']['id']}/register").get_data(as_text=True)
        self.assertNotIn("Thêm vào lịch", html)
        self.assertIn('id="shareBtn"', html)


class RegisterCtaTest(ContentBase):
    def make_event(self, open_offset_hours=-2, close_offset_hours=24):
        now = now_vn_naive()
        with app.app_context():
            admin_id = self.accounts["admin"][0]
            event = Event(
                ten_su_kien=f"[THU-ND] CTA {self.suffix}", ngay_bat_dau=now + timedelta(days=2), ngay_ket_thuc=now + timedelta(days=2, hours=3),
                thang=now.month, nam=now.year, trang_thai="upcoming", created_by=admin_id,
                thoi_gian_mo_dang_ky=now + timedelta(hours=open_offset_hours), thoi_gian_dong_dang_ky=now + timedelta(hours=close_offset_hours),
            )
            db.session.add(event)
            db.session.commit()
            self.created.append(event.id)
            return event.id

    def page(self, event_id):
        return app.test_client().get(f"/events/{event_id}/register").get_data(as_text=True)

    def test_open_registration_has_only_sticky_bar_no_top_button(self):
        html = self.page(self.make_event())
        self.assertNotIn('id="registerCta"', html)             # bỏ nút Đăng ký ở đầu trang
        self.assertEqual(html.count("data-register-cta"), 1)     # chỉ còn thanh cố định (điện thoại)
        self.assertIn('id="regSticky"', html)
        self.assertIn('id="registerForm"', html)
        self.assertIn("Hạn đăng ký: ", html)
        self.assertNotIn("detail-reg-status", html)

    def test_dom_order_title_info_form_then_content_and_no_image_area_without_image(self):
        """Dưới 1024px một cột theo thứ tự: tên, thông tin, (ảnh), form, giới thiệu...; trên 1024px CSS xếp lại thành hai cột."""
        event_id = self.make_event()
        with app.app_context():
            event = db.session.get(Event, event_id)
            event.mo_ta = "Giới thiệu thử."
            db.session.commit()
        html = self.page(event_id)
        order = [html.index(x) for x in ('class="detail-title"', 'class="detail-info"', 'id="registerForm"')]
        self.assertEqual(order, sorted(order))
        self.assertIn('id="secGioiThieu"', html)               # thứ tự hiển thị (form trước giới thiệu) do CSS order, xem DetailLayoutBrowserTest
        self.assertNotIn("event-media", html)                 # không có ảnh: bỏ hẳn vùng ảnh, không có hình lịch thay thế
        self.assertNotIn("event-media__ph", html)
        self.assertIn('class="detail-status detail-status--upcoming">Sắp diễn ra<', html)

    def test_form_labels_required_marks_and_input_hints(self):
        html = self.page(self.make_event())
        for text in ("Mã số CB/SV", "Họ tên", "Đơn vị", "Đối tượng", "Số điện thoại", "Email", "Đăng ký tham gia", "Gửi đăng ký"):
            self.assertIn(text, html)
        for name in ("ma_cbsv", "ho_ten", "don_vi", "chuc_vu", "so_dien_thoai", "email"):      # tên trường không đổi
            self.assertIn(f'name="{name}"', html)
        self.assertIn('autocomplete="name"', html)
        self.assertIn('type="tel" inputmode="tel"', html)
        self.assertIn('autocomplete="tel"', html)
        self.assertIn('type="email" inputmode="email"', html)
        self.assertIn('autocomplete="email"', html)
        # * đúng quy tắc: mã, họ tên, đối tượng, email (server bắt buộc) + đơn vị (trang bắt chọn khi có danh sách); SĐT không có *
        form = html[html.index('id="registerForm"'):html.index("</form>")]
        for name in ("ma_cbsv", "ho_ten", "chuc_vu", "email"):
            self.assertRegex(form, rf'name="{name}"[^>]*required')
        self.assertNotRegex(form, r'name="so_dien_thoai"[^>]*required')
        self.assertEqual(form.count('class="req"'), 4 + (1 if 'name="don_vi" id="don_vi" required' in form else 0))

    def test_question_field_is_collapsed_into_one_line_only_when_enabled(self):
        event_id = self.make_event()
        self.assertNotIn('id="questionToggle"', self.page(event_id))
        with app.app_context():
            db.session.get(Event, event_id).cho_phep_cau_hoi = True
            db.session.commit()
        html = self.page(event_id)
        self.assertIn("+ Gửi câu hỏi cho diễn giả", html)
        self.assertIn("(không bắt buộc)", html)
        self.assertRegex(html, r'id="questionBox"[^>]*hidden')
        self.assertIn('name="cau_hoi" id="cau_hoi" rows="3"', html)

    def test_not_yet_open_shows_status_card_instead_of_form(self):
        html = self.page(self.make_event(open_offset_hours=5, close_offset_hours=30))
        self.assertIn("Chưa đến thời gian mở đăng ký cho sự kiện này.", html)
        self.assertIn("Mở đăng ký lúc ", html)
        self.assertNotIn("Hạn đăng ký: ", html)
        for marker in ('id="regSticky"', 'id="registerForm"'):
            self.assertNotIn(marker, html)
        self.assertIn('id="registerStatusCard"', html)

    def test_closed_window_shows_status_card(self):
        html = self.page(self.make_event(open_offset_hours=-30, close_offset_hours=-1))
        self.assertIn("Đã hết thời gian đăng ký cho sự kiện này.", html)
        self.assertIn('id="registerStatusCard"', html)
        self.assertNotIn('id="registerForm"', html)

    def test_full_event_shows_status_card(self):
        event_id = self.make_event()
        with mock.patch.object(Event, "registration_block_reason", new_callable=mock.PropertyMock,
                               return_value="Sự kiện đã đủ số lượng đăng ký."):
            html = self.page(event_id)
        self.assertIn("Sự kiện đã đủ số lượng đăng ký.", html)
        self.assertIn('id="registerStatusCard"', html)
        self.assertNotIn('id="regSticky"', html)


class DetailInfoTest(AppTestCase):
    """_detail_info / _registration_info: khối thông tin và thông tin đăng ký (hàm thuần, không cần DB)."""

    def ev(self, **kw):
        from types import SimpleNamespace
        base = dict(ngay_bat_dau=datetime(2090, 12, 26, 7, 0), ngay_ket_thuc=datetime(2090, 12, 26, 12, 0), dia_diem="Hội trường A", co_so="Linh Xuân",
                    thoi_gian_mo_dang_ky=datetime(2090, 12, 1, 8, 0), thoi_gian_dong_dang_ky=datetime(2090, 12, 26, 7, 0),
                    so_luong_toi_da=None, manual_registration_count=None, registration_count=0)
        base.update(kw)
        return SimpleNamespace(**base)

    def test_single_day_lines(self):
        from event_checkin.controllers.register_controller import _detail_info
        info = _detail_info(self.ev())
        self.assertEqual(info, {"date": "Thứ Ba, 26/12/2090", "time": "07:00 – 12:00", "range": None, "place": "Hội trường A, Linh Xuân"})

    def test_sunday_and_same_start_end_not_repeated(self):
        from event_checkin.controllers.register_controller import _detail_info
        info = _detail_info(self.ev(ngay_bat_dau=datetime(2090, 12, 24, 9, 0), ngay_ket_thuc=datetime(2090, 12, 24, 9, 0)))
        self.assertEqual((info["date"], info["time"]), ("Chủ nhật, 24/12/2090", "09:00"))

    def test_multi_day_single_line(self):
        from event_checkin.controllers.register_controller import _detail_info
        info = _detail_info(self.ev(ngay_ket_thuc=datetime(2090, 12, 27, 17, 0)))
        self.assertEqual(info["range"], "07:00 ngày 26/12 – 17:00 ngày 27/12/2090")
        self.assertIsNone(info["date"])
        self.assertIsNone(info["time"])
        info = _detail_info(self.ev(ngay_ket_thuc=datetime(2091, 1, 2, 17, 0)))        # khác năm: ghi năm ở cả hai đầu
        self.assertEqual(info["range"], "07:00 ngày 26/12/2090 – 17:00 ngày 02/01/2091")

    def test_missing_place_is_hidden(self):
        from event_checkin.controllers.register_controller import _detail_info
        self.assertIsNone(_detail_info(self.ev(dia_diem=None, co_so=None))["place"])
        self.assertEqual(_detail_info(self.ev(dia_diem="  ", co_so="Sài Gòn"))["place"], "Sài Gòn")
        self.assertEqual(_detail_info(self.ev(co_so=None))["place"], "Hội trường A")

    def test_registration_info(self):
        from event_checkin.controllers import register_controller as rc
        from unittest import mock as _mock
        with _mock.patch.object(rc, "now_vn_naive", return_value=datetime(2090, 12, 10, 8, 0)):
            limited = rc._registration_info(self.ev(so_luong_toi_da=200, registration_count=165))
            self.assertEqual(limited["deadline"], "Hạn đăng ký: 07:00, Thứ Ba 26/12/2090")
            self.assertEqual(limited["slots"], "Còn 35/200 chỗ")
            self.assertIsNone(limited["opens"])
            self.assertEqual(rc._registration_info(self.ev(registration_count=12))["slots"], "Đã có 12 người đăng ký")
            self.assertIsNone(rc._registration_info(self.ev(registration_count=0))["slots"])          # 0 người: ẩn dòng
            self.assertEqual(rc._registration_info(self.ev(so_luong_toi_da=10, registration_count=14))["slots"], "Còn 0/10 chỗ")
            before = rc._registration_info(self.ev(thoi_gian_mo_dang_ky=datetime(2090, 12, 15, 8, 0)))
            self.assertEqual(before["opens"], "Mở đăng ký lúc 08:00, Thứ Sáu 15/12/2090")
            self.assertIsNone(before["deadline"])                                                        # chưa mở: không hiện hạn

    def test_manual_count_keeps_old_wording(self):
        from event_checkin.controllers import register_controller as rc
        self.assertEqual(rc._registration_info(self.ev(manual_registration_count=1200, registration_count=1200))["slots"], "Số người đăng ký: 1200")


class CsrfDefaultTest(AppTestCase):
    def test_csrf_default_on_in_config_and_only_test_harness_turns_it_off(self):
        from config import Config
        self.assertTrue(Config.CSRF_ENABLED)                  # mặc định của app thật
        self.assertNotIn("CSRF_ENABLED", __import__("os").environ)   # không có biến môi trường nào tắt được
        src = (ROOT / "event_checkin" / "utils" / "csrf.py").read_text(encoding="utf-8")
        self.assertIn('config.get("CSRF_ENABLED", True)', src)    # thiếu cấu hình vẫn BẬT
        # Chỉ tests/base.py được gán False
        offenders = [str(p.relative_to(ROOT)) for p in ROOT.rglob("*.py")
                     if ".venv" not in p.parts and "ui-ux-pro-max-skill-main" not in p.parts and p != Path(__file__).resolve()
                     and "CSRF_ENABLED" in p.read_text(encoding="utf-8", errors="ignore")
                     and "False" in "".join(l for l in p.read_text(encoding="utf-8", errors="ignore").splitlines() if "CSRF_ENABLED" in l)]
        self.assertEqual(offenders, [str(Path("tests") / "base.py")])


class MigrationTest(AppTestCase):
    def test_m011_check_and_idempotent(self):
        from event_checkin.migrations import m011_noi_dung_su_kien as m011
        with app.app_context():
            self.assertEqual(m011.problems(), [])
            self.assertEqual(m011.migrate(dry_run=True), [])
            self.assertEqual(m011.migrate(), [])            # bảng đã có (app tự tạo): chạy lại không làm gì
            inspector = inspect(db.engine)
            for name in m011.INDEXED:
                matching = [i for i in inspector.get_indexes(name) if list(i["column_names"]) == ["event_id", "thu_tu"]]
                self.assertEqual(len(matching), 1, name)     # đúng 1 chỉ mục (event_id, thu_tu), không trùng
                self.assertEqual(len(inspector.get_indexes(name)), 1, name)

    def test_m011_cli_check_and_dry_run(self):
        from event_checkin.migrations import m011_noi_dung_su_kien as m011
        self.assertEqual(m011.main(["--check"], app=app), 0)
        self.assertEqual(m011.main(["--dry-run"], app=app), 0)
        self.assertEqual(m011.main([], app=app), 0)       # chạy lại khi bảng đã có: an toàn
