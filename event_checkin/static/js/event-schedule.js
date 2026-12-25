// Nhập thời gian cho form tạo/sửa sự kiện (views/admin/index.html).
// Giao diện mới, nhưng form vẫn gửi đúng 4 trường cũ (ngay_bat_dau, ngay_ket_thuc, thoi_gian_mo_dang_ky,
// thoi_gian_dong_dang_ky) dạng "YYYY-MM-DDTHH:MM" nằm trong 4 ô ẩn; mọi quy tắc kiểm tra vẫn do server quyết định.
// Ô giờ là ô chữ (không dùng input time/datetime-local) nên luôn hiện 24 giờ, không phụ thuộc cài đặt máy.
(function () {
  'use strict';
  var TZ = 'Asia/Ho_Chi_Minh';
  var DAY = 86400000, HOUR = 3600000, MIN = 60000;
  var WEEKDAYS = ['Chủ nhật', 'Thứ Hai', 'Thứ Ba', 'Thứ Tư', 'Thứ Năm', 'Thứ Sáu', 'Thứ Bảy'];

  function pad(n) { return String(n).padStart(2, '0'); }

  // "8", "8h", "8h30", "8:30", "8.30", "830", "0830", "08:30:00" -> "08:30"; rỗng -> ""; sai -> null
  function parseTime(raw) {
    var s = String(raw == null ? '' : raw).trim().toLowerCase().replace(/\s+/g, '');
    if (!s) return '';
    var m, hh, mm;
    if ((m = /^(\d{1,2})$/.exec(s))) { hh = +m[1]; mm = 0; }
    else if ((m = /^(\d{1,2})[:h.](\d{1,2})?(?::\d{1,2})?$/.exec(s))) { hh = +m[1]; mm = m[2] === undefined ? 0 : +m[2]; }
    else if ((m = /^(\d{1,2})(\d{2})$/.exec(s))) { hh = +m[1]; mm = +m[2]; }
    else return null;
    if (hh > 23 || mm > 59) return null;
    return pad(hh) + ':' + pad(mm);
  }

  // Thời điểm "treo tường" (ngày + giờ như ghi trên đồng hồ) <-> số mili giây UTC giả định: cộng trừ không dính múi giờ máy
  function toMs(date, time) {
    var d = /^(\d{4})-(\d{2})-(\d{2})$/.exec(date || ''), t = /^(\d{2}):(\d{2})$/.exec(time || '');
    if (!d || !t) return null;
    return Date.UTC(+d[1], +d[2] - 1, +d[3], +t[1], +t[2]);
  }
  function fromMs(ms) {
    var d = new Date(ms);
    return { date: d.getUTCFullYear() + '-' + pad(d.getUTCMonth() + 1) + '-' + pad(d.getUTCDate()), time: pad(d.getUTCHours()) + ':' + pad(d.getUTCMinutes()) };
  }
  function stamp(ms) { var p = fromMs(ms); return p.date + 'T' + p.time; }
  function vnDate(ms) { var p = fromMs(ms).date.split('-'); return p[2] + '/' + p[1] + '/' + p[0]; }
  function vnWeekday(ms) { return WEEKDAYS[new Date(ms).getUTCDay()]; }

  // Giờ hiện tại ở Việt Nam (Asia/Ho_Chi_Minh), bất kể máy admin đặt múi giờ nào
  function vnNowMs() {
    var parts = {};
    new Intl.DateTimeFormat('en-GB', { timeZone: TZ, hourCycle: 'h23', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' })
      .formatToParts(new Date()).forEach(function (p) { parts[p.type] = p.value; });
    return Date.UTC(+parts.year, +parts.month - 1, +parts.day, +parts.hour, +parts.minute);
  }

  function durationText(ms) {
    var days = Math.floor(ms / DAY), hours = Math.floor((ms % DAY) / HOUR), minutes = Math.round((ms % HOUR) / MIN), out = [];
    if (days) out.push(days + ' ngày');
    if (hours) out.push(hours + ' giờ');
    if (minutes) out.push(minutes + ' phút');
    return out.join(' ') || '0 phút';
  }

  function build() {
    var $ = function (id) { return document.getElementById(id); };
    var form = $('eventForm');
    if (!form || !$('evStartDate')) return null;
    var hidden = {
      start: form.ngay_bat_dau, end: form.ngay_ket_thuc, open: form.thoi_gian_mo_dang_ky, close: form.thoi_gian_dong_dang_ky,
    };
    var el = {
      startDate: $('evStartDate'), startTime: $('evStartTime'), endTime: $('evEndTime'), multi: $('evMulti'),
      endDate: $('evEndDate'), endDateWrap: $('evEndDateWrap'), summary: $('evSummary'), warn: $('evWarn'),
      openMode: $('regOpenMode'), openDate: $('regOpenDate'), openTime: $('regOpenTime'), openCustom: $('regOpenCustom'),
      closeMode: $('regCloseMode'), closeDate: $('regCloseDate'), closeTime: $('regCloseTime'), closeCustom: $('regCloseCustom'),
      regBox: $('regBox'), regSummary: $('regSummary'), regWarn: $('regWarn'),
    };
    var errors = { startDate: $('errStartDate'), startTime: $('errStartTime'), endTime: $('errEndTime'), endDate: $('errEndDate'),
      openDate: $('errRegOpen'), openTime: $('errRegOpen'), closeDate: $('errRegClose'), closeTime: $('errRegClose') };
    var timeInputs = [el.startTime, el.endTime, el.openTime, el.closeTime];
    var state = { past: false, editing: false, touched: {}, showAll: false, original: null };

    function touch(name) { state.touched[name] = true; }
    function isTouched(name) { return state.showAll || state.touched[name]; }

    function readTime(input) { return parseTime(input.value); }   // '' | 'HH:MM' | null(sai)

    // Tính toàn bộ giá trị từ các ô; trả về {ms..., errors: [{field, text}], warns: [], regWarns: []}
    function compute() {
      var res = { start: null, end: null, open: null, close: null, errors: [], warns: [], regWarns: [] };
      var multi = el.multi.checked;
      var sd = el.startDate.value, st = readTime(el.startTime), et = readTime(el.endTime);
      var ed = multi ? el.endDate.value : sd;
      function need(field, name, ok, text) { if (!ok && isTouched(name)) res.errors.push({ field: field, text: text }); }
      need('startDate', 'startDate', !!sd, 'Vui lòng chọn ngày.');
      if (st === null) res.errors.push({ field: 'startTime', text: 'Giờ không hợp lệ, ví dụ 08:30.' });
      else need('startTime', 'startTime', !!st, 'Vui lòng nhập giờ bắt đầu.');
      if (et === null) res.errors.push({ field: 'endTime', text: 'Giờ không hợp lệ, ví dụ 11:00.' });
      else need('endTime', 'endTime', !!et, 'Vui lòng nhập giờ kết thúc.');
      if (multi) need('endDate', 'endDate', !!ed, 'Vui lòng chọn ngày kết thúc.');
      if (sd && st) res.start = toMs(sd, st);
      if (ed && et) res.end = toMs(ed, et);
      var legacyEqual = state.original && res.start === state.original.start && res.end === state.original.end;
      if (res.start !== null && res.end !== null && res.end <= res.start && !legacyEqual) {
        if (multi && ed < sd) res.errors.push({ field: 'endDate', text: 'Ngày kết thúc phải sau hoặc cùng ngày bắt đầu.' });
        else res.errors.push({ field: 'endTime', text: multi ? 'Thời điểm kết thúc phải sau thời điểm bắt đầu.' : 'Giờ kết thúc phải sau giờ bắt đầu.' });
      }
      var now = vnNowMs();
      if (res.start !== null && !state.past && !state.editing && res.start < now) {
        res.errors.push({ field: 'startDate', text: 'Ngày giờ bắt đầu không được ở trong quá khứ.' });
      }
      if (state.past && res.end !== null && res.end > now) {
        res.errors.push({ field: multi ? 'endDate' : 'endTime', text: 'Sự kiện đã tổ chức thì thời gian kết thúc không được ở tương lai.' });
      }
      // Chỉ nhắc, vẫn cho lưu
      if (res.start !== null && res.end !== null && res.end > res.start) {
        if (st < '06:00') res.warns.push('Sự kiện bắt đầu trước 06:00, bạn kiểm tra lại giờ nhé.');
        if (et > '21:00') res.warns.push('Sự kiện kết thúc sau 21:00, bạn kiểm tra lại giờ nhé.');
        if (!multi && res.end - res.start > 12 * HOUR) res.warns.push('Sự kiện kéo dài hơn 12 giờ trong một ngày.');
      }
      if (state.past) return res;

      // Đăng ký
      if (el.openMode.value === 'now') res.open = now + MIN;     // +1 phút: server từ chối mốc mở "đã qua" nên không gửi đúng giờ hiện tại
      else {
        var ot = readTime(el.openTime);
        if (ot === null) res.errors.push({ field: 'openTime', text: 'Giờ mở đăng ký không hợp lệ, ví dụ 08:00.' });
        else if (isTouched('openDate') || isTouched('openTime')) {
          if (!el.openDate.value || !ot) res.errors.push({ field: 'openDate', text: 'Vui lòng chọn ngày và giờ mở đăng ký.' });
        }
        if (el.openDate.value && ot) res.open = toMs(el.openDate.value, ot);
        if (res.open !== null && !state.editing && res.open < now) res.errors.push({ field: 'openDate', text: 'Thời gian mở đăng ký không được ở trong quá khứ.' });
      }
      var mode = el.closeMode.value;
      if (mode === 'custom') {
        var ct = readTime(el.closeTime);
        if (ct === null) res.errors.push({ field: 'closeTime', text: 'Giờ đóng đăng ký không hợp lệ, ví dụ 17:00.' });
        else if (isTouched('closeDate') || isTouched('closeTime')) {
          if (!el.closeDate.value || !ct) res.errors.push({ field: 'closeDate', text: 'Vui lòng chọn ngày và giờ đóng đăng ký.' });
        }
        if (el.closeDate.value && ct) res.close = toMs(el.closeDate.value, ct);
        if (res.close !== null && !state.editing && res.close < now) res.errors.push({ field: 'closeDate', text: 'Thời gian đóng đăng ký không được ở trong quá khứ.' });
      } else if (res.start !== null) {
        res.close = res.start - (mode === 'hour' ? HOUR : mode === 'day' ? DAY : 0);
      }
      var regLegacy = state.original && res.open === state.original.open && res.close === state.original.close;
      if (res.open !== null && res.close !== null && res.close <= res.open && !regLegacy) {
        res.errors.push({ field: mode === 'custom' ? (el.closeDate.value ? 'closeTime' : 'closeDate') : 'closeDate', text: 'Đóng đăng ký phải sau thời gian mở đăng ký.' });
      }
      // Server chặn cả hai trường hợp dưới đây (admin_controller.create_event/update_event) nên form báo lỗi ngay, không cho lưu
      if (res.start !== null && res.close !== null && res.close > res.start) {
        res.errors.push({ field: mode === 'custom' ? (el.closeDate.value ? 'closeTime' : 'closeDate') : 'closeDate', text: 'Đăng ký phải đóng trước hoặc đúng lúc sự kiện bắt đầu.' });
      }
      if (res.start !== null && res.open !== null && res.open > res.start) {
        res.errors.push({ field: el.openMode.value === 'custom' ? (el.openDate.value ? 'openTime' : 'openDate') : 'openDate', text: 'Mở đăng ký phải trước hoặc đúng lúc sự kiện bắt đầu.' });
      }
      return res;
    }

    function setHidden(input, ms) {
      var value = ms === null ? '' : stamp(ms);
      if (input.value !== value) { input.value = value; input.dispatchEvent(new Event('change', { bubbles: true })); }
    }

    function render() {
      var r = compute();
      // ô ẩn gửi lên server
      setHidden(hidden.start, r.start);
      setHidden(hidden.end, r.end);
      setHidden(hidden.open, state.past ? null : r.open);
      setHidden(hidden.close, state.past ? null : r.close);
      // dòng tóm tắt
      if (r.start !== null && r.end !== null && r.end > r.start) {
        var multi = el.multi.checked;
        el.summary.textContent = multi
          ? 'Sự kiện: ' + vnWeekday(r.start) + ', ' + vnDate(r.start) + ' ' + fromMs(r.start).time + ' – ' + vnWeekday(r.end) + ', ' + vnDate(r.end) + ' ' + fromMs(r.end).time + ' (' + durationText(r.end - r.start) + ')'
          : 'Sự kiện: ' + vnWeekday(r.start) + ', ' + vnDate(r.start) + ', ' + fromMs(r.start).time + ' – ' + fromMs(r.end).time + ' (' + durationText(r.end - r.start) + ')';
      } else el.summary.textContent = 'Sự kiện: chưa đủ thông tin ngày giờ.';
      if (state.past) el.regSummary.textContent = '';
      else if (r.close !== null) {
        var from = el.openMode.value === 'now' ? 'từ bây giờ' : (r.open !== null ? 'từ ' + fromMs(r.open).time + ' ngày ' + vnDate(r.open) : 'từ (chưa chọn)');
        el.regSummary.textContent = 'Đăng ký: ' + from + ' đến ' + fromMs(r.close).time + ' ngày ' + vnDate(r.close);
      } else el.regSummary.textContent = 'Đăng ký: chưa đủ thông tin.';
      el.warn.textContent = r.warns.join(' ');
      el.regWarn.textContent = r.regWarns.join(' ');
      // lỗi dưới từng ô
      Object.keys(errors).forEach(function (key) { if (errors[key]) { errors[key].textContent = ''; } });
      Object.keys(el).forEach(function (key) { if (el[key] && el[key].removeAttribute && /^(startDate|startTime|endTime|endDate|openDate|openTime|closeDate|closeTime)$/.test(key)) el[key].removeAttribute('aria-invalid'); });
      var first = null;
      r.errors.forEach(function (e) {
        var box = errors[e.field];
        if (box) box.textContent = box.textContent ? box.textContent + ' ' + e.text : e.text;
        if (el[e.field]) { el[e.field].setAttribute('aria-invalid', 'true'); if (!first) first = el[e.field]; }
      });
      el.endDateWrap.hidden = !el.multi.checked;
      el.endDate.required = false;
      el.openCustom.hidden = el.openMode.value !== 'custom';
      el.closeCustom.hidden = el.closeMode.value !== 'custom';
      state.last = { result: r, firstInvalid: first };
      return r;
    }

    function normalise(input) {
      var parsed = parseTime(input.value);
      if (parsed) input.value = parsed;
    }

    // ---- sự kiện ----
    [el.startDate, el.endDate, el.openDate, el.closeDate].forEach(function (input) {
      input.addEventListener('input', function () { touch(input.id.replace(/^ev|^reg/, '').replace(/^./, function (c) { return c.toLowerCase(); })); render(); });
      input.addEventListener('change', render);
    });
    var names = new Map([[el.startTime, 'startTime'], [el.endTime, 'endTime'], [el.openTime, 'openTime'], [el.closeTime, 'closeTime'],
      [el.startDate, 'startDate'], [el.endDate, 'endDate'], [el.openDate, 'openDate'], [el.closeDate, 'closeDate']]);
    names.forEach(function (name, input) { input.addEventListener('blur', function () { touch(name); render(); }); });
    timeInputs.forEach(function (input) {
      input.addEventListener('input', render);
      input.addEventListener('change', function () { normalise(input); touch(names.get(input)); render(); });
      input.addEventListener('blur', function () { normalise(input); render(); });
      input.addEventListener('keydown', function (event) {
        if (event.key === 'Enter') { normalise(input); touch(names.get(input)); render(); event.preventDefault(); }   // Enter chốt giờ, không gửi form
      });
    });
    el.multi.addEventListener('change', function () {
      if (el.multi.checked && !el.endDate.value) el.endDate.value = el.startDate.value;
      render();
    });
    el.startDate.addEventListener('change', function () {
      if (!el.multi.checked) el.endDate.value = el.startDate.value;
      else if (el.endDate.value && el.endDate.value < el.startDate.value) el.endDate.value = el.startDate.value;
      render();
    });
    el.openMode.addEventListener('change', function () {
      if (el.openMode.value === 'custom' && !el.openDate.value) { var p = fromMs(vnNowMs() + MIN); el.openDate.value = p.date; el.openTime.value = p.time; }
      render();
    });
    el.closeMode.addEventListener('change', function () {
      if (el.closeMode.value === 'custom' && !el.closeDate.value) {
        var r = compute(), base = r.close !== null ? r.close : r.start;   // điền sẵn giờ đóng đang tự tính
        if (base !== null) { var p = fromMs(base); el.closeDate.value = p.date; el.closeTime.value = p.time; }
      }
      render();
    });

    function clearAll() {
      [el.startDate, el.endDate, el.openDate, el.closeDate, el.startTime, el.endTime, el.openTime, el.closeTime].forEach(function (i) { i.value = ''; });
      el.multi.checked = false;
      el.openMode.value = 'now';
      el.closeMode.value = 'start';
      state.touched = {}; state.showAll = false; state.original = null;
    }

    window.EventSchedule = {
      parseTime: parseTime,
      reset: function () { clearAll(); render(); },
      configure: function (opts) {
        state.past = !!opts.past; state.editing = !!opts.editing;
        el.regBox.hidden = state.past;
        render();
      },
      // Sửa sự kiện cũ: hiện đúng giờ đã lưu; đăng ký luôn ở "Chọn thời gian" để không đổi giờ đã lưu
      load: function (event) {
        clearAll();
        var s = event.ngay_bat_dau || '', e = event.ngay_ket_thuc || '';
        el.startDate.value = s.slice(0, 10); el.startTime.value = s.slice(11, 16);
        el.endTime.value = e.slice(11, 16);
        el.multi.checked = !!e && e.slice(0, 10) !== s.slice(0, 10);
        el.endDate.value = e.slice(0, 10);
        var o = event.thoi_gian_mo_dang_ky || '', c = event.thoi_gian_dong_dang_ky || '';
        el.openMode.value = 'custom'; el.closeMode.value = 'custom';
        el.openDate.value = o.slice(0, 10); el.openTime.value = o.slice(11, 16);
        el.closeDate.value = c.slice(0, 10); el.closeTime.value = c.slice(11, 16);
        state.editing = true;
        var r = compute();
        state.original = { start: r.start, end: r.end, open: r.open, close: r.close };
        render();
      },
      // Gọi lúc bấm Lưu: hiện mọi lỗi; false nếu còn lỗi chặn
      validate: function () {
        state.showAll = true;
        var r = render();
        if (r.errors.length) { var f = state.last.firstInvalid; if (f) f.focus(); return false; }
        return true;
      },
    };
    render();
    return window.EventSchedule;
  }

  window.EventScheduleHelpers = { parseTime: parseTime, toMs: toMs, fromMs: fromMs, durationText: durationText, vnWeekday: vnWeekday };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', build); else build();
})();
