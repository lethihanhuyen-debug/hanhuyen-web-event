/* Widget "Sự kiện gần nhất" của CILM. Nhúng:
 *   <div data-cilm-events data-limit="4"></div>
 *   <script src="https://TEN-MIEN-EVENT/api/public/events/widget.js" async></script>
 * Địa chỉ API lấy từ chính src của script này (không ghi cứng tên miền). Giao diện nằm trong Shadow DOM nên CSS
 * không ảnh hưởng hai chiều với trang chủ quản. Dữ liệu chỉ đưa vào bằng textContent (không chèn HTML thô). */
(function () {
  "use strict";

  var script = document.currentScript;
  if (!script) {
    var all = document.getElementsByTagName("script");
    for (var i = all.length - 1; i >= 0; i--) {
      if (/\/api\/public\/events\/widget\.js/.test(all[i].src || "")) { script = all[i]; break; }
    }
  }
  if (!script || !script.src) return;
  // widget.js nằm tại /api/public/events/widget.js -> API là /api/public/events (cùng tên miền với script)
  var apiUrl = script.src.split("?")[0].replace(/\/widget\.js$/, "");

  var STYLE = [
    ":host{display:block}",
    // .wrap đặt lại MỌI thuộc tính kế thừa (all:initial) rồi khai báo lại: font/chữ HOA/màu của trang chủ quản, kể cả
    // quy tắc !important trên div/a/h3, không lọt vào được bên trong
    ".wrap{all:initial;display:block;font-family:Arial,Helvetica,sans-serif;font-size:14px;line-height:1.4;color:#1f2d3d;",
    "text-transform:none;letter-spacing:normal;font-style:normal;font-weight:normal;text-align:left;direction:ltr}",
    "*{box-sizing:border-box}",
    ".grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:12px}",
    ".card{display:flex;flex-direction:column;background:#fff;border:1px solid #d7e3f4;border-radius:4px;",
    "color:inherit;text-decoration:none;overflow:hidden}",
    ".card:hover,.card:focus{border-color:#1f6feb;outline:none}",
    ".img{width:100%;aspect-ratio:16/9;object-fit:cover;background:#eef3fb;display:block}",
    ".body{padding:10px 12px;display:flex;flex-direction:column;gap:6px}",
    ".badge{align-self:flex-start;font-size:12px;font-weight:bold;color:#fff;background:#1f6feb;padding:2px 8px;border-radius:2px}",
    ".badge.ongoing{background:#1a8a4a}.badge.ended{background:#6b7a90}",
    ".title{font-size:15px;font-weight:bold;line-height:1.35;margin:0;color:#14305a;font-family:inherit;text-transform:none}",
    ".meta{font-size:13px;line-height:1.4;color:#44556b}",
    ".msg{padding:16px;border:1px solid #d7e3f4;background:#fff;color:#44556b;font-size:14px;text-align:center}",
    ".msg.err{color:#b3261e}"
  ].join("");

  var STATUS = { upcoming: "Sắp diễn ra", ongoing: "Đang diễn ra", ended: "Đã kết thúc" };

  // ISO "2026-12-24T09:00:00+07:00" đã là giờ Việt Nam -> tách chữ, không phụ thuộc múi giờ máy khách
  function parts(iso) {
    var m = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})/.exec(iso || "");
    return m ? { d: m[3] + "/" + m[2] + "/" + m[1], t: m[4] + ":" + m[5] } : null;
  }
  function when(start, end) {
    var s = parts(start), e = parts(end);
    if (!s) return "";
    if (!e) return s.t + " " + s.d;
    if (s.d === e.d) return s.t + " – " + e.t + " " + s.d;
    return s.t + " " + s.d + " – " + e.t + " " + e.d;
  }
  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = text;
    return n;
  }
  function safeHttp(url) { return typeof url === "string" && /^https?:\/\//i.test(url) ? url : null; }

  function card(ev) {
    var href = safeHttp(ev.url);
    var a = el("a", "card");
    if (href) { a.href = href; a.target = "_blank"; a.rel = "noopener"; }
    var img = safeHttp(ev.image);
    if (img) {
      var pic = el("img", "img");
      pic.src = img; pic.alt = ""; pic.loading = "lazy";
      a.appendChild(pic);
    }
    var body = el("div", "body");
    body.appendChild(el("span", "badge " + (STATUS[ev.status] ? ev.status : ""), STATUS[ev.status] || ""));
    body.appendChild(el("h3", "title", ev.title || ""));
    var time = when(ev.start, ev.end);
    if (time) body.appendChild(el("div", "meta", time));
    if (ev.location) body.appendChild(el("div", "meta", ev.location));
    a.appendChild(body);
    return a;
  }

  function mount(host) {
    if (host.getAttribute("data-cilm-ready")) return;
    host.setAttribute("data-cilm-ready", "1");
    var limit = host.getAttribute("data-limit");
    if (limit == null && host.hasAttribute("data-from-url")) limit = new URLSearchParams(location.search).get("limit");
    var root = host.attachShadow ? host.attachShadow({ mode: "open" }) : host;
    var style = document.createElement("style");
    style.textContent = STYLE;
    root.appendChild(style);
    var box = el("div", "wrap");
    root.appendChild(box);
    function say(text, cls) { box.textContent = ""; box.appendChild(el("div", "msg " + (cls || ""), text)); }

    say("Đang tải sự kiện…");
    var url = apiUrl + (limit ? "?limit=" + encodeURIComponent(limit) : "");
    fetch(url, { credentials: "omit" })
      .then(function (r) { if (!r.ok) throw new Error("http " + r.status); return r.json(); })
      .then(function (data) {
        var list = (data && data.events) || [];
        if (!list.length) return say("Hiện chưa có sự kiện nào.");
        var grid = el("div", "grid");
        list.forEach(function (ev) { grid.appendChild(card(ev)); });
        box.textContent = "";
        box.appendChild(grid);
      })
      .catch(function () { say("Không tải được sự kiện. Vui lòng thử lại sau.", "err"); });
  }

  function run() {
    var hosts = document.querySelectorAll("[data-cilm-events]");
    for (var i = 0; i < hosts.length; i++) mount(hosts[i]);
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", run); else run();
})();
