/* Trang nhập số liệu: từng năm + bảng nhiều năm. Lưu qua API (database). Mỗi năm có "phiên bản": nếu người khác đã lưu năm đó
   trong lúc bạn sửa, server trả 409 và số của bạn KHÔNG ghi đè; trang báo rõ và cho tải lại. */
(function () {
  const { $, nf, esc, period, api, currentReportYear } = BC;
  const root = $('#bcRoot');
  const AUTO_FROM = +root.dataset.autoFrom, MIN_Y = +root.dataset.minYear, MAX_Y = +root.dataset.maxYear;
  const AUTO_PATHS = new Set(['events', 'eventAttendance']);
  const isAuto = y => +y >= AUTO_FROM;
  const clone = o => JSON.parse(JSON.stringify(o));
  let store = {}, year = null, cur = null, saved = null, dirty = false, mode = 'form', msnap = null;
  const mdirty = new Set();

  /* ============ Danh sách số liệu cần cập nhật mỗi năm ============ */
  const S = [
    { t: 'Thông tin báo cáo', h: 'Chữ hiển thị ở đầu trang và chân trang. Năm và khoảng ngày tự tính từ năm báo cáo.', f: [
      ['Đơn vị', 'org', '', 'text'], ['Trường', 'school', '', 'text'], ['Ngày lập báo cáo', 'date', '', 'text'], ['Trưởng đơn vị ký', 'signer', '', 'text']] },
    { t: 'Phục vụ bạn đọc', h: 'Tổng lượt phục vụ = cộng 4 kênh bên dưới.', f: [
      ['Lượt trực tiếp tại thư viện', 'visits.0.value', 'lượt'], ['Lượt trực tuyến', 'visits.1.value', 'lượt'],
      ['Lượt tham quan Phòng Truyền thống, bảo tàng', 'visits.2.value', 'lượt'], ['Lượt truy cập tài liệu điện tử', 'visits.3.value', 'lượt'],
      ['Trong đó: lượt xem toàn văn', 'fulltext', 'lượt'], ['Số dịch vụ thông tin', 'services', 'dịch vụ'],
      ['Lượt hướng dẫn sử dụng thư viện', 'trainingSessions', 'lượt']], calc: 'visits' },
    { t: 'Chuyển đổi số, CNTT và cơ sở vật chất', f: [['Tài khoản thư viện số cấp mới', 'accounts', 'tài khoản'], ['Nâng cấp thêm dung lượng lưu trữ', 'storageTB', 'TB']] },
    { t: 'Phát triển & xử lý tài nguyên', h: 'Số liệu theo nhan đề, theo trang và theo bản.', f: [
      ['sep', 'Theo nhan đề'],
      ['Phát triển tài liệu truyền thống', 'titles.0.value', 'nhan đề'], ['Tải tài liệu', 'titles.2.value', 'nhan đề'], ['Số hóa', 'titles.3.value', 'nhan đề'],
      ['Xử lý tài liệu truyền thống', 'titles.4.value', 'nhan đề'], ['Xử lý tài liệu điện tử', 'titles.5.value', 'nhan đề'],
      ['sep', 'Tài liệu điện tử bổ sung (tự cộng thành số nhan đề điện tử)'],
      ['Sách điện tử', 'ebooks.books', 'sách'], ['Tạp chí điện tử', 'ebooks.journals', 'tạp chí'],
      ['sep', 'Theo số trang'],
      ['Xử lý tài liệu điện tử', 'pages.0.value', 'trang'], ['Tải tài liệu', 'pages.1.value', 'trang'], ['Số hóa', 'pages.2.value', 'trang'],
      ['sep', 'Theo số bản (tài liệu truyền thống)'],
      ['Bổ sung', 'copies.acquired', 'bản'], ['Đã xử lý', 'copies.processed', 'bản']] },
    { t: 'Kiểm kê, bảo quản & hợp tác', f: [
      ['Tài liệu/hiện vật được kiểm kê', 'inventory', 'tài liệu/hiện vật'], ['Tài liệu/hiện vật được bảo quản', 'preserved', 'tài liệu/hiện vật'],
      ['Hiện vật sưu tầm mới', 'artifacts', 'hiện vật'], ['Thư viện/trường ĐH hợp tác', 'partnerLibs', 'đơn vị'], ['Khoa/Viện bàn giao tài liệu', 'deptsHandover', 'đơn vị']], calc: 'inv' },
    { t: 'Xuất bản & phát hành tài liệu giảng dạy', h: 'Để trống ô nhan đề nếu báo cáo không có số liệu đó.', f: [
      ['Nộp lưu chiểu: số nhan đề', 'publishing.0.titles', 'nhan đề'], ['Nộp lưu chiểu: số bản', 'publishing.0.copies', 'bản'],
      ['Bàn giao phát hành: số nhan đề', 'publishing.1.titles', 'nhan đề'], ['Bàn giao phát hành: số bản', 'publishing.1.copies', 'bản'],
      ['Phát hành: số nhan đề', 'publishing.2.titles', 'nhan đề', null, true], ['Phát hành: số bản', 'publishing.2.copies', 'bản']] },
    { t: 'Sự kiện & truyền thông', f: [
      ['Số sự kiện', 'events', 'sự kiện'], ['Lượt đăng ký tham dự', 'eventAttendance', 'lượt'], ['Tương tác Fanpage', 'fanpage', 'triệu lượt']] },
    { t: 'Tủ sách yêu thương', f: [
      ['Số tủ sách đã xây dựng', 'bookCabinets.done', 'tủ'], ['Số nhan đề trao tặng', 'bookCabinets.titles', 'nhan đề'],
      ['Số bản trao tặng', 'bookCabinets.copies', 'bản'], ['Giá trị trao tặng', 'bookCabinets.valueMillion', 'triệu đồng'], ['Kế hoạch năm sau', 'bookCabinets.planned', 'tủ']] },
    { t: 'Mức độ hoàn thành 5 nhiệm vụ', h: 'Hiển thị ngay trên tiêu đề của từng nhiệm vụ trong trang báo cáo. Nhập phần trăm (0–100).', f: [
      ['1. Tài nguyên & bảo tàng', 'tasks.0.done', '%'], ['2. Dịch vụ & sự kiện', 'tasks.1.done', '%'], ['3. Chuyển đổi số & CSVC', 'tasks.2.done', '%'],
      ['4. Xuất bản & phát hành', 'tasks.3.done', '%'], ['5. SHTT & chất lượng', 'tasks.4.done', '%']] },
    { t: 'Kế hoạch năm tiếp theo', plan: true, h: 'Biểu đồ Gantt 12 tháng của năm báo cáo kế tiếp (tự tính). Chỉ tiêu bằng số điền ở cột "Chỉ tiêu"; để trống nếu báo cáo chỉ ghi "hoàn thành 100%".', f: [
      ['Mốc đặc biệt: ngày', 'plan.milestones.0.date', '', 'date', true], ['Mốc đặc biệt: tên', 'plan.milestones.0.text', '', 'text', true],
      ['sep', 'Mục tiêu hoàn thành (%) và chỉ tiêu bằng số của từng nhiệm vụ'],
      ['1. Mục tiêu %', 'plan.tasks.0.target', '%'], ['1. Chỉ tiêu', 'plan.tasks.0.goal', '', 'text', true],
      ['2. Mục tiêu %', 'plan.tasks.1.target', '%'], ['2. Chỉ tiêu', 'plan.tasks.1.goal', '', 'text', true],
      ['3. Mục tiêu %', 'plan.tasks.2.target', '%'], ['3. Chỉ tiêu', 'plan.tasks.2.goal', '', 'text', true],
      ['4. Mục tiêu %', 'plan.tasks.3.target', '%'], ['4. Chỉ tiêu', 'plan.tasks.3.goal', '', 'text', true],
      ['5. Mục tiêu %', 'plan.tasks.4.target', '%'], ['5. Chỉ tiêu', 'plan.tasks.4.goal', '', 'text', true]] }
  ];

  /* ============ đọc / ghi theo đường dẫn ============ */
  const seg = p => p.split('.').map(k => /^\d+$/.test(k) ? +k : k);
  const get = (o, p) => seg(p).reduce((x, k) => x == null ? x : x[k], o);
  function set(o, p, v) {
    const s = seg(p); let x = o;
    s.forEach((k, i) => { if (i === s.length - 1) { x[k] = v; return; } if (x[k] == null) x[k] = typeof s[i + 1] === 'number' ? [] : {}; x = x[k]; });
  }
  const labelOf = (f, y) => AUTO_PATHS.has(f[1]) ? (f[1] === 'events' ? (isAuto(y) ? 'Số sự kiện' : 'Sự kiện / chuỗi hoạt động') : (isAuto(y) ? 'Lượt đăng ký tham dự' : 'Lượt tham gia sự kiện')) : f[0];
  const tagOf = (f, y) => AUTO_PATHS.has(f[1]) ? (isAuto(y) ? ' <b style="color:var(--bc-green)">· Tự động từ hệ thống sự kiện (khóa)</b>' : ' <span class="u">· Số liệu đã báo cáo</span>') : '';

  const form = $('#form');
  function build() {
    form.innerHTML = '';
    S.forEach((sec, si) => {
      const fs = document.createElement('fieldset');
      const title = sec.plan ? `Kế hoạch năm ${+year + 1} (01/10/${+year + 1} – 30/9/${+year + 2})` : sec.t;
      fs.innerHTML = `<legend><span>${String(si + 1).padStart(2, '0')}</span>${esc(title)}</legend>${sec.h ? `<p class="hint">${esc(sec.h)}</p>` : ''}<div class="egrid"></div>${sec.calc ? `<div class="calc" id="calc-${sec.calc}"></div>` : ''}`;
      const g = fs.querySelector('.egrid');
      sec.f.forEach(f => {
        if (f[0] === 'sep') { g.insertAdjacentHTML('beforeend', `<div class="sep">${esc(f[1])}</div>`); return; }
        const [, path, unit, type = 'number', optional] = f;
        const v = get(cur, path), locked = AUTO_PATHS.has(path) && isAuto(year);
        const l = document.createElement('label');
        l.innerHTML = `${esc(labelOf(f, year))} <span class="u">${unit ? '(' + esc(unit) + ')' : ''}</span>${tagOf(f, year)}<input data-p="${path}" data-t="${type}" data-opt="${optional ? 1 : ''}" type="${type === 'number' ? 'number' : type}" ${type === 'number' ? 'step="any" min="0"' : 'maxlength="500"'} ${locked ? 'disabled' : ''} value="${esc(v == null ? '' : v)}">`;
        g.appendChild(l);
      });
      form.appendChild(fs);
    });
    calc();
  }
  function onInput(e) {
    const i = e.target; if (!i.dataset.p || i.disabled) return;
    const t = i.dataset.t; let v = i.value;
    if (t === 'number') { v = v === '' ? (i.dataset.opt ? null : 0) : Number(v); } else if (v === '' && i.dataset.opt) { v = null; }
    set(cur, i.dataset.p, v);
    if (i.dataset.p === 'plan.milestones.0.date' || i.dataset.p === 'plan.milestones.0.text') { const m = cur.plan.milestones[0]; if (m && !m.date && !m.text) cur.plan.milestones = []; }
    const orig = get(saved, i.dataset.p);
    i.classList.toggle('changed', String(orig == null ? '' : orig) !== String(v == null ? '' : v));
    i.classList.toggle('bad', t === 'number' && (v < 0 || (/done|target/.test(i.dataset.p) && v > 100)));
    setDirty(JSON.stringify(cur) !== JSON.stringify(saved)); calc();
  }
  form.addEventListener('input', onInput);

  function calc() {
    const tot = cur.visits.reduce((s, v) => s + (+v.value || 0), 0), ft = cur.fulltext, eb = cur.visits[3].value;
    const c = $('#calc-visits'); if (c) {
      const bad = ft > eb; c.className = 'calc' + (bad ? ' warn' : '');
      c.innerHTML = `Tổng lượt phục vụ: <b>${nf(tot)}</b>` + (bad ? ` · Lượt xem toàn văn (${nf(ft)}) không được lớn hơn lượt truy cập tài liệu điện tử (${nf(eb)})` : ` · xem toàn văn chiếm <b>${eb ? (ft / eb * 100).toFixed(1).replace('.', ',') : 0}%</b> lượt truy cập điện tử`);
    }
    const d = $('#calc-inv'); if (d) {
      const bad = cur.preserved > cur.inventory; d.className = 'calc' + (bad ? ' warn' : '');
      d.innerHTML = bad ? 'Số bảo quản không được lớn hơn số kiểm kê' : `Tỷ lệ bảo quản trên kiểm kê: <b>${cur.inventory ? (cur.preserved / cur.inventory * 100).toFixed(1).replace('.', ',') : 0}%</b>`;
    }
  }

  /* ============ trạng thái, thông báo ============ */
  function setDirty(d) { dirty = d; $('#save').disabled = !d; const s = $('#state'); s.textContent = d ? '● Có thay đổi chưa lưu' : '✓ Đã lưu'; s.className = 'bc-state' + (d ? ' dirty' : ''); }
  function toast(m) { const t = $('#toast'); t.textContent = m; t.classList.add('on'); setTimeout(() => t.classList.remove('on'), 2600); }
  function showAlert(msg, reload) { $('#alert').hidden = false; $('#alert-text').textContent = msg; $('#alert-reload').hidden = !reload; $('#alert').scrollIntoView({ block: 'nearest' }); }
  function hideAlert() { $('#alert').hidden = true; }
  function fillYears() {
    const ks = Object.keys(store).sort((a, b) => b - a);
    const s = $('#year'); s.innerHTML = ks.map(k => `<option value="${esc(k)}">${esc(k)}</option>`).join(''); if (year != null) s.value = year;
    $('#yrange').textContent = year != null ? `(${period(year)})` : '';
  }
  function load(y) { year = String(y); saved = clone(store[year]); cur = clone(saved); fillYears(); build(); setDirty(false); hideAlert(); }

  /* ============ lưu ============ */
  async function putYear(y, data) {
    return api('/api/bao-cao-thong-ke/nam/' + y, { method: 'PUT', body: { phien_ban: data.phien_ban, data } });
  }
  async function save() {
    if (mode === 'matrix') return saveMatrix();
    if (document.querySelector('input.bad')) { toast('Có ô nhập sai, hãy kiểm tra lại'); return; }
    $('#save').disabled = true;
    const res = await putYear(year, cur);
    if (res.ok) { store[year] = res.json.report; load(year); toast('Đã lưu số liệu năm ' + year); return; }
    $('#save').disabled = false;
    showAlert(res.json.message || 'Không lưu được.', res.status === 409 && res.json.code === 'conflict');
  }
  $('#save').onclick = save;
  $('#alert-reload').onclick = async () => { await reloadYear(year); toast('Đã tải bản mới nhất'); };
  async function reloadYear(y) {
    const res = await api('/api/bao-cao-thong-ke/nam/' + y);
    if (res.ok) { store[y] = res.json.report; if (mode === 'form') load(y); else { msnap = clone(store); buildMatrix(); } }
  }
  addEventListener('keydown', e => { if ((e.ctrlKey || e.metaKey) && e.key === 's') { e.preventDefault(); if (dirty) save(); } });
  addEventListener('beforeunload', e => { if (dirty) { e.preventDefault(); e.returnValue = ''; } });
  $('#year').onchange = e => { if (dirty && !confirm('Bỏ các thay đổi chưa lưu?')) { e.target.value = year; return; } load(e.target.value); };
  $('#undo').onclick = () => { if (mode === 'form' && dirty && confirm('Bỏ các thay đổi chưa lưu của năm ' + year + '?')) load(year); else if (mode === 'matrix' && dirty && confirm('Bỏ các thay đổi chưa lưu?')) { store = clone(msnap); buildMatrix(); setDirty(false); mdirty.clear(); } };

  /* ============ thêm năm ============ */
  function suggestYear() {
    const ks = Object.keys(store).map(Number).sort((a, b) => a - b);
    if (!ks.length) return currentReportYear();
    return ks.length < 3 ? ks[0] - 1 : ks[ks.length - 1] + 1;
  }
  $('#new').onclick = async () => {
    if (dirty) { alert('Hãy bấm Lưu (hoặc Hoàn tác) trước khi thêm năm.'); return; }
    const k = prompt(`Nhập năm báo cáo cần thêm, ghi bằng MỘT số, ví dụ 2026 (= 01/10/2026 – 30/9/2027). Từ ${AUTO_FROM} số sự kiện/lượt đăng ký tự động.`, suggestYear());
    if (!k) return;
    if (!/^\d{4}$/.test(k.trim()) || +k < MIN_Y || +k > MAX_Y) { alert('Năm báo cáo phải là MỘT số 4 chữ số, ví dụ 2026'); return; }
    if (store[k.trim()]) { alert('Năm này đã có'); return; }
    const res = await api('/api/bao-cao-thong-ke/nam', { method: 'POST', body: { nam: k.trim() } });
    if (!res.ok) { alert(res.json.message || 'Không thêm được năm'); return; }
    store[k.trim()] = res.json.report;
    if (mode === 'matrix') { msnap = clone(store); buildMatrix(); toast('Đã thêm năm ' + k + ': nhập số liệu vào cột mới'); return; }
    load(k.trim()); toast('Đã thêm năm ' + k + ': hãy nhập số liệu');
  };

  /* ============ bảng nhiều năm ============ */
  const matrixFields = () => S.map(sec => ({ t: sec.t, f: sec.f.filter(x => x[0] !== 'sep' && (x[3] || 'number') === 'number' && !x[1].startsWith('plan.')) })).filter(s => s.f.length);
  function buildMatrix() {
    const ys = Object.keys(store).sort((a, b) => a - b);
    let h = `<p class="mx-note">Mỗi cột là một năm báo cáo (năm N = 01/10/N – 30/9/N+1). Sửa trực tiếp các ô rồi bấm <b>Lưu</b>. Ô viền đứt là số tự động từ hệ thống sự kiện (từ năm ${AUTO_FROM}), không sửa được. Ô đổi màu xanh lá là ô bạn vừa sửa.</p><div class="mx-wrap"><table class="mx"><thead><tr><th>Chỉ tiêu</th>${ys.map(y => `<th>${esc(y)}<small>${period(y)}</small></th>`).join('')}</tr></thead><tbody>`;
    matrixFields().forEach(sec => {
      h += `<tr class="grp"><td colspan="${ys.length + 1}">${esc(sec.t)}</td></tr>`;
      sec.f.forEach(f => {
        h += `<tr><td>${esc(f[0] === 'Số sự kiện' ? 'Số sự kiện / chuỗi hoạt động' : f[0] === 'Lượt đăng ký tham dự' ? 'Lượt tham gia / đăng ký tham dự' : f[0])} <span class="u">(${esc(f[2])})</span></td>${ys.map(y => {
          const v = get(store[y], f[1]), locked = AUTO_PATHS.has(f[1]) && isAuto(y);
          return `<td><input type="number" step="any" min="0" data-y="${y}" data-p="${f[1]}" data-opt="${f[4] ? 1 : ''}" ${locked ? 'disabled title="Tự động từ hệ thống sự kiện"' : ''} value="${esc(v == null ? '' : v)}"></td>`;
        }).join('')}</tr>`;
      });
    });
    $('#matrix').innerHTML = h + '</tbody></table></div>';
  }
  $('#matrix').addEventListener('input', e => {
    const i = e.target; if (!i.dataset.p || i.disabled) return;
    let v = i.value; v = v === '' ? (i.dataset.opt ? null : 0) : Number(v);
    set(store[i.dataset.y], i.dataset.p, v); mdirty.add(i.dataset.y);
    const o = get(msnap[i.dataset.y], i.dataset.p);
    i.classList.toggle('changed', String(o == null ? '' : o) !== String(v == null ? '' : v));
    i.classList.toggle('bad', v < 0 || (/done$/.test(i.dataset.p) && v > 100));
    setDirty(!!document.querySelector('#matrix input.changed'));
  });
  async function saveMatrix() {
    if (document.querySelector('#matrix input.bad')) { toast('Có ô nhập sai, hãy kiểm tra lại'); return; }
    const failed = [];
    for (const y of [...mdirty].sort()) {
      const res = await putYear(y, store[y]);
      if (res.ok) { store[y] = res.json.report; mdirty.delete(y); } else failed.push(`Năm ${y}: ${res.json.message || 'không lưu được'}`);
    }
    msnap = clone(store); buildMatrix();
    if (failed.length) { setDirty(true); showAlert(failed.join(' | '), false); } else { setDirty(false); hideAlert(); toast('Đã lưu số liệu các năm'); }
  }
  $('#mode').onclick = () => {
    if (mode === 'form') {
      if (dirty && !confirm('Bỏ các thay đổi chưa lưu của năm này để chuyển sang bảng nhiều năm?')) return;
      mode = 'matrix'; msnap = clone(store); mdirty.clear();
      $('#form').hidden = true; $('#matrix').hidden = false; $('#year').disabled = true; $('#mode').textContent = 'Nhập từng năm';
      buildMatrix(); setDirty(false);
    } else {
      if (dirty && !confirm('Bỏ các thay đổi chưa lưu?')) return;
      store = clone(msnap); mdirty.clear(); mode = 'form';
      $('#matrix').hidden = true; $('#form').hidden = false; $('#year').disabled = false; $('#mode').textContent = 'Bảng nhiều năm';
      if (!store[year]) year = Object.keys(store).sort((a, b) => b - a)[0];
      load(year);
    }
  };

  /* ============ xuất / nhập JSON ============ */
  $('#dl-json').onclick = () => { location.href = '/api/bao-cao-thong-ke/xuat-json'; };
  $('#imp').onclick = () => $('#file').click();
  $('#file').onchange = e => {
    const f = e.target.files[0]; if (!f) return;
    const r = new FileReader();
    r.onload = async () => {
      let obj;
      try { obj = JSON.parse(r.result); } catch (_) { alert('File không đúng định dạng JSON'); return; }
      let res = await api('/api/bao-cao-thong-ke/nhap-json', { method: 'POST', body: { years: obj } });
      if (res.status === 409 && res.json.code === 'exists') {
        if (!confirm(`${res.json.message}.\nGhi đè số liệu các năm này bằng nội dung trong file?`)) return;
        res = await api('/api/bao-cao-thong-ke/nhap-json', { method: 'POST', body: { years: obj, ghi_de: true } });
      }
      if (!res.ok) { alert(res.json.message || 'Không nhập được file'); return; }
      toast(`Đã nhập: thêm ${res.json.them_moi.length} năm, ghi đè ${res.json.ghi_de.length} năm`);
      await boot();
    };
    r.readAsText(f); e.target.value = '';
  };

  async function boot() {
    const res = await api('/api/bao-cao-thong-ke/nam');
    if (!res.ok) { showAlert(res.json.message || 'Không tải được số liệu.', false); return; }
    store = res.json.years;
    const ks = Object.keys(store).sort((a, b) => b - a);
    if (!ks.length) { year = null; $('#form').innerHTML = '<div class="bc-empty"><b>Chưa có năm nào</b><span>Bấm "+ Thêm năm", hoặc chạy script scripts/nhap_bao_cao_cu.py để nhập số liệu cũ.</span></div>'; fillYears(); setDirty(false); return; }
    if (mode === 'matrix') { msnap = clone(store); buildMatrix(); return; }
    load(year && store[year] ? year : ks[0]);
  }
  boot();
})();
