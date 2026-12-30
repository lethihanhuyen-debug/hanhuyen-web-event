// Trình soạn "Chương trình" và "Câu hỏi riêng" trong form sự kiện (views/admin/index.html).
// Dữ liệu chỉ nằm trong form; được gửi cùng lần lưu sự kiện (server lưu chung 1 transaction).
(function () {
  var MAX_PROGRAM = 40, MAX_FAQ = 30;
  var programBox = document.getElementById('programRows');
  var faqBox = document.getElementById('faqRows');
  if (!programBox || !faqBox) return;
  var addProgram = document.getElementById('addProgramRow');
  var addFaq = document.getElementById('addFaqRow');
  var sharedSwitch = document.getElementById('useSharedFaq');
  var form = document.getElementById('eventForm');
  var multiDay = false;

  function el(tag, attrs, children) {
    var node = document.createElement(tag);
    Object.keys(attrs || {}).forEach(function (key) {
      if (key === 'text') node.textContent = attrs[key]; else node.setAttribute(key, attrs[key]);
    });
    (children || []).forEach(function (child) { node.appendChild(child); });
    return node;
  }

  function field(label, input, cls) {
    return el('label', { 'class': 'content-row__field ' + (cls || '') }, [el('span', { text: label }), input]);
  }

  function moveButtons(row, box) {
    function btn(text, label, handler) {
      var b = el('button', { type: 'button', 'class': 'btn btn--ghost btn--sm', 'aria-label': label, text: text });
      b.addEventListener('click', handler);
      return b;
    }
    return el('div', { 'class': 'content-row__tools' }, [
      btn('↑', 'Chuyển dòng lên', function () { if (row.previousElementSibling) box.insertBefore(row, row.previousElementSibling); refresh(); }),
      btn('↓', 'Chuyển dòng xuống', function () { if (row.nextElementSibling) box.insertBefore(row.nextElementSibling, row); refresh(); }),
      btn('Xóa', 'Xóa dòng này', function () { row.remove(); refresh(); }),
    ]);
  }

  function programRow(data) {
    var isNew = !data;
    data = data || {};
    var ngay = el('input', { type: 'date', name: 'ngay' });
    var start = el('input', { type: 'time', name: 'gio_bat_dau', required: '' });
    var end = el('input', { type: 'time', name: 'gio_ket_thuc' });
    var content = el('input', { type: 'text', name: 'noi_dung', maxlength: '300', placeholder: 'Nội dung', required: '' });
    var speaker = el('input', { type: 'text', name: 'dien_gia', maxlength: '150', placeholder: 'Diễn giả / phụ trách (không bắt buộc)' });
    ngay.value = data.ngay || ''; start.value = data.gio_bat_dau || ''; end.value = data.gio_ket_thuc || '';
    content.value = data.noi_dung || ''; speaker.value = data.dien_gia || '';
    if (isNew && !ngay.value && dayRange().multi) ngay.value = dayRange().start;   // dòng mới của sự kiện nhiều ngày: mặc định ngày đầu
    var row = el('div', { 'class': 'content-row content-row--program' }, [
      field('Ngày', ngay, 'js-day-field'), field('Bắt đầu', start), field('Kết thúc', end),
      field('Nội dung', content, 'content-row__wide'), field('Diễn giả', speaker, 'content-row__wide'),
    ]);
    row.appendChild(moveButtons(row, programBox));
    return row;
  }

  function faqRow(data) {
    data = data || {};
    var question = el('input', { type: 'text', name: 'cau_hoi', maxlength: '300', placeholder: 'Câu hỏi', required: '' });
    var answer = el('textarea', { name: 'tra_loi', rows: '3', maxlength: '2000', placeholder: 'Câu trả lời', required: '' });
    question.value = data.cau_hoi || ''; answer.value = data.tra_loi || '';
    var row = el('div', { 'class': 'content-row content-row--faq' }, [
      field('Câu hỏi', question, 'content-row__wide'), field('Trả lời', answer, 'content-row__wide'),
    ]);
    row.appendChild(moveButtons(row, faqBox));
    return row;
  }

  function dayRange() {
    var a = (form.ngay_bat_dau.value || '').slice(0, 10), b = (form.ngay_ket_thuc.value || '').slice(0, 10);
    return { start: a, end: b, multi: !!a && !!b && a !== b };
  }

  function refresh() {
    var range = dayRange();
    multiDay = range.multi;
    programBox.querySelectorAll('.js-day-field').forEach(function (cell) {
      cell.hidden = !multiDay;
      var input = cell.querySelector('input');
      input.required = multiDay;
      input.min = range.start; input.max = range.end;
    });
    addProgram.disabled = programBox.children.length >= MAX_PROGRAM;
    addFaq.disabled = faqBox.children.length >= MAX_FAQ;
  }

  function collect(box) {
    return Array.prototype.map.call(box.children, function (row) {
      var item = {};
      row.querySelectorAll('input, textarea').forEach(function (input) { item[input.name] = input.value.trim(); });
      return item;
    });
  }

  addProgram.addEventListener('click', function () { programBox.appendChild(programRow()); refresh(); });
  addFaq.addEventListener('click', function () { faqBox.appendChild(faqRow()); refresh(); });
  form.ngay_bat_dau.addEventListener('change', refresh);
  form.ngay_ket_thuc.addEventListener('change', refresh);

  window.EventContentEditor = {
    reset: function () { programBox.textContent = ''; faqBox.textContent = ''; sharedSwitch.checked = false; refresh(); },
    load: function (event) {
      programBox.textContent = ''; faqBox.textContent = '';
      (event.chuong_trinh || []).forEach(function (row) { programBox.appendChild(programRow(row)); });
      (event.faq_rieng || []).forEach(function (row) { faqBox.appendChild(faqRow(row)); });
      sharedSwitch.checked = !!event.dung_faq_chung;
      refresh();
    },
    refresh: refresh,
    // Thêm 3 trường vào payload gửi lên server (luôn gửi đủ, nên "xóa hết dòng" = gửi danh sách rỗng)
    fill: function (payload) {
      payload.chuong_trinh = collect(programBox);
      payload.faq_rieng = collect(faqBox);
      payload.dung_faq_chung = sharedSwitch.checked ? '1' : '0';
      return payload;
    },
  };
  refresh();
})();
