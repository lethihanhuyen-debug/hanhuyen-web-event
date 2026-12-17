/* Trang xem báo cáo thống kê theo năm báo cáo. Số liệu lấy từ API (database), không phải file data.js hay localStorage. */
(function () {
  const { $, $$, nf, esc, svgEl, tip, period, yearLabel, fmtDate, api, evKind, downloadCsv } = BC;
  const pct = (a, b) => (b ? nf(a / b * 100, 1) + '%' : '—');
  const reduce = matchMedia('(prefers-reduced-motion:reduce)').matches;
  let REPORTS = {};

  /* ---------- builders ---------- */
  function hbar(host, items, max) {
    host.innerHTML = ''; let lastG = null;
    items.forEach(it => {
      if (it.group && it.group !== lastG) { lastG = it.group; const g = document.createElement('div'); g.className = 'gl'; g.textContent = it.group; host.appendChild(g); }
      const l = document.createElement('div'); l.className = 'lab'; l.textContent = it.label;
      const t = document.createElement('div'); t.className = 'track';
      const w = Math.max(max ? it.value / max * 100 : 0, .4);
      const b = document.createElement('div'); b.className = 'bar ' + (it.cls || ''); b.setAttribute('role', 'img'); b.setAttribute('aria-label', it.label + ': ' + nf(it.value)); b.dataset.w = w;
      const v = document.createElement('span'); v.className = 'val' + (w > 86 ? ' in' : ''); v.textContent = nf(it.value);
      b.appendChild(v); t.appendChild(b); host.append(l, t);
      tip(t, `${esc(it.label)}<br><b>${nf(it.value)}</b>`);
    });
  }
  function growBars(root = document) {
    $$('.bar[data-w],.mb[data-w]', root).forEach(b => { b.style.width = b.dataset.w + '%'; });
    $$('.rg[data-v]', root).forEach(c => { const C = 2 * Math.PI * 38; c.style.strokeDasharray = (c.dataset.v / 100 * C) + ' ' + C; });
  }
  const stat = (n, l, focal, dec) => `<div class="stat${focal ? ' focal' : ''}"><div class="n">${nf(n, dec || 0)}</div><div class="l">${l}</div></div>`;

  /* ---------- donut ---------- */
  function donut(D) {
    const colors = { ebook: 'var(--bc-s1)', direct: 'var(--bc-s2)', online: 'var(--bc-s3)', museum: 'var(--bc-s4)' };
    const total = D.visits.reduce((s, v) => s + v.value, 0);
    const host = $('#donut'); host.innerHTML = '';
    const svg = svgEl('svg', { viewBox: '0 0 300 300', role: 'img', 'aria-label': 'Biểu đồ tròn cơ cấu lượt phục vụ' }, host);
    const R = 108, C = 2 * Math.PI * R, gap = 4; let off = 0;
    const order = [...D.visits].sort((a, b) => b.value - a.value);
    const arcs = {};
    order.forEach(v => {
      const len = total ? v.value / total * C : 0;
      const c = svgEl('circle', { cx: 150, cy: 150, r: R, fill: 'none', stroke: colors[v.key], 'stroke-width': 40, 'stroke-dasharray': `${Math.max(len - gap, 0)} ${C}`, 'stroke-dashoffset': -off, transform: 'rotate(-90 150 150)' }, svg);
      c.style.transition = 'opacity .2s'; arcs[v.key] = c; off += len;
      tip(c, `${esc(v.label)}<br><b>${nf(v.value)}</b> lượt · ${pct(v.value, total)}`);
    });
    const t1 = svgEl('text', { x: 150, y: 146, 'text-anchor': 'middle', 'font-size': 34, 'font-weight': 700, fill: 'var(--bc-ink)' }, svg); t1.textContent = nf(total);
    const t2 = svgEl('text', { x: 150, y: 170, 'text-anchor': 'middle', 'font-size': 12, 'font-weight': 600, fill: 'var(--bc-muted)', 'letter-spacing': '.1em' }, svg); t2.textContent = 'LƯỢT PHỤC VỤ';
    const ul = $('#donut-list'); ul.innerHTML = '';
    order.forEach(v => {
      const li = document.createElement('li');
      li.innerHTML = `<span class="sw" style="background:${colors[v.key]}"></span><b>${esc(v.label)}</b><span class="v">${nf(v.value)}<span class="pc">${pct(v.value, total)}</span></span>${v.note ? `<small>${esc(v.note)}</small>` : ''}`;
      li.onmouseenter = () => Object.entries(arcs).forEach(([k, c]) => c.style.opacity = k === v.key ? 1 : .25);
      li.onmouseleave = () => Object.values(arcs).forEach(c => c.style.opacity = 1);
      ul.appendChild(li);
    });
    return total;
  }

  /* ---------- tủ sách ---------- */
  function cabinets(B, D) {
    const host = $('#cab'); host.innerHTML = '';
    const planYear = D.nam + 1;
    for (let i = 0; i < B.done + B.planned; i++) {
      const plan = i >= B.done;
      host.insertAdjacentHTML('beforeend', `<svg viewBox="0 0 30 40" aria-hidden="true"><rect x="3" y="3" width="24" height="34" rx="1.5" fill="${plan ? 'none' : 'var(--bc-tint-g)'}" stroke="${plan ? 'var(--bc-muted)' : 'var(--bc-green)'}" stroke-width="1.4" ${plan ? 'stroke-dasharray="3 2.5"' : ''}/><path d="M3 14h24M3 25.500h24" stroke="${plan ? 'var(--bc-muted)' : 'var(--bc-green)'}" stroke-width="1" opacity=".7"/></svg>`);
      tip(host.lastChild, plan ? `Tủ sách kế hoạch năm ${planYear}` : `Tủ sách yêu thương #${i + 1}`);
    }
    $('#cab-stats').innerHTML = stat(B.done, 'tủ sách đã xây dựng', true) + stat(B.titles, 'nhan đề') + stat(B.copies, 'bản tài liệu') + stat(B.valueMillion, 'triệu đồng giá trị (~)') + stat(B.planned, `tủ sách kế hoạch năm ${planYear}`);
  }

  /* ---------- gantt ---------- */
  function gantt(D) {
    const P = D.plan, host = $('#gantt'); host.innerHTML = '';
    const X0 = 270, X1 = 980, W = X1 - X0, top = 68, rowH = 60, H = top + D.tasks.length * rowH + 40;
    const s = new Date(P.start), e = new Date(P.end); const span = e - s + 864e5;
    const xd = d => X0 + (new Date(d) - s) / span * W;
    const planLabel = `Năm ${D.nam + 1} (${fmtDate(P.start)} – ${fmtDate(P.end)})`;
    const svg = svgEl('svg', { viewBox: `0 0 1000 ${H}`, role: 'img', 'aria-label': 'Biểu đồ Gantt kế hoạch ' + planLabel }, host);
    for (let m = 0; m < 12; m++) {
      const d = new Date(s.getFullYear(), s.getMonth() + m, 1), x = X0 + W / 12 * m;
      svgEl('line', { x1: x, x2: x, y1: 56, y2: H - 34, stroke: 'var(--bc-line)' }, svg);
      const t = svgEl('text', { x: x + W / 24, y: 48, 'text-anchor': 'middle', 'font-size': 14, 'font-weight': 600, fill: 'var(--bc-muted)' }, svg);
      t.textContent = 'T' + (d.getMonth() + 1);
      if (m === 0 || d.getMonth() === 0) { const y = svgEl('text', { x: x + 6, y: 18, 'font-size': 14, 'font-weight': 700, fill: 'var(--bc-primary-d)' }, svg); y.textContent = d.getFullYear(); }
    }
    svgEl('line', { x1: X0 + W, x2: X0 + W, y1: 56, y2: H - 34, stroke: 'var(--bc-line)' }, svg);
    const cols = ['var(--bc-s1)', 'var(--bc-s2)', 'var(--bc-s3)', 'var(--bc-s4)', 'var(--bc-primary)'];
    D.tasks.forEach((tk, i) => {
      const y = top + i * rowH;
      svgEl('line', { x1: 20, x2: X1, y1: y, y2: y, stroke: 'var(--bc-line)' }, svg);
      const n = svgEl('text', { x: 20, y: y + 35, 'font-size': 15, 'font-weight': 700, fill: 'var(--bc-green)' }, svg); n.textContent = String(tk.id).padStart(2, '0');
      const nm = svgEl('text', { x: 50, y: y + 35, 'font-size': 16, 'font-weight': 600, fill: 'var(--bc-ink)' }, svg); nm.textContent = tk.short;
      const r = svgEl('rect', { x: X0 + 2, y: y + 14, width: W - 4, height: 36, rx: 3, fill: cols[i], 'fill-opacity': .22, stroke: cols[i], 'stroke-width': 1.4 }, svg);
      const tg = svgEl('text', { x: X0 + 16, y: y + 37, 'font-size': 15, 'font-weight': 700, fill: 'var(--bc-ink)' }, svg); tg.textContent = 'Hoàn thành ' + P.tasks[i].target + '%' + (P.tasks[i].goal ? ' · ' + P.tasks[i].goal : '');
      tip(r, `<b>${esc(tk.short)}</b><br>${esc(planLabel)}<br>Mục tiêu: ${P.tasks[i].target}%`);
    });
    const last = top + D.tasks.length * rowH; svgEl('line', { x1: 20, x2: X1, y1: last, y2: last, stroke: 'var(--bc-line)' }, svg);
    P.milestones.forEach(m => {
      const x = xd(m.date), y = top + 4 * rowH + 32;
      svgEl('line', { x1: x, x2: x, y1: 56, y2: last, stroke: 'var(--bc-green)', 'stroke-width': 1.4, 'stroke-dasharray': '4 3' }, svg);
      svgEl('path', { d: `M${x} ${y - 9}l9 9-9 9-9-9z`, fill: 'var(--bc-green)' }, svg);
      const t = svgEl('text', { x: x, y: last + 30, 'text-anchor': 'middle', 'font-size': 14, fill: 'var(--bc-green)', 'font-weight': 700 }, svg); t.textContent = fmtDate(m.date) + ' · ' + m.text;
    });
    const gm = document.createElement('div'); gm.className = 'gm';
    gm.innerHTML = D.tasks.map((tk, i) => `<div class="gmr"><div class="gmn"><b>${String(tk.id).padStart(2, '0')}</b>${esc(tk.short)}</div><div class="gmb" style="--c:${cols[i]}">Hoàn thành ${P.tasks[i].target}%${P.tasks[i].goal ? ' · ' + esc(P.tasks[i].goal) : ''}</div></div>`).join('')
      + `<p class="gmd">Thời gian thực hiện: <b>${esc(planLabel)}</b></p>`
      + P.milestones.map(m => `<p class="gmd"><span class="gmk"></span>Mốc <b>${fmtDate(m.date)}</b> · ${esc(m.text)}</p>`).join('');
    host.appendChild(gm);
  }

  /* ---------- bảng / CSV ---------- */
  function rowsOf(D) {
    const T = D.tasks, g = i => `Nhiệm vụ ${T[i].id} · ${T[i].short} · hoàn thành ${T[i].done}%`;
    const R = [['Nhóm', 'Chỉ tiêu', 'Giá trị', 'Đơn vị']], B = D.bookCabinets, ev = evKind(D);
    const add = (i, l, v, u) => R.push([g(i), l, v, u]);
    D.titles.forEach(t => add(0, t.label, t.value, 'nhan đề'));
    D.pages.forEach(t => add(0, t.label + ' (trang)', t.value, 'trang'));
    add(0, 'Bổ sung tài liệu truyền thống (bản)', D.copies.acquired, 'bản'); add(0, 'Xử lý tài liệu truyền thống (bản)', D.copies.processed, 'bản');
    add(0, 'Tài liệu/hiện vật kiểm kê', D.inventory, 'tài liệu/hiện vật'); add(0, 'Tăng cường bảo quản', D.preserved, 'tài liệu/hiện vật'); add(0, 'Hiện vật sưu tầm mới', D.artifacts, 'hiện vật');
    add(0, 'Thư viện/trường ĐH hợp tác', D.partnerLibs, 'đơn vị'); add(0, 'Khoa/Viện bàn giao tài liệu', D.deptsHandover, 'đơn vị');
    D.visits.forEach(v => add(1, v.label, v.value, 'lượt'));
    add(1, 'Trong đó: xem toàn văn', D.fulltext, 'lượt'); add(1, 'Dịch vụ thông tin', D.services, 'dịch vụ'); add(1, 'Hướng dẫn sử dụng thư viện (gần)', D.trainingSessions, 'lượt');
    add(1, `${ev.events} (${ev.src})`, D.events, 'sự kiện'); add(1, `${ev.attend} (${ev.src})`, D.eventAttendance, 'lượt');
    add(1, 'Tương tác Fanpage (khoảng)', D.fanpage, 'triệu lượt');
    add(2, 'Tài khoản thư viện số cấp mới', D.accounts, 'tài khoản'); add(2, 'Nâng cấp thêm dung lượng lưu trữ', D.storageTB, 'TB');
    D.publishing.forEach(p => { add(3, p.label + ' (bản)', p.copies, 'bản'); if (p.titles) add(3, p.label + ' (nhan đề)', p.titles, 'nhan đề'); });
    add(4, 'Tủ sách yêu thương đã xây dựng', B.done, 'tủ'); add(4, 'Nhan đề trao tặng', B.titles, 'nhan đề'); add(4, 'Bản trao tặng', B.copies, 'bản'); add(4, 'Giá trị trao tặng (khoảng)', B.valueMillion, 'triệu đồng'); add(4, 'Kế hoạch năm sau', B.planned, 'tủ');
    return R;
  }
  function table(D) {
    const R = rowsOf(D), t = $('#tbl'); let g = '', h = '<tr><th>Chỉ tiêu</th><th class="num">Giá trị</th><th>Đơn vị</th></tr>';
    R.slice(1).forEach(r => { if (r[0] !== g) { g = r[0]; h += `<tr class="grp"><td colspan="3">${esc(g)}</td></tr>`; } h += `<tr><td>${esc(r[1])}</td><td class="num">${nf(r[2], r[2] % 1 ? 2 : 0)}</td><td>${esc(r[3])}</td></tr>`; });
    t.innerHTML = h;
    $('#csv').onclick = () => downloadCsv(`so-lieu-bao-cao-nam-${D.nam}.csv`, [[`${yearLabel(D.nam)}`], ...R]);
  }

  function countUp(root = document) {
    $$('[data-count]', root).forEach(el => {
      const to = +el.dataset.count, dec = +(el.dataset.dec || 0), suf = el.dataset.suf || '';
      if (reduce) { el.textContent = nf(to, dec) + suf; return; }
      const t0 = performance.now(), dur = 1300;
      (function f(t) { const k = Math.min((t - t0) / dur, 1), e = 1 - Math.pow(1 - k, 3); el.textContent = nf(to * e, dec) + suf; if (k < 1) requestAnimationFrame(f); })(t0);
    });
  }

  function bento(D, total) {
    const sh = { ebook: 'Tài liệu điện tử', direct: 'Trực tiếp', online: 'Trực tuyến', museum: 'Tham quan' };
    const ord = [...D.visits].sort((a, b) => b.value - a.value), B = D.bookCabinets, ev = evKind(D);
    const c = (n, d = 0, suf = '') => `data-count="${n}" data-dec="${d}" data-suf="${suf}"`;
    $('#kpis').innerHTML = `
  <div class="bt navy big"><div><div class="k">Tổng lượt phục vụ</div><div class="v" ${c(total)}>0</div><div class="s">lượt trong ${esc(yearLabel(D.nam))}</div></div>
    <div><div class="stack" role="img" aria-label="Cơ cấu lượt phục vụ">${ord.map(v => `<i class="sg ${v.key}" style="width:${total ? v.value / total * 100 : 0}%" title="${esc(sh[v.key])}: ${nf(v.value)}"></i>`).join('')}</div>
    <ul class="lg">${ord.map(v => `<li><span class="dot ${v.key}"></span>${sh[v.key]}<b>${pct(v.value, total)}</b></li>`).join('')}</ul></div></div>
  <div class="bt w5"><div class="k">Tài liệu/hiện vật kiểm kê</div><div class="v" ${c(D.inventory)}>0</div><div class="s">đã tăng cường bảo quản ${nf(D.preserved)} (${pct(D.preserved, D.inventory)})</div></div>
  <div class="bt org w5"><div class="k">Tài liệu bổ sung trong năm</div><div class="v" ${c(D.titles[0].value + D.ebooks.books + D.ebooks.journals)}>0</div><div class="s">nhan đề: ${nf(D.titles[0].value)} truyền thống · ${nf(D.ebooks.books + D.ebooks.journals)} điện tử</div></div>
  <div class="bt w3${D.tu_dong ? ' auto' : ''}"><div class="k">${ev.events}</div><div class="v" ${c(D.events)}>0</div><div class="s">${nf(D.eventAttendance)} ${ev.attend.toLowerCase()} · ${ev.src.toLowerCase()}</div></div>
  <div class="bt w3"><div class="k">Tài khoản thư viện số mới</div><div class="v" ${c(D.accounts)}>0</div><div class="s">${nf(D.services)} dịch vụ thông tin</div></div>
  <div class="bt w3"><div class="k">Tủ sách yêu thương</div><div class="v" ${c(B.done)}>0</div><div class="s">${nf(B.titles)} nhan đề · ${nf(B.copies)} bản</div></div>
  <div class="bt w3"><div class="k">Tương tác Fanpage</div><div class="v" ${c(D.fanpage, 2, ' triệu')}>0</div><div class="s">lượt tương tác (khoảng)</div></div>`;
    countUp($('#kpis'));
  }

  /* ---------- Nhiệm vụ 1 ---------- */
  const IC = {
    archive: '<path d="M3 7h18v4H3z"/><path d="M5 11v8h14v-8"/><path d="M10 15h4"/>',
    bookplus: '<path d="M5 4h10a3 3 0 0 1 3 3v13H8a3 3 0 0 1-3-3z"/><path d="M5 17a3 3 0 0 1 3-3h10"/><path d="M11 7.500v4M9 9.500h4"/>',
    pages: '<path d="M7 3h7l4 4v14H7z"/><path d="M14 3v4h4"/><path d="M10 12h5M10 16h5"/>',
    museum: '<path d="M3 9l9-5 9 5"/><path d="M5.500 9v9M9.800 9v9M14.200 9v9M18.500 9v9"/><path d="M3 20.500h18"/>',
    book: '<path d="M3 5.500c3-1 6-.8 9 1 3-1.800 6-2 9-1V19c-3-1-6-.8-9 1-3-1.800-6-2-9-1z"/><path d="M12 6.500V20"/>',
    screen: '<rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 20h8M12 16v4"/>',
    net: '<circle cx="6" cy="12" r="2.500"/><circle cx="18" cy="6" r="2.500"/><circle cx="18" cy="18" r="2.500"/><path d="M8.200 10.800l7.600-3.600M8.200 13.200l7.600 3.600"/>',
    inbox: '<path d="M4 13l2-7h12l2 7v6H4z"/><path d="M4 13h5l1 2h4l1-2h5"/>'
  };
  const ico = (k, c) => `<span class="ic ${c}"><svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${IC[k]}</svg></span>`;
  function n1(D) {
    const T = D.titles, P = D.pages, C = D.copies, E = D.ebooks, elec = E.books + E.journals;
    $('#n1-kpis').innerHTML = [['archive', 'navy', D.inventory, 'tài liệu/hiện vật đã kiểm kê'], ['bookplus', 'orange', C.acquired, 'bản tài liệu truyền thống bổ sung'], ['pages', 'teal', P[0].value, 'trang tài liệu điện tử đã xử lý'], ['museum', 'navy', D.artifacts, 'hiện vật sưu tầm mới']]
      .map(k => `<div class="n1k">${ico(k[0], k[1])}<div><div class="n">${nf(k[2])}</div><div class="l">${k[3]}</div></div></div>`).join('');
    const mx = Math.max(T[0].value, elec, T[2].value, T[3].value, T[4].value, T[5].value, 1);
    const row = (name, v, sub, col) => `<div class="rw"><div class="rt"><span class="rn">${name}</span><span class="rv"><b>${nf(v)}</b> nhan đề</span></div><div class="bt12" role="img" aria-label="${name}: ${nf(v)} nhan đề"><i class="mb ${col}" data-w="${Math.max(v / mx * 100, .8)}"></i></div><div class="rs">${sub}</div></div>`;
    $('#n1-two').innerHTML =
      `<div class="tc orange"><div class="th">${ico('book', 'orange')}<div><h3>Tài liệu truyền thống</h3><p>Bổ sung tài liệu mới và xử lý để đưa vào phục vụ bạn đọc</p></div></div>
      <div class="rws">${row('Phát triển', T[0].value, nf(C.acquired) + ' bản', 'o')}${row('Xử lý', T[4].value, nf(C.processed) + ' bản', 'o')}</div>
      <div class="how"><b>Cách đọc</b>Nhan đề là tên tài liệu; một nhan đề có thể có nhiều bản.</div></div>
    <div class="tc teal"><div class="th">${ico('screen', 'teal')}<div><h3>Tài liệu điện tử</h3><p>Phát triển, tải, số hóa và xử lý tài liệu để dùng trên máy tính</p></div></div>
      <div class="rws">${row('Phát triển', elec, `${nf(E.books)} sách + ${nf(E.journals)} tạp chí`, 't')}${row('Tải', T[2].value, nf(P[1].value) + ' trang', 't')}${row('Số hóa', T[3].value, nf(P[2].value) + ' trang', 't')}${row('Xử lý', T[5].value, nf(P[0].value) + ' trang', 't')}</div></div>`;
    const ratio = D.inventory ? D.preserved / D.inventory * 100 : 0, Cc = 2 * Math.PI * 38;
    $('#n1-low').innerHTML =
      `<div class="card lc"><div class="th">${ico('archive', 'navy')}<div><h3>Kiểm kê và bảo quản</h3></div></div>
      <div class="ringrow"><div class="ringbox"><svg viewBox="0 0 100 100" role="img" aria-label="${nf(ratio, 1)}% tài liệu/hiện vật đã kiểm kê được tăng cường bảo quản"><circle cx="50" cy="50" r="38" fill="none" class="rtrack" stroke-width="12"/><circle cx="50" cy="50" r="38" fill="none" class="rg" data-v="${ratio}" stroke-width="12" stroke-linecap="round" transform="rotate(-90 50 50)" style="stroke-dasharray:0 ${Cc}"/></svg><span class="rc">${nf(ratio, 1)}%</span></div>
      <p class="rtx"><b>${nf(D.preserved)}</b> trong số ${nf(D.inventory)} tài liệu/hiện vật đã kiểm kê được tăng cường bảo quản</p></div></div>
    <div class="card lc"><div class="th">${ico('net', 'navy')}<div><h3>Hợp tác và tiếp nhận</h3></div></div>
      <div class="coop"><div class="cp">${ico('net', 'navy')}<p><b>${nf(D.partnerLibs)}</b> thư viện/trường đại học trong nước và quốc tế hợp tác mở rộng</p></div>
      <div class="cp">${ico('inbox', 'navy')}<p><b>${nf(D.deptsHandover)}</b> Khoa/Viện bàn giao tài liệu theo kế hoạch di dời</p></div></div></div>`;
  }

  /* ---------- vẽ cả trang cho một năm ---------- */
  function render(key) {
    const D = REPORTS[key], ev = evKind(D);
    document.title = `Báo cáo thống kê ${yearLabel(D.nam)}`;
    $('#h-org').textContent = D.org + ' · ' + D.school;
    $('#h-title').innerHTML = `Báo cáo số liệu <em>Năm ${D.nam}</em>`;
    $('#h-period').textContent = yearLabel(D.nam);
    $('#h-meta').innerHTML = `<span>Báo cáo ngày ${esc(D.date || 'chưa ghi')}</span><span>Trưởng đơn vị: ${esc(D.signer || 'chưa ghi')}</span><span>(*) Năm báo cáo N tính từ 01/10/N đến hết 30/9/N+1, khác năm dương lịch</span>`;
    const total = donut(D);
    bento(D, total);
    const ft = D.fulltext, ebk = D.visits.find(v => v.key === 'ebook').value;
    $('#svc-stats').innerHTML = stat(D.services, 'dịch vụ thông tin', true) + stat(D.trainingSessions, 'lượt sinh viên/học viên được hướng dẫn (gần)') + stat(ft, `lượt xem toàn văn (${pct(ft, ebk)} lượt truy cập)`);
    D.titles[1].label = `Tài liệu điện tử (${D.ebooks.books} sách + ${D.ebooks.journals} tạp chí)`;
    n1(D);
    hbar($('#hb-pub'), D.publishing.map((p, i) => ({ label: p.label + (p.titles ? ` (${p.titles} nhan đề)` : ''), value: p.copies, cls: i === 1 ? 'f' : 'c2' })), Math.max(...D.publishing.map(p => p.copies), 0));
    $('#ev-stats').innerHTML = stat(D.events, ev.events, true) + stat(D.eventAttendance, ev.attend)
      + stat(D.fanpage, 'triệu lượt tương tác Fanpage (khoảng)', false, 2)
      + (D.events > 0 ? stat(Math.round(D.eventAttendance / D.events), (D.tu_dong ? 'lượt đăng ký' : 'lượt tham gia') + '/sự kiện (trung bình)') : '');
    $('#ev-sub').innerHTML = `${esc(yearLabel(D.nam))}<span class="bc-badge ${ev.cls}">${ev.src}</span>`;
    $('#ev-note').textContent = D.tu_dong
      ? `Số liệu tính đến ${D.tinh_den} (giờ Việt Nam). Số sự kiện và lượt đăng ký của năm này tự đếm từ hệ thống sự kiện (không nhập tay): chỉ tính sự kiện đã bắt đầu, không tính sự kiện hủy/nháp; một người đăng ký 3 sự kiện tính là 3 lượt, trong cùng một sự kiện chỉ 1 lượt; đăng ký đã hủy không tính.`
      : '"Lượt tham gia" là số do đơn vị báo cáo, khác với "Lượt đăng ký tham dự" tự động của các năm từ 2026 trở đi: không so sánh phần trăm giữa hai loại.';
    cabinets(D.bookCabinets, D);
    $$('[data-task]').forEach(el => { const t = D.tasks[+el.dataset.task]; el.innerHTML = `<span class="no">${String(t.id).padStart(2, '0')}</span><h2>${esc(t.name)}</h2><span class="done${t.done >= 100 ? '' : ' part'}">Hoàn thành ${t.done}%</span>`; });
    $('#plan-title').textContent = `Kế hoạch năm ${D.nam + 1} (${fmtDate(D.plan.start)} – ${fmtDate(D.plan.end)})`;
    $('#dx-stats').innerHTML = stat(D.accounts, 'tài khoản thư viện số cấp cho người sử dụng', true) + stat(D.storageTB, 'TB dung lượng lưu trữ nâng cấp thêm');
    gantt(D);
    table(D);
    $('#f-src').textContent = 'Nguồn: Báo cáo thực hiện nhiệm vụ ' + yearLabel(D.nam);
    $('#f-sign').textContent = D.org;
    $$('.reveal.in').forEach(r => growBars(r));
  }

  /* ---------- khởi động ---------- */
  async function boot() {
    const res = await api('/api/bao-cao-thong-ke/nam');
    if (!res.ok) { $('#bc-empty').hidden = false; $('#bc-empty').innerHTML = `<b>Không tải được số liệu</b><span>${esc(res.json.message || 'Lỗi không xác định')}</span>`; $('#bc-main').hidden = true; return; }
    REPORTS = res.json.years;
    const keys = Object.keys(REPORTS).sort((a, b) => b - a);
    if (!keys.length) {
      $('#bc-empty').hidden = false; $('#bc-main').hidden = true;
      $('#bc-empty').innerHTML = '<b>Chưa có số liệu báo cáo</b><span>Quản trị viên chạy script nhập số liệu cũ (scripts/nhap_bao_cao_cu.py) hoặc thêm năm tại trang Nhập số liệu.</span>';
      return;
    }
    const sel = $('#year');
    sel.innerHTML = keys.map(k => `<option value="${esc(k)}">${esc(k)} (${period(k)})</option>`).join('');
    sel.onchange = () => render(sel.value);
    const T0 = REPORTS[keys[0]].tasks;
    const sections = [...T0.map((t, i) => ['nv' + (i + 1), t.short]), ['kehoach', 'Kế hoạch'], ['solieu', 'Số liệu']];
    $('#navlinks').innerHTML = sections.map((s, i) => `<a href="#${s[0]}"><b>${String(i + 1).padStart(2, '0')}</b>${esc(s[1])}</a>`).join('');
    $('#print').onclick = () => { $$('.reveal').forEach(r => { r.classList.add('in'); growBars(r); }); setTimeout(() => print(), 400); };
    render(keys[0]);
    const io = new IntersectionObserver(es => es.forEach(e => { if (e.isIntersecting) { e.target.classList.add('in'); growBars(e.target); io.unobserve(e.target); } }), { threshold: .12 });
    $$('.reveal').forEach(r => io.observe(r));
  }
  window.BCReport = { boot };
  boot();
})();
