/* Trang so sánh các năm báo cáo. Số liệu từ API. Hai loại số liệu sự kiện (đã báo cáo / tự động) là CHỈ TIÊU RIÊNG:
   không bao giờ tính phần trăm tăng giảm giữa hai loại. */
(function () {
  const { $, $$, nf, esc, svgEl, tip, period, api, downloadCsv } = BC;
  let REPORTS = {};
  const sumV = a => a.reduce((s, v) => s + (+v.value || 0), 0), vk = k => D => D.visits.find(v => v.key === k).value;
  const manual = D => !D.tu_dong, auto = D => !!D.tu_dong;
  const MET = [
    { id: 'tit_new', g: 0, l: 'Tài liệu truyền thống bổ sung', u: 'nhan đề', f: D => D.titles[0].value },
    { id: 'tit_el', g: 0, l: 'Tài liệu điện tử bổ sung', u: 'nhan đề', f: D => D.ebooks.books + D.ebooks.journals },
    { id: 'tit_add', g: 0, l: 'Tổng nhan đề bổ sung', u: 'nhan đề', hl: 1, f: D => D.titles[0].value + D.ebooks.books + D.ebooks.journals },
    { id: 'ebooks', g: 0, l: 'Sách điện tử', u: 'sách', f: D => D.ebooks.books },
    { id: 'journals', g: 0, l: 'Tạp chí điện tử', u: 'tạp chí', f: D => D.ebooks.journals },
    { id: 'tit_dl', g: 0, l: 'Tải tài liệu', u: 'nhan đề', f: D => D.titles[2].value },
    { id: 'tit_dig', g: 0, l: 'Số hóa', u: 'nhan đề', f: D => D.titles[3].value },
    { id: 'tit_p1', g: 0, l: 'Xử lý tài liệu truyền thống', u: 'nhan đề', f: D => D.titles[4].value },
    { id: 'tit_p2', g: 0, l: 'Xử lý tài liệu điện tử', u: 'nhan đề', f: D => D.titles[5].value },
    { id: 'pg_p', g: 0, l: 'Xử lý tài liệu điện tử', u: 'trang', f: D => D.pages[0].value },
    { id: 'pg_dl', g: 0, l: 'Tải tài liệu', u: 'trang', f: D => D.pages[1].value },
    { id: 'pg_dig', g: 0, l: 'Số hóa', u: 'trang', f: D => D.pages[2].value },
    { id: 'cp_a', g: 0, l: 'Bổ sung tài liệu truyền thống', u: 'bản', f: D => D.copies.acquired },
    { id: 'cp_p', g: 0, l: 'Xử lý tài liệu truyền thống', u: 'bản', f: D => D.copies.processed },
    { id: 'inv', g: 0, l: 'Tài liệu/hiện vật kiểm kê', u: 'tài liệu/hiện vật', hl: 1, f: D => D.inventory },
    { id: 'pres', g: 0, l: 'Tăng cường bảo quản', u: 'tài liệu/hiện vật', f: D => D.preserved },
    { id: 'art', g: 0, l: 'Hiện vật sưu tầm mới', u: 'hiện vật', f: D => D.artifacts },
    { id: 'lib', g: 0, l: 'Thư viện/trường ĐH hợp tác', u: 'đơn vị', f: D => D.partnerLibs },
    { id: 'dep', g: 0, l: 'Khoa/Viện bàn giao tài liệu', u: 'đơn vị', f: D => D.deptsHandover },
    { id: 'tot', g: 1, l: 'Tổng lượt phục vụ', u: 'lượt', hl: 1, f: D => sumV(D.visits) },
    { id: 'v_direct', g: 1, l: 'Lượt trực tiếp', u: 'lượt', f: vk('direct') },
    { id: 'v_online', g: 1, l: 'Lượt trực tuyến', u: 'lượt', f: vk('online') },
    { id: 'v_museum', g: 1, l: 'Lượt tham quan bảo tàng', u: 'lượt', f: vk('museum') },
    { id: 'v_ebook', g: 1, l: 'Lượt truy cập tài liệu điện tử', u: 'lượt', f: vk('ebook') },
    { id: 'fulltext', g: 1, l: 'Lượt xem toàn văn', u: 'lượt', f: D => D.fulltext },
    { id: 'services', g: 1, l: 'Dịch vụ thông tin', u: 'dịch vụ', hl: 1, f: D => D.services },
    { id: 'training', g: 1, l: 'Lượt hướng dẫn sử dụng thư viện', u: 'lượt', f: D => D.trainingSessions },
    /* Hai loại số liệu sự kiện tách thành chỉ tiêu riêng: năm khác loại hiện "—" nên không có % giữa hai loại */
    { id: 'ev_old', g: 1, l: 'Sự kiện / chuỗi hoạt động (số liệu đã báo cáo)', u: 'sự kiện', hl: 1, f: D => manual(D) ? D.events : null },
    { id: 'att_old', g: 1, l: 'Lượt tham gia sự kiện (số liệu đã báo cáo)', u: 'lượt', f: D => manual(D) ? D.eventAttendance : null },
    { id: 'ev_auto', g: 1, l: 'Số sự kiện (tự động từ hệ thống sự kiện)', u: 'sự kiện', hl: 1, f: D => auto(D) ? D.events : null },
    { id: 'att_auto', g: 1, l: 'Lượt đăng ký tham dự (tự động từ hệ thống sự kiện)', u: 'lượt', hl: 1, f: D => auto(D) ? D.eventAttendance : null },
    { id: 'fanpage', g: 1, l: 'Tương tác Fanpage', u: 'triệu lượt', dec: 2, f: D => D.fanpage },
    { id: 'accounts', g: 2, l: 'Tài khoản thư viện số cấp mới', u: 'tài khoản', hl: 1, f: D => D.accounts },
    { id: 'storage', g: 2, l: 'Nâng cấp dung lượng lưu trữ', u: 'TB', f: D => D.storageTB },
    { id: 'pub_c0', g: 3, l: 'Nộp lưu chiểu', u: 'bản', f: D => D.publishing[0].copies },
    { id: 'pub_c1', g: 3, l: 'Bàn giao phát hành', u: 'bản', f: D => D.publishing[1].copies },
    { id: 'pub_c2', g: 3, l: 'Phát hành', u: 'bản', hl: 1, f: D => D.publishing[2].copies },
    { id: 'pub_t0', g: 3, l: 'Nộp lưu chiểu', u: 'nhan đề', f: D => D.publishing[0].titles },
    { id: 'pub_t1', g: 3, l: 'Bàn giao phát hành', u: 'nhan đề', f: D => D.publishing[1].titles },
    { id: 'cab', g: 4, l: 'Tủ sách yêu thương đã xây dựng', u: 'tủ', hl: 1, f: D => D.bookCabinets.done },
    { id: 'cab_t', g: 4, l: 'Nhan đề trao tặng', u: 'nhan đề', f: D => D.bookCabinets.titles },
    { id: 'cab_c', g: 4, l: 'Bản trao tặng', u: 'bản', f: D => D.bookCabinets.copies },
    { id: 'cab_v', g: 4, l: 'Giá trị trao tặng', u: 'triệu đồng', f: D => D.bookCabinets.valueMillion }
  ];
  const mval = (D, m) => { try { const v = m.f(D); return (typeof v === 'number' && isFinite(v)) ? v : null; } catch (e) { return null; } };
  /* không chia cho 0: năm trước bằng 0 hoặc thiếu số liệu thì không tính % */
  const dlt = (a, b) => (a == null || b == null || a === 0) ? null : (b - a) / a * 100;
  const fdl = p => p == null ? '—' : (p > 0 ? '+' : p < 0 ? '−' : '') + nf(Math.abs(p), 1) + '%';
  const dcl = p => p == null || Math.abs(p) < .05 ? 'flat' : p > 0 ? 'up' : 'down';
  const fv = (v, m) => v == null ? '—' : nf(v, m.dec || 0);
  const years = () => Object.keys(REPORTS).sort((a, b) => a - b);

  function miniBars(vals, w = 240, h = 46) {
    const mx = Math.max(...vals.map(v => v || 0), 1), n = vals.length, gap = 6, bw = Math.min(34, (w - gap * (n - 1)) / n), tw = n * bw + (n - 1) * gap;
    return `<svg viewBox="0 0 ${Math.max(tw, w)} ${h}" preserveAspectRatio="xMinYMax meet" aria-hidden="true">${vals.map((v, i) => {
      const bh = v == null ? 0 : Math.max(2, v / mx * (h - 4));
      return `<rect x="${i * (bw + gap)}" y="${h - bh}" width="${bw}" height="${bh}" rx="2" fill="${i === n - 1 ? 'var(--bc-s2)' : 'var(--bc-s3)'}"/>`;
    }).join('')}</svg>`;
  }
  function cmpChart(ys, m) {
    const host = $('#cmp-chart'); host.innerHTML = '';
    const vals = ys.map(y => mval(REPORTS[y], m)), mx = Math.max(...vals.map(v => v || 0), 1);
    const n = ys.length, pitch = Math.max(120, Math.min(170, 900 / n)), W = Math.max(640, n * pitch + 60), H = 380, top = 56, bot = 98, ph = H - top - bot, bw = Math.min(84, pitch * .62);
    const svg = svgEl('svg', { viewBox: `0 0 ${W} ${H}`, role: 'img', 'aria-label': `Biểu đồ cột ${m.l} theo năm báo cáo` }, host);
    [0, .5, 1].forEach(t => svgEl('line', { x1: 30, x2: W - 20, y1: top + ph * (1 - t), y2: top + ph * (1 - t), stroke: 'var(--bc-line)' }, svg));
    svgEl('line', { x1: 30, x2: W - 20, y1: top + ph, y2: top + ph, stroke: 'var(--bc-primary)', 'stroke-width': 1.4 }, svg);
    ys.forEach((y, i) => {
      const cx = 40 + pitch * (i + .5) - 10, v = vals[i], last = i === n - 1, bh = v == null ? 0 : Math.max(3, v / mx * ph), x = cx - bw / 2, yy = top + ph - bh;
      const r = svgEl('rect', { x, y: yy, width: bw, height: bh, rx: 4, fill: last ? 'var(--bc-s2)' : 'var(--bc-s3)', stroke: last ? 'var(--bc-s2)' : 'var(--bc-primary)', 'stroke-width': 1.2 }, svg);
      tip(r, `<b>Năm ${y}</b> (${period(y)})<br>${esc(m.l)}: <b>${fv(v, m)}</b> ${esc(m.u)}`);
      const t = svgEl('text', { x: cx, y: v == null ? top + ph - 8 : yy - 10, 'text-anchor': 'middle', 'font-size': 15, 'font-weight': 700, fill: 'var(--bc-ink)' }, svg); t.textContent = fv(v, m);
      const yl = svgEl('text', { x: cx, y: top + ph + 24, 'text-anchor': 'middle', 'font-size': 15, 'font-weight': 700, fill: 'var(--bc-ink)' }, svg); yl.textContent = y;
      const pl = svgEl('text', { x: cx, y: top + ph + 40, 'text-anchor': 'middle', 'font-size': 10.5, fill: 'var(--bc-muted)' }, svg); pl.textContent = period(y);
      if (i > 0) {
        const p = dlt(vals[i - 1], v), c = dcl(p);
        const dt = svgEl('text', { x: cx, y: top + ph + 62, 'text-anchor': 'middle', 'font-size': 13, 'font-weight': 700, fill: c === 'up' ? 'var(--color-success)' : c === 'down' ? 'var(--color-danger)' : 'var(--bc-muted)' }, svg); dt.textContent = fdl(p);
        const s2 = svgEl('text', { x: cx, y: top + ph + 78, 'text-anchor': 'middle', 'font-size': 11.5, fill: 'var(--bc-muted)' }, svg); s2.textContent = 'so với năm trước';
      }
    });
    $('#cmp-unit').textContent = 'đơn vị: ' + m.u;
  }
  function cmpStack(ys) {
    const col = { ebook: 'var(--bc-s1)', direct: 'var(--bc-s2)', online: 'var(--bc-s3)', museum: 'var(--bc-s4)' }, nm = { ebook: 'Tài liệu điện tử', direct: 'Trực tiếp', online: 'Trực tuyến', museum: 'Tham quan' };
    $('#cmp-stack').innerHTML = ys.map(y => {
      const D = REPORTS[y], t = sumV(D.visits);
      const segs = ['ebook', 'direct', 'online', 'museum'].map(k => {
        const v = D.visits.find(x => x.key === k), p = t ? v.value / t * 100 : 0;
        return `<i style="width:${p}%;background:color-mix(in srgb,${col[k]} 55%,transparent);border-color:${col[k]}" title="${nm[k]}: ${nf(v.value)} lượt (${nf(p, 1)}%)">${p >= 7 ? nf(p, 1) + '%' : ''}</i>`;
      }).join('');
      return `<div class="sk"><span class="yl">${esc(y)}<small>${period(y)}</small></span><div class="bar2">${segs}</div><span class="tt2">${nf(t)} lượt</span></div>`;
    }).join('');
    $('#cmp-stack-lg').innerHTML = Object.keys(nm).map(k => `<span><i style="border-color:${col[k]};background:color-mix(in srgb,${col[k]} 55%,transparent)"></i>${nm[k]}</span>`).join('');
  }
  function tableRows(ys, T) {
    const rows = []; let g = -1;
    MET.forEach(m => {
      const vs = ys.map(y => mval(REPORTS[y], m));
      if (vs.every(v => v == null)) return;
      if (m.g !== g) { g = m.g; rows.push({ grp: `Nhiệm vụ ${T[g].id} · ${T[g].short}` }); }
      const n = vs.length; rows.push({ m, vs, dPrev: n > 1 ? dlt(vs[n - 2], vs[n - 1]) : null, dFirst: n > 1 ? dlt(vs[0], vs[n - 1]) : null });
    });
    return rows;
  }
  function cmpTable(ys, T) {
    const rows = tableRows(ys, T), n = ys.length;
    let h = `<tr><th>Chỉ tiêu</th>${ys.map(y => `<th class="num">${esc(y)}<small>${period(y)}</small></th>`).join('')}<th class="num">So với năm trước</th>${n > 2 ? '<th class="num">So với năm đầu kỳ</th>' : ''}</tr>`;
    rows.forEach(r => {
      if (r.grp) { h += `<tr class="grp"><td colspan="${n + (n > 2 ? 3 : 2)}">${esc(r.grp)}</td></tr>`; return; }
      h += `<tr><td>${esc(r.m.l)} <span style="color:var(--bc-muted);font-weight:400">(${esc(r.m.u)})</span></td>${r.vs.map(v => `<td class="num">${fv(v, r.m)}</td>`).join('')}<td class="num ${dcl(r.dPrev)}">${fdl(r.dPrev)}</td>${n > 2 ? `<td class="num ${dcl(r.dFirst)}">${fdl(r.dFirst)}</td>` : ''}</tr>`;
    });
    $('#cmp-table').innerHTML = h;
    $('#cmp-tsub').textContent = `Số liệu ${n} năm báo cáo, từ ${ys[0]} (${period(ys[0])}) đến ${ys[n - 1]} (${period(ys[n - 1])}). Dấu "—" nghĩa là năm đó chưa có số liệu hoặc không áp dụng (không tính % khi năm so sánh bằng 0, thiếu số, hoặc khác loại số liệu).`;
    $('#cmp-csv').onclick = () => {
      const head = ['Nhóm', 'Chỉ tiêu', 'Đơn vị', ...ys.map(y => `Năm ${y} (${period(y)})`), 'So với năm trước (%)', 'So với năm đầu kỳ (%)']; let gname = '';
      const out = [head]; rows.forEach(r => { if (r.grp) { gname = r.grp; return; } out.push([gname, r.m.l, r.m.u, ...r.vs.map(v => v == null ? '' : v), r.dPrev == null ? '' : r.dPrev.toFixed(1), r.dFirst == null ? '' : r.dFirst.toFixed(1)]); });
      downloadCsv('so-sanh-cac-nam-bao-cao.csv', out);
    };
  }

  function compare() {
    const all = years();
    const T = REPORTS[all[all.length - 1]].tasks;
    if (all.length < 2) {
      $('#pick').hidden = true; $('#cmp-results').hidden = true; $('#cmp-empty').hidden = false;
      $('#cmp-empty').innerHTML = `<div class="bc-empty" style="border-style:solid"><b>Chưa đủ dữ liệu để so sánh</b><span>Hiện mới có ${all.length} năm báo cáo (${all.join(', ')}). Cần số liệu của ít nhất 2 năm.</span><span>Người có quyền nhập số liệu vào trang <b>Nhập số liệu</b>, chọn <b>Bảng nhiều năm</b> để thêm các năm cũ (ví dụ 2023, 2024).</span></div>`;
      return;
    }
    const sel = new Set(all), picks = $('#yrs'), mt = $('#cmp-metric');
    picks.innerHTML = all.map(y => `<label class="yc"><input type="checkbox" value="${esc(y)}" checked><span>${esc(y)}<small>${period(y)}</small></span></label>`).join('')
      + '<button type="button" id="yr-all">Chọn tất cả</button><button type="button" id="yr-last2">Chỉ 2 năm gần nhất</button>';
    mt.innerHTML = T.map((tk, gi) => `<optgroup label="${esc(`Nhiệm vụ ${tk.id} · ${tk.short}`)}">${MET.filter(m => m.g === gi).map(m => `<option value="${m.id}">${esc(m.l)} (${esc(m.u)})</option>`).join('')}</optgroup>`).join('');
    mt.value = 'tot';
    const sync = () => $$('input', picks).forEach(i => { i.checked = sel.has(i.value); });
    function draw() {
      const ys = all.filter(y => sel.has(y));
      $('#cmp-info').textContent = `Đã chọn ${ys.length}/${all.length} năm báo cáo`;
      const bad = ys.length < 2;
      $('#cmp-warn').hidden = !bad; $('#cmp-results').hidden = bad;
      if (bad) { $('#cmp-warn').textContent = 'Hãy tích chọn ít nhất 2 năm báo cáo để so sánh.'; return; }
      const prev = ys[ys.length - 2], last = ys[ys.length - 1];
      const hasAuto = ys.some(y => REPORTS[y].tu_dong), hasOld = ys.some(y => !REPORTS[y].tu_dong);
      $('#cmp-note').hidden = !(hasAuto && hasOld);
      $('#cmp-note').textContent = 'Lưu ý: "Lượt tham gia" (số liệu đã báo cáo, đến năm 2025) và "Lượt đăng ký tham dự" (tự động từ hệ thống sự kiện, từ năm 2026) là hai chỉ tiêu khác nhau; tương tự "Sự kiện / chuỗi hoạt động" và "Số sự kiện". Vì vậy không tính phần trăm tăng giảm giữa hai loại.';
      $('#cmp-cards').innerHTML = MET.filter(m => m.hl).map(m => {
        const vs = ys.map(y => mval(REPORTS[y], m));
        if (vs.every(v => v == null)) return '';
        const L = vs[vs.length - 1], p = dlt(vs[vs.length - 2], L);
        if (L == null) return '';             // chỉ tiêu không áp dụng cho năm mới nhất (vd. số liệu đã báo cáo của năm tự động)
        return `<div class="cc"><div class="k">${esc(m.l)}</div><div class="row"><div class="v">${fv(L, m)}</div><span class="chip2 ${p == null ? 'na' : dcl(p)}" title="So với ${prev}">${fdl(p)}</span></div><small>${esc(m.u)} · ${last} so với ${prev}</small>${miniBars(vs)}</div>`;
      }).join('');
      cmpChart(ys, MET.find(m => m.id === mt.value)); cmpStack(ys); cmpTable(ys, T);
    }
    picks.addEventListener('change', e => { const i = e.target; if (i.type !== 'checkbox') return; i.checked ? sel.add(i.value) : sel.delete(i.value); draw(); });
    picks.addEventListener('click', e => {
      if (e.target.id === 'yr-all') { all.forEach(y => sel.add(y)); sync(); draw(); }
      if (e.target.id === 'yr-last2') { sel.clear(); all.slice(-2).forEach(y => sel.add(y)); sync(); draw(); }
    });
    mt.onchange = draw; draw();
  }

  (async function boot() {
    const res = await api('/api/bao-cao-thong-ke/nam');
    if (!res.ok) { $('#pick').hidden = true; $('#cmp-empty').hidden = false; $('#cmp-empty').textContent = res.json.message || 'Không tải được số liệu.'; return; }
    REPORTS = res.json.years;
    if (!Object.keys(REPORTS).length) { $('#pick').hidden = true; $('#cmp-empty').hidden = false; $('#cmp-empty').textContent = 'Chưa có số liệu báo cáo.'; return; }
    compare();
  })();
})();
