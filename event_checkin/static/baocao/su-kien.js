/* Khối "Thống kê sự kiện và lượt đăng ký" trong trang báo cáo: bộ lọc kỳ, 2 ô số, biểu đồ theo tháng, bảng từng sự kiện,
   xuất Excel. Số liệu từ GET /api/bao-cao-thong-ke/su-kien (đếm trực tiếp từ hệ thống sự kiện, không có thông tin cá nhân). */
(function () {
  const { $, nf, esc, svgEl, tip, period, ymd, dmy, pad, currentReportYear, api } = BC;
  const root = $('#ev-panel');
  if (!root) return;
  const FIRST_YEAR = 2024;
  let seq = 0;

  const modeSel = $('#evf-mode');
  const fields = { bc: $('#evf-bc'), dl: $('#evf-dl'), quy: $('#evf-quy'), thang: $('#evf-thang'), tuy: $('#evf-tuy') };
  const reportYear = currentReportYear(), calYear = new Date().getFullYear();
  const yearOptions = (from, to, sel) => { let h = ''; for (let y = to; y >= from; y--) h += `<option value="${y}"${y === sel ? ' selected' : ''}>${y}</option>`; return h; };
  $('#evf-bc-year').innerHTML = [...Array(reportYear + 1 - FIRST_YEAR + 1).keys()].map(i => reportYear + 1 - i).map(y => `<option value="${y}"${y === reportYear ? ' selected' : ''}>${y} (${period(y)})</option>`).join('');
  ['#evf-dl-year', '#evf-quy-year', '#evf-thang-year'].forEach(s => { $(s).innerHTML = yearOptions(FIRST_YEAR, calYear + 1, calYear); });
  $('#evf-quy-q').value = String(Math.floor(new Date().getMonth() / 3) + 1);
  $('#evf-thang-m').value = String(new Date().getMonth() + 1);
  $('#evf-from').value = `${calYear}-01-01`; $('#evf-to').value = ymd(new Date());

  function currentRange() {
    const m = modeSel.value, v = id => +$(id).value;
    if (m === 'bc') { const y = v('#evf-bc-year'); return { from: `${y}-10-01`, to: `${y + 1}-09-30`, label: `Năm báo cáo ${y}` }; }
    if (m === 'dl') { const y = v('#evf-dl-year'); return { from: `${y}-01-01`, to: `${y}-12-31`, label: `Năm dương lịch ${y}` }; }
    if (m === 'quy') {
      const y = v('#evf-quy-year'), q = v('#evf-quy-q'), m1 = (q - 1) * 3 + 1, m3 = m1 + 2;
      return { from: `${y}-${pad(m1)}-01`, to: `${y}-${pad(m3)}-${pad(new Date(y, m3, 0).getDate())}`, label: `Quý ${q}/${y} (năm dương lịch)` };
    }
    if (m === 'thang') {
      const y = v('#evf-thang-year'), mo = v('#evf-thang-m');
      return { from: `${y}-${pad(mo)}-01`, to: `${y}-${pad(mo)}-${pad(new Date(y, mo, 0).getDate())}`, label: `Tháng ${mo}/${y}` };
    }
    return { from: $('#evf-from').value, to: $('#evf-to').value, label: 'Khoảng ngày tùy chọn' };
  }

  function barChart(host, items, colorVar, unit) {
    host.innerHTML = '';
    const n = items.length, mx = Math.max(...items.map(i => i.value), 1);
    const pitch = Math.max(44, Math.min(70, 900 / Math.max(n, 1))), W = Math.max(440, n * pitch + 50), H = 250, top = 30, bot = 56, ph = H - top - bot, bw = Math.min(46, pitch * .62);
    const svg = svgEl('svg', { viewBox: `0 0 ${W} ${H}`, role: 'img', 'aria-label': `Biểu đồ cột ${unit} theo tháng` }, host);
    [0, .5, 1].forEach(t => svgEl('line', { x1: 24, x2: W - 10, y1: top + ph * (1 - t), y2: top + ph * (1 - t), stroke: 'var(--bc-line)' }, svg));
    svgEl('line', { x1: 24, x2: W - 10, y1: top + ph, y2: top + ph, stroke: 'var(--bc-primary)', 'stroke-width': 1.2 }, svg);
    items.forEach((it, i) => {
      const cx = 30 + pitch * (i + .5), bh = it.value ? Math.max(3, it.value / mx * ph) : 0, y = top + ph - bh;
      const r = svgEl('rect', { x: cx - bw / 2, y, width: bw, height: bh, rx: 3, fill: colorVar, 'fill-opacity': .85 }, svg);
      tip(r, `<b>${esc(it.label)}</b><br>${nf(it.value)} ${esc(unit)}`);
      const t = svgEl('text', { x: cx, y: y - 7, 'text-anchor': 'middle', 'font-size': 15, 'font-weight': 700, fill: 'var(--bc-ink)' }, svg); t.textContent = nf(it.value);
      const l = svgEl('text', { x: cx, y: top + ph + 20, 'text-anchor': 'middle', 'font-size': 14, 'font-weight': 700, fill: 'var(--bc-ink)' }, svg); l.textContent = it.short;
      const l2 = svgEl('text', { x: cx, y: top + ph + 38, 'text-anchor': 'middle', 'font-size': 12.5, fill: 'var(--bc-muted)' }, svg); l2.textContent = it.year;
    });
  }

  async function load() {
    const range = currentRange(), my = ++seq;
    $('#ev-range').innerHTML = `${esc(range.label)}<small>Đang lọc theo ngày bắt đầu sự kiện: <b>${range.from && range.to ? esc(dmy(range.from)) + ' – ' + esc(dmy(range.to)) : '(chưa chọn đủ ngày)'}</b></small>`;
    const err = $('#ev-err');
    err.hidden = true;
    $('#ev-excel').setAttribute('aria-disabled', 'true');
    if (!range.from || !range.to) { err.hidden = false; err.textContent = 'Hãy chọn đủ ngày bắt đầu và ngày kết thúc.'; return; }
    const res = await api(`/api/bao-cao-thong-ke/su-kien?from=${encodeURIComponent(range.from)}&to=${encodeURIComponent(range.to)}`);
    if (my !== seq) return;                       // đã có lần lọc mới hơn
    if (!res.ok) { err.hidden = false; err.textContent = res.json.message || 'Không tải được số liệu sự kiện.'; return; }
    const d = res.json;
    $('#ev-range').innerHTML += `<small>Số liệu tính đến: <b>${esc(d.tinh_den)}</b> (giờ Việt Nam) · chỉ tính sự kiện đã bắt đầu</small>`;
    $('#ev-total-events').textContent = nf(d.total_events);
    $('#ev-total-regs').textContent = nf(d.total_registrations);
    const excel = $('#ev-excel');
    excel.href = `/api/bao-cao-thong-ke/su-kien/xuat-excel?from=${d.from}&to=${d.to}`;
    excel.removeAttribute('aria-disabled');
    const items = d.months.map(m => ({ label: m.label, short: 'T' + +m.month.slice(5), year: m.month.slice(0, 4), events: m.events, regs: m.registrations }));
    barChart($('#ev-chart-events'), items.map(i => ({ ...i, value: i.events })), 'var(--bc-s1)', 'sự kiện');
    barChart($('#ev-chart-regs'), items.map(i => ({ ...i, value: i.regs })), 'var(--bc-s2)', 'lượt đăng ký');
    const body = d.events.length
      ? d.events.map((e, i) => `<tr><td class="num">${i + 1}</td><td>${esc(e.ten_su_kien)}</td><td>${esc(e.ngay_bat_dau.slice(8, 10) + '/' + e.ngay_bat_dau.slice(5, 7) + '/' + e.ngay_bat_dau.slice(0, 4) + ' ' + e.ngay_bat_dau.slice(11))}</td><td class="num">${nf(e.luot_dang_ky)}</td></tr>`).join('')
      : '<tr><td colspan="4">Không có sự kiện nào bắt đầu trong khoảng ngày này.</td></tr>';
    $('#ev-table').innerHTML = `<tr><th class="num">STT</th><th>Tên sự kiện</th><th>Ngày diễn ra (bắt đầu)</th><th class="num">Lượt đăng ký</th></tr>${body}`;
  }

  function showFields() { Object.entries(fields).forEach(([k, el]) => { el.hidden = k !== modeSel.value; }); }
  root.addEventListener('change', e => { if (e.target === modeSel) showFields(); if (e.target.closest('.ev-filter')) load(); });
  $('#ev-excel').addEventListener('click', e => { if (e.currentTarget.getAttribute('aria-disabled') === 'true') e.preventDefault(); });
  showFields(); load();
})();
