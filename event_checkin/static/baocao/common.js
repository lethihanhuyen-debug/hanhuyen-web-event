/* Hàm dùng chung của module Báo cáo thống kê. Không dùng localStorage (số liệu nằm trong database). */
window.BC = (function () {
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const nf = (n, d = 0) => Number(n).toLocaleString('vi-VN', { minimumFractionDigits: d, maximumFractionDigits: d });
  /* Mọi chữ do người dùng nhập phải qua esc() trước khi đưa vào innerHTML / thuộc tính HTML */
  const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const NS = 'http://www.w3.org/2000/svg';
  function svgEl(tag, attrs, parent) { const e = document.createElementNS(NS, tag); for (const k in attrs) e.setAttribute(k, attrs[k]); if (parent) parent.appendChild(e); return e; }
  const tt = document.getElementById('bc-tt');
  function tip(el, html) {          // html đã được escape ở nơi gọi
    if (!tt) return;
    el.addEventListener('mousemove', e => { tt.innerHTML = html; tt.style.opacity = 1; tt.style.left = Math.min(e.clientX + 14, innerWidth - 290) + 'px'; tt.style.top = (e.clientY + 14) + 'px'; });
    el.addEventListener('mouseleave', () => { tt.style.opacity = 0; });
  }
  /* Quy ước năm báo cáo N: 01/10/N – 30/9/N+1; luôn ghi khoảng ngày cạnh năm */
  const period = y => `01/10/${y} – 30/9/${+y + 1}`;
  const yearLabel = y => `Năm ${y} (${period(y)})`;
  const fmtDate = iso => iso.split('-').reverse().map(Number).join('/');
  const pad = n => String(n).padStart(2, '0');
  const ymd = d => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
  const dmy = iso => { const [y, m, d] = iso.split('-'); return `${d}/${m}/${y}`; };
  function currentReportYear() { const d = new Date(); return d.getMonth() >= 9 ? d.getFullYear() : d.getFullYear() - 1; }

  async function api(url, options) {
    const opts = Object.assign({ credentials: 'same-origin', headers: {} }, options || {});
    if (opts.body && typeof opts.body !== 'string') { opts.body = JSON.stringify(opts.body); opts.headers['Content-Type'] = 'application/json'; }
    let res;
    try { res = await fetch(url, opts); } catch (e) { return { ok: false, status: 0, json: { message: 'Không kết nối được máy chủ. Hãy kiểm tra mạng rồi thử lại.' } }; }
    let json = {};
    try { json = await res.json(); } catch (e) { /* trang lỗi không phải JSON */ }
    if (res.status === 401) location.href = '/admin/login?next=' + encodeURIComponent(location.pathname);
    return { ok: res.ok, status: res.status, json };
  }
  function csvCell(c) {              // chặn công thức Excel: ô bắt đầu bằng = + - @ được thêm dấu '
    let s = String(c == null ? '' : c);
    if (/^[=+\-@\t\r]/.test(s)) s = "'" + s;
    return '"' + s.replace(/"/g, '""') + '"';
  }
  function downloadCsv(name, rows) {
    const csv = '﻿' + rows.map(r => r.map(csvCell).join(',')).join('\r\n');
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([csv], { type: 'text/csv;charset=utf-8' }));
    a.download = name; a.click();
  }
  /* Nhãn hai loại số liệu sự kiện: năm ≤ 2025 nhập tay (đã báo cáo), từ 2026 tự động từ hệ thống */
  const EV = {
    auto: { events: 'Số sự kiện', attend: 'Lượt đăng ký tham dự', src: 'Tự động từ hệ thống sự kiện', cls: 'auto' },
    nhap_tay: { events: 'Sự kiện / chuỗi hoạt động', attend: 'Lượt tham gia sự kiện', src: 'Số liệu đã báo cáo', cls: 'manual' }
  };
  const evKind = D => EV[D.nguon_su_kien] || EV.nhap_tay;
  return { $, $$, nf, esc, svgEl, tip, period, yearLabel, fmtDate, pad, ymd, dmy, currentReportYear, api, csvCell, downloadCsv, EV, evKind };
})();
