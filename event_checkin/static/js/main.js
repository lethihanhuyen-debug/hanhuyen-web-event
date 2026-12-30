/* Hộp xác nhận CÓ Ô NHẬP (ô lý do, ô tích...). Trả về null nếu bấm hủy, ngược lại {tên ô: giá trị}.
   Dùng:  const values = await formDialog('Xóa ...?\nGhi chú', { fields: [
            { name: 'reason', type: 'textarea', label: 'Lý do (không bắt buộc)', maxLength: 500 },
            { name: 'block', type: 'checkbox', label: 'Chặn ...' } ], okText: 'Xóa', danger: true });
   Dòng bắt đầu bằng "⚠" được tô cảnh báo. */
window.formDialog = function (message, options) {
  const opts = Object.assign({ title: 'Xác nhận', okText: 'Đồng ý', danger: false, fields: [] }, options || {});
  opts.cancelText = opts.cancelText || (opts.danger ? 'Giữ lại' : 'Hủy');
  const lines = String(message || '').split('\n').map((line) => line.trim()).filter(Boolean);
  return new Promise((resolve) => {
    const dialog = document.createElement('dialog');
    dialog.className = 'app-dialog app-dialog--form';
    const form = document.createElement('form');
    form.method = 'dialog';
    form.className = 'app-dialog__body';
    const title = document.createElement('h2');
    title.className = 'app-dialog__title';
    title.textContent = opts.title;
    form.append(title);
    lines.forEach((line) => {
      const p = document.createElement('p');
      p.className = 'app-dialog__text' + (line.startsWith('⚠') ? ' app-dialog__text--warn' : '');
      p.textContent = line;
      form.append(p);
    });
    const inputs = {};
    opts.fields.forEach((field) => {
      const label = document.createElement('label');
      label.className = 'app-dialog__field' + (field.type === 'checkbox' ? ' app-dialog__field--check' : '');
      let input;
      if (field.type === 'textarea') {
        input = document.createElement('textarea');
        input.rows = 2;
      } else {
        input = document.createElement('input');
        input.type = field.type || 'text';
      }
      input.name = field.name;
      if (field.maxLength) input.maxLength = field.maxLength;
      if (field.placeholder) input.placeholder = field.placeholder;
      const text = document.createElement('span');
      text.textContent = field.label || '';
      if (field.type === 'checkbox') label.append(input, text); else label.append(text, input);
      form.append(label);
      inputs[field.name] = input;
    });
    const actions = document.createElement('div');
    actions.className = 'app-dialog__actions';
    const cancel = document.createElement('button');
    cancel.type = 'button';
    cancel.className = 'btn btn--ghost';
    cancel.textContent = opts.cancelText;
    const ok = document.createElement('button');
    ok.type = 'submit';
    ok.className = 'btn ' + (opts.danger ? 'btn--danger-solid' : 'btn--primary');
    ok.textContent = opts.okText;
    actions.append(cancel, ok);
    form.append(actions);
    dialog.append(form);
    document.body.append(dialog);

    let result = null;
    cancel.addEventListener('click', () => dialog.close());
    form.addEventListener('submit', () => {
      result = {};
      Object.entries(inputs).forEach(([name, input]) => { result[name] = input.type === 'checkbox' ? input.checked : input.value.trim(); });
    });
    dialog.addEventListener('click', (event) => { if (event.target === dialog) dialog.close(); });
    dialog.addEventListener('close', () => { dialog.remove(); resolve(result); });
    dialog.showModal();
    cancel.focus();
  });
};

/* Hộp xác nhận dùng chung: thay confirm() của trình duyệt, cùng giao diện với mọi hộp thoại khác.
   Dùng:  if (!await confirmAsync('Nội dung...')) return;   (trong hàm async). Trả về true/false như confirm().
   Dòng đầu của nội dung là câu hỏi, các dòng sau là ghi chú. Tên nút "đồng ý" suy ra từ câu hỏi. */
window.confirmAsync = function (message, options) {
  const text = String(message || '');
  const lines = text.split('\n').map((line) => line.trim()).filter(Boolean);
  const first = lines[0] || '';
  const guess = [
    [/^Xóa/, 'Xóa', true],
    [/^(Hủy|Huỷ)/, 'Hủy kết quả', true],
    [/^Lọc trùng/, 'Lọc trùng', false],
    [/^Nhập/, 'Nhập', false],
    [/^Sẽ gửi/, 'Gửi', false],
    [/^Ẩn/, 'Ẩn', false],
    [/^Khôi phục/, 'Khôi phục', false],
    [/^Vị trí/, 'Lưu và áp dụng', false],
  ].find(([pattern]) => pattern.test(first));
  const opts = Object.assign(
    { title: 'Xác nhận', okText: guess ? guess[1] : 'Đồng ý', danger: guess ? guess[2] : false },
    options || {},
  );
  opts.cancelText = opts.cancelText || (opts.danger ? 'Giữ lại' : 'Hủy');

  if (typeof HTMLDialogElement === 'undefined') {
    return Promise.resolve(window.confirm(text));
  }
  return new Promise((resolve) => {
    const dialog = document.createElement('dialog');
    dialog.className = 'app-dialog';
    const body = document.createElement('div');
    body.className = 'app-dialog__body';
    const title = document.createElement('h2');
    title.className = 'app-dialog__title';
    title.textContent = opts.title;
    body.append(title);
    lines.forEach((line) => {
      const p = document.createElement('p');
      p.className = 'app-dialog__text';
      p.textContent = line;
      body.append(p);
    });
    const actions = document.createElement('div');
    actions.className = 'app-dialog__actions';
    const cancel = document.createElement('button');
    cancel.type = 'button';
    cancel.className = 'btn btn--ghost';
    cancel.textContent = opts.cancelText;
    const ok = document.createElement('button');
    ok.type = 'button';
    ok.className = 'btn ' + (opts.danger ? 'btn--danger-solid' : 'btn--primary');
    ok.textContent = opts.okText;
    actions.append(cancel, ok);
    body.append(actions);
    dialog.append(body);
    document.body.append(dialog);

    let result = false;
    cancel.addEventListener('click', () => dialog.close());
    ok.addEventListener('click', () => { result = true; dialog.close(); });
    dialog.addEventListener('click', (event) => { if (event.target === dialog) dialog.close(); });  // bấm ra ngoài = hủy
    dialog.addEventListener('close', () => { dialog.remove(); resolve(result); });
    dialog.showModal();
    (opts.danger ? cancel : ok).focus();
  });
};

/* Hộp xem nội dung dài, chỉ có nút Đóng (vd. câu hỏi đăng ký). Nội dung gán bằng textContent (không chèn HTML),
   giữ nguyên xuống dòng.  Dùng:  window.infoDialog('Tiêu đề', 'Nội dung...') */
window.infoDialog = function (title, text) {
  if (typeof HTMLDialogElement === 'undefined') {
    window.alert(String(title || '') + '\n\n' + String(text || ''));
    return Promise.resolve();
  }
  return new Promise((resolve) => {
    const dialog = document.createElement('dialog');
    dialog.className = 'app-dialog app-dialog--wide';
    const body = document.createElement('div');
    body.className = 'app-dialog__body';
    const heading = document.createElement('h2');
    heading.className = 'app-dialog__title';
    heading.textContent = String(title || '');
    const content = document.createElement('p');
    content.className = 'app-dialog__text app-dialog__text--pre';
    content.textContent = String(text || '');
    const actions = document.createElement('div');
    actions.className = 'app-dialog__actions';
    const close = document.createElement('button');
    close.type = 'button';
    close.className = 'btn btn--primary';
    close.textContent = 'Đóng';
    actions.append(close);
    body.append(heading, content, actions);
    dialog.append(body);
    document.body.append(dialog);
    close.addEventListener('click', () => dialog.close());
    dialog.addEventListener('click', (event) => { if (event.target === dialog) dialog.close(); });
    dialog.addEventListener('close', () => { dialog.remove(); resolve(); });
    dialog.showModal();
    close.focus();
  });
};

/* Gọi API có xử lý lỗi CHUNG -- dùng thay cho fetch() ở các trang admin/staff (trả Response như fetch, nơi gọi vẫn tự
   đọc .json()/.blob()):
   - 401 (hết phiên/bị khóa): hộp "Phiên đăng nhập đã hết..." rồi chuyển về /admin/login?next=<trang hiện tại>.
     Promise KHÔNG trả về nữa, nên đoạn code gọi dừng luôn (không chạy tiếp với dữ liệu lỗi).
   - Lỗi khác (403 không đủ quyền, 400/404/409, 5xx, mất kết nối): hộp thông báo kèm message từ server, để lỗi không bao giờ
     bị nuốt âm thầm. Dùng window.apiFetchQuiet (= apiFetch với notify:false) ở nơi đã tự hiện đúng message đó ở chỗ người
     dùng nhìn thấy, tránh hiện hai lần. 401 thì LUÔN xử lý chung. */
(function () {
  let sessionExpiredShown = false;
  let errorDialogOpen = false;

  function sessionExpired() {
    if (!sessionExpiredShown) {
      sessionExpiredShown = true;
      const next = encodeURIComponent(window.location.pathname + window.location.search);
      const go = () => { window.location.href = '/admin/login?next=' + next; };
      Promise.resolve(window.infoDialog('Phiên đăng nhập đã hết', 'Phiên đăng nhập đã hết, vui lòng đăng nhập lại.')).then(go, go);
    }
    return new Promise(() => {});
  }

  async function errorMessage(response) {
    try {
      const data = await response.clone().json();
      if (data && data.message) return String(data.message);
    } catch (error) { /* phản hồi không phải JSON (vd. trang lỗi 500) -> dùng câu mặc định bên dưới */ }
    if (response.status === 403) return 'Bạn không có quyền thực hiện thao tác này.';
    if (response.status === 404) return 'Không tìm thấy dữ liệu yêu cầu.';
    if (response.status >= 500) return 'Máy chủ gặp lỗi, vui lòng thử lại sau.';
    return 'Không thực hiện được yêu cầu (mã lỗi ' + response.status + ').';
  }

  async function notifyError(title, text) {
    if (errorDialogOpen) return;
    errorDialogOpen = true;
    try { await window.infoDialog(title, text); } finally { errorDialogOpen = false; }
  }

  window.apiFetch = async function (url, options) {
    const settings = Object.assign({}, options);
    const notify = settings.notify !== false;
    delete settings.notify;
    // Trang có <meta name="csrf-token"> (trang quản trị sự kiện / câu hỏi chung): request ghi gửi kèm mã chống CSRF
    const csrfMeta = document.querySelector('meta[name="csrf-token"]');
    if (csrfMeta && !/^(GET|HEAD|OPTIONS)$/i.test(settings.method || 'GET')) {
      const headers = new Headers(settings.headers || {});
      if (!headers.has('X-CSRF-Token')) headers.set('X-CSRF-Token', csrfMeta.content);
      settings.headers = headers;
    }
    let response;
    try {
      response = await fetch(url, settings);
    } catch (error) {
      if (notify) notifyError('Không kết nối được máy chủ', 'Không kết nối được máy chủ, vui lòng kiểm tra mạng rồi thử lại.');
      throw error;
    }
    if (response.status === 401) return sessionExpired();
    if (!response.ok && notify) {
      const text = await errorMessage(response);
      notifyError(response.status === 403 ? 'Không có quyền' : 'Không thực hiện được', text);
    }
    return response;
  };

  window.apiFetchQuiet = function (url, options) {
    return window.apiFetch(url, Object.assign({}, options, { notify: false }));
  };
})();

window.appUtils = {
  formatDateTimeVN(dateTimeString) {
    if (!dateTimeString) return '';
    const date = new Date(dateTimeString);
    if (Number.isNaN(date.getTime())) return dateTimeString;
    const pad = (n) => String(n).padStart(2, '0');
    // chuẩn hiển thị: dd/mm/yyyy hh:mm
    return `${pad(date.getDate())}/${pad(date.getMonth() + 1)}/${date.getFullYear()} ${pad(date.getHours())}:${pad(date.getMinutes())}`;
  },

  // Thẻ sự kiện/card admin mờ dần + trượt lên khi cuộn tới (thay vì chạy ngay
  // lúc tải trang) -- gọi lại hàm này sau khi thêm HTML mới vào DOM (ví dụ
  // "Xem thêm" hoặc kết quả tìm kiếm) để quan sát luôn các thẻ vừa chèn.
  observeReveal(root) {
    const scope = root || document;
    const targets = scope.querySelectorAll('.event-card:not(.is-revealed), .admin-event-card:not(.is-revealed)');
    if (!targets.length) return;

    if (!('IntersectionObserver' in window)) {
      targets.forEach((el) => el.classList.add('is-revealed'));
      return;
    }

    const observer = new IntersectionObserver((entries) => {
      entries.forEach((entry) => {
        if (!entry.isIntersecting) return;
        entry.target.classList.add('is-revealed');
        observer.unobserve(entry.target);
      });
    }, { threshold: 0.12, rootMargin: '0px 0px -40px 0px' });

    targets.forEach((el) => observer.observe(el));
  },
};

document.addEventListener('DOMContentLoaded', () => window.appUtils.observeReveal());

// Header: đổ bóng khi cuộn trang + menu dạng hamburger trên mobile.
(function () {
  const header = document.getElementById('siteHeader');
  const SCROLL_THRESHOLD = 20;

  function updateHeaderOnScroll() {
    if (!header) return;
    header.classList.toggle('is-scrolled', window.scrollY > SCROLL_THRESHOLD);
  }
  window.addEventListener('scroll', updateHeaderOnScroll, { passive: true });
  updateHeaderOnScroll();

  const navToggle = document.getElementById('navToggle');
  const primaryNav = document.getElementById('primaryNav');
  const navOverlay = document.getElementById('navOverlay');
  if (!navToggle || !primaryNav || !navOverlay) return;

  function openMobileNav() {
    primaryNav.classList.add('is-open');
    navOverlay.classList.add('is-visible');
    navToggle.setAttribute('aria-expanded', 'true');
    navToggle.setAttribute('aria-label', 'Đóng menu điều hướng');
    document.body.style.overflow = 'hidden';
  }
  function closeMobileNav() {
    primaryNav.classList.remove('is-open');
    navOverlay.classList.remove('is-visible');
    navToggle.setAttribute('aria-expanded', 'false');
    navToggle.setAttribute('aria-label', 'Mở menu điều hướng');
    document.body.style.overflow = '';
  }

  navToggle.addEventListener('click', () => {
    const isOpen = navToggle.getAttribute('aria-expanded') === 'true';
    if (isOpen) closeMobileNav(); else openMobileNav();
  });
  navOverlay.addEventListener('click', closeMobileNav);
  const navClose = document.getElementById('navClose');
  if (navClose) navClose.addEventListener('click', closeMobileNav);
  primaryNav.querySelectorAll('a').forEach((link) => {
    link.addEventListener('click', closeMobileNav);
  });
  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape') closeMobileNav();
  });
  window.addEventListener('resize', () => {
    if (window.innerWidth > 960) closeMobileNav();  // cùng điểm gãy 960px với CSS
  });
})();

// Đăng xuất (icon ở góc phải header): hỏi xác nhận rồi gọi API đăng xuất sẵn có
document.addEventListener('DOMContentLoaded', () => {
  const logoutButton = document.querySelector('[data-admin-logout]');
  if (!logoutButton) return;
  logoutButton.addEventListener('click', async () => {
    if (!await confirmAsync('Đăng xuất khỏi trang quản trị?')) return;
    logoutButton.disabled = true;
    try {
      await fetch('/api/admin/logout', { method: 'POST', credentials: 'same-origin', cache: 'no-store' });
    } finally {
      window.location.replace('/');
    }
  });
});

document.addEventListener('DOMContentLoaded', () => {
  if (!document.getElementById('donViList')) return;

  const donViForm = document.getElementById('donViForm');
  const donViId = document.getElementById('donViId');
  const donViName = document.getElementById('donViName');
  const donViActive = document.getElementById('donViActive');
  const donViMessage = document.getElementById('donViMessage');
  const donViList = document.getElementById('donViList');
  const resetDonViForm = document.getElementById('resetDonViForm');
  const donViBulkToolbar = document.getElementById('donViBulkToolbar');
  const donViBulkCount = document.getElementById('donViBulkCount');
  const donViBulkHide = document.getElementById('donViBulkHide');
  const donViBulkShow = document.getElementById('donViBulkShow');
  const donViBulkDelete = document.getElementById('donViBulkDelete');
  const donViBulkCancel = document.getElementById('donViBulkCancel');

  let donViItems = [];
  let bulkMode = false;
  let selectedIds = new Set();
  let openRowMenu = null;

  function closeRowMenu() {
    if (!openRowMenu) return;
    openRowMenu.menu.hidden = true;
    openRowMenu.toggleButton.setAttribute('aria-expanded', 'false');
    openRowMenu = null;
  }

  document.addEventListener('click', (event) => {
    if (openRowMenu && !openRowMenu.toggleButton.parentElement.contains(event.target)) {
      closeRowMenu();
    }
  });

  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape') {
      closeRowMenu();
    }
  });

  function showDonViMessage(text, type = 'success') {
    donViMessage.hidden = false;
    donViMessage.className = `message message--${type}`;
    donViMessage.textContent = text;
  }

  function resetForm() {
    donViId.value = '';
    donViName.value = '';
    donViActive.checked = true;
    donViName.focus();
  }

  async function requestJson(url, options = {}) {
    const response = await apiFetchQuiet(url, {
      headers: { 'Content-Type': 'application/json', ...(options.headers || {}) },
      ...options,
    });
    const data = await response.json();
    if (!data.success) {
      throw new Error(data.message || 'Không thể xử lý yêu cầu.');
    }
    return data;
  }

  function renderDonVi(items) {
    donViItems = items;
    closeRowMenu();

    if (!items.length) {
      donViList.innerHTML = '<p class="muted">Chưa có đơn vị nào.</p>';
      donViBulkToolbar.hidden = true;
      return;
    }

    if (bulkMode) {
      donViList.innerHTML = items.map((item) => `
        <div class="admin-data-item admin-data-item--bulk" data-id="${item.id}">
          <label class="admin-data-item__check">
            <input type="checkbox" data-bulk-checkbox ${selectedIds.has(item.id) ? 'checked' : ''}>
          </label>
          <div>
            <strong>${escapeHtml(item.ten_don_vi)}</strong>
            <span>${item.is_active ? 'Đang sử dụng' : 'Đã ẩn'}</span>
          </div>
        </div>
      `).join('');
      bindBulkCheckboxes();
      updateBulkToolbar();
      return;
    }

    donViBulkToolbar.hidden = true;
    donViList.innerHTML = items.map((item) => `
      <div class="admin-data-item" data-id="${item.id}">
        <div>
          <strong>${escapeHtml(item.ten_don_vi)}</strong>
          <span>${item.is_active ? 'Đang sử dụng' : 'Đã ẩn'}</span>
        </div>
        <div class="admin-data-actions admin-data-menu-wrap">
          <button class="btn btn--ghost btn--sm" type="button" data-menu-toggle aria-haspopup="true" aria-expanded="false">⋯</button>
          <div class="admin-data-menu" hidden>
            <button class="admin-settings__item" type="button" data-menu-edit>Sửa</button>
            <button class="admin-settings__item" type="button" data-menu-toggle-active>${item.is_active ? 'Ẩn' : 'Hiện'}</button>
            <button class="admin-settings__item" type="button" data-menu-delete>Xóa</button>
            <button class="admin-settings__item" type="button" data-menu-bulk>Chọn nhiều</button>
          </div>
        </div>
      </div>
    `).join('');
    bindRowMenus();
  }

  function bindRowMenus() {
    donViList.querySelectorAll('[data-menu-toggle]').forEach((toggleButton) => {
      const rowMenu = toggleButton.nextElementSibling;
      toggleButton.addEventListener('click', (event) => {
        event.stopPropagation();
        const isOpen = !rowMenu.hidden;
        closeRowMenu();
        if (!isOpen) {
          // Định vị theo viewport (fixed) thay vì absolute trong item, để menu
          // không bị cắt bởi #donViList (khung danh sách có overflow-y cố định).
          const rect = toggleButton.getBoundingClientRect();
          rowMenu.style.position = 'fixed';
          rowMenu.style.left = 'auto';
          rowMenu.style.right = `${window.innerWidth - rect.right}px`;
          rowMenu.style.top = `${rect.bottom + 6}px`;
          rowMenu.hidden = false;
          // hết chỗ phía dưới thì mở lên trên nút ⋯
          const menuHeight = rowMenu.getBoundingClientRect().height;
          if (rect.bottom + 6 + menuHeight > window.innerHeight - 8) {
            rowMenu.style.top = `${Math.max(8, rect.top - menuHeight - 6)}px`;
          }
          toggleButton.setAttribute('aria-expanded', 'true');
          openRowMenu = { menu: rowMenu, toggleButton };
        }
      });
    });

    function findItem(button) {
      const row = button.closest('.admin-data-item');
      return donViItems.find((entry) => String(entry.id) === row.dataset.id);
    }

    donViList.querySelectorAll('[data-menu-edit]').forEach((menuButton) => {
      menuButton.addEventListener('click', () => {
        const item = findItem(menuButton);
        closeRowMenu();
        if (!item) return;
        donViId.value = item.id;
        donViName.value = item.ten_don_vi;
        donViActive.checked = item.is_active;
        donViName.focus();
      });
    });

    donViList.querySelectorAll('[data-menu-toggle-active]').forEach((menuButton) => {
      menuButton.addEventListener('click', async () => {
        const item = findItem(menuButton);
        closeRowMenu();
        if (!item) return;
        const willActivate = !item.is_active;
        const confirmText = willActivate ? 'Khôi phục đơn vị này?' : 'Ẩn đơn vị này?';
        if (!await confirmAsync(confirmText)) return;
        try {
          await requestJson(`/api/admin/don-vi/${item.id}`, {
            method: 'PATCH',
            body: JSON.stringify({ ten_don_vi: item.ten_don_vi, is_active: willActivate }),
          });
          showDonViMessage(willActivate ? 'Đã khôi phục đơn vị.' : 'Đã ẩn đơn vị.');
          loadDonVi();
        } catch (error) {
          showDonViMessage(error.message, 'error');
        }
      });
    });

    donViList.querySelectorAll('[data-menu-delete]').forEach((menuButton) => {
      menuButton.addEventListener('click', async () => {
        const item = findItem(menuButton);
        closeRowMenu();
        if (!item) return;
        if (!await confirmAsync(`Xóa vĩnh viễn đơn vị "${item.ten_don_vi}"? Hành động này không thể hoàn tác.`)) return;
        try {
          await requestJson(`/api/admin/don-vi/${item.id}`, { method: 'DELETE' });
          showDonViMessage('Đã xóa đơn vị.');
          loadDonVi();
        } catch (error) {
          showDonViMessage(error.message, 'error');
        }
      });
    });

    donViList.querySelectorAll('[data-menu-bulk]').forEach((menuButton) => {
      menuButton.addEventListener('click', () => {
        closeRowMenu();
        bulkMode = true;
        selectedIds.clear();
        renderDonVi(donViItems);
      });
    });
  }

  function bindBulkCheckboxes() {
    donViList.querySelectorAll('[data-bulk-checkbox]').forEach((checkbox) => {
      checkbox.addEventListener('change', () => {
        const row = checkbox.closest('.admin-data-item');
        const id = Number(row.dataset.id);
        if (checkbox.checked) selectedIds.add(id); else selectedIds.delete(id);
        updateBulkToolbar();
      });
    });
  }

  function updateBulkToolbar() {
    donViBulkToolbar.hidden = false;
    donViBulkCount.textContent = `Đã chọn ${selectedIds.size} đơn vị`;
    const hasSelection = selectedIds.size > 0;
    donViBulkHide.disabled = !hasSelection;
    donViBulkShow.disabled = !hasSelection;
    donViBulkDelete.disabled = !hasSelection;
  }

  function exitBulkMode() {
    bulkMode = false;
    selectedIds.clear();
    renderDonVi(donViItems);
  }

  async function loadDonVi() {
    try {
      const data = await requestJson('/api/admin/don-vi');
      renderDonVi(data.data || []);
    } catch (error) {
      showDonViMessage(error.message, 'error');
    }
  }

  function escapeHtml(value) {
    return String(value || '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#039;');
  }

  if (resetDonViForm) {
    resetDonViForm.addEventListener('click', resetForm);
  }

  if (donViBulkCancel) {
    donViBulkCancel.addEventListener('click', exitBulkMode);
  }

  if (donViBulkHide) {
    donViBulkHide.addEventListener('click', async () => {
      if (!selectedIds.size) return;
      if (!await confirmAsync(`Ẩn ${selectedIds.size} đơn vị đã chọn?`)) return;
      try {
        await requestJson('/api/admin/don-vi/an-hang-loat', {
          method: 'POST',
          body: JSON.stringify({ ids: Array.from(selectedIds) }),
        });
        showDonViMessage('Đã ẩn các đơn vị đã chọn.');
        exitBulkMode();
        loadDonVi();
      } catch (error) {
        showDonViMessage(error.message, 'error');
      }
    });
  }

  if (donViBulkShow) {
    donViBulkShow.addEventListener('click', async () => {
      if (!selectedIds.size) return;
      if (!await confirmAsync(`Hiện ${selectedIds.size} đơn vị đã chọn?`)) return;
      try {
        await requestJson('/api/admin/don-vi/hien-hang-loat', {
          method: 'POST',
          body: JSON.stringify({ ids: Array.from(selectedIds) }),
        });
        showDonViMessage('Đã hiện các đơn vị đã chọn.');
        exitBulkMode();
        loadDonVi();
      } catch (error) {
        showDonViMessage(error.message, 'error');
      }
    });
  }

  if (donViBulkDelete) {
    donViBulkDelete.addEventListener('click', async () => {
      if (!selectedIds.size) return;
      if (!await confirmAsync(`Xóa vĩnh viễn ${selectedIds.size} đơn vị đã chọn? Hành động này không thể hoàn tác.`)) return;
      try {
        const result = await requestJson('/api/admin/don-vi/xoa-hang-loat', {
          method: 'POST',
          body: JSON.stringify({ ids: Array.from(selectedIds) }),
        });
        const { da_xoa, loi } = result.data;
        if (loi.length) {
          const chiTiet = loi.map((entry) => `${entry.ten_don_vi}: ${entry.ly_do}`).join('; ');
          showDonViMessage(`Đã xóa ${da_xoa.length} đơn vị. Không xóa được ${loi.length} đơn vị — ${chiTiet}`, 'error');
        } else {
          showDonViMessage(`Đã xóa ${da_xoa.length} đơn vị.`);
        }
        exitBulkMode();
        loadDonVi();
      } catch (error) {
        showDonViMessage(error.message, 'error');
      }
    });
  }

  loadDonVi();

  if (donViForm) {
    donViForm.addEventListener('submit', async (event) => {
      event.preventDefault();
      const id = donViId.value;
      const payload = {
        ten_don_vi: donViName.value.trim(),
        is_active: donViActive.checked,
      };
      try {
        await requestJson(id ? `/api/admin/don-vi/${id}` : '/api/admin/don-vi', {
          method: id ? 'PUT' : 'POST',
          body: JSON.stringify(payload),
        });
        showDonViMessage(id ? 'Đã cập nhật đơn vị.' : 'Đã thêm đơn vị.');
        resetForm();
        loadDonVi();
      } catch (error) {
        showDonViMessage(error.message, 'error');
      }
    });
  }
});


/* ==========================================================================
   Thành phần dùng chung cho các trang danh sách admin (bảng, chip, tìm kiếm, menu ⋯, tooltip).
   Mọi dữ liệu người dùng đều đi qua textContent (không dùng innerHTML) để tránh XSS.
   ========================================================================== */
window.listUi = (function () {
  const SVG_NS = 'http://www.w3.org/2000/svg';
  const ICONS = {
    check: ['M20 6 9 17l-5-5'],
    info: ['M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20Z', 'M12 16v-4', 'M12 8h.01'],
    more: ['M5 12h.01', 'M12 12h.01', 'M19 12h.01'],
  };

  function icon(name) {
    const svg = document.createElementNS(SVG_NS, 'svg');
    svg.setAttribute('viewBox', '0 0 24 24');
    svg.setAttribute('aria-hidden', 'true');
    (ICONS[name] || []).forEach((d) => {
      const path = document.createElementNS(SVG_NS, 'path');
      path.setAttribute('d', d);
      svg.appendChild(path);
    });
    return svg;
  }

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = text;
    return node;
  }

  // Bỏ dấu tiếng Việt + hoa thường để so khớp khi tìm kiếm
  function normalize(text) {
    return String(text == null ? '' : text)
      .normalize('NFD')
      .replace(/[\u0300-\u036f]/g, '')
      .toLowerCase()
      .replace(/đ/g, 'd')
      .trim();
  }

  // ---------- Tooltip dùng chung: [data-tip] (rê chuột hoặc focus bàn phím) ----------
  let tooltip = null;
  function tipNode() {
    if (!tooltip) {
      tooltip = el('div', 'app-tooltip');
      tooltip.id = 'appTooltip';
      tooltip.setAttribute('role', 'tooltip');
      tooltip.hidden = true;
      document.body.appendChild(tooltip);
    }
    return tooltip;
  }
  function showTip(target) {
    const text = target.getAttribute('data-tip');
    if (!text) return;
    const node = tipNode();
    node.textContent = text;
    node.hidden = false;
    target.setAttribute('aria-describedby', 'appTooltip');
    const rect = target.getBoundingClientRect();
    const box = node.getBoundingClientRect();
    let top = rect.top - box.height - 8;
    if (top < 8) top = rect.bottom + 8;
    let left = rect.left + rect.width / 2 - box.width / 2;
    left = Math.max(8, Math.min(left, window.innerWidth - box.width - 8));
    node.style.top = `${top}px`;
    node.style.left = `${left}px`;
  }
  function hideTip(target) {
    if (tooltip) tooltip.hidden = true;
    if (target) target.removeAttribute('aria-describedby');
  }
  document.addEventListener('mouseover', (event) => { const t = event.target.closest('[data-tip]'); if (t) showTip(t); });
  document.addEventListener('mouseout', (event) => { const t = event.target.closest('[data-tip]'); if (t) hideTip(t); });
  document.addEventListener('focusin', (event) => { const t = event.target.closest('[data-tip]'); if (t) showTip(t); });
  document.addEventListener('focusout', (event) => { const t = event.target.closest('[data-tip]'); if (t) hideTip(t); });
  document.addEventListener('keydown', (event) => { if (event.key === 'Escape') hideTip(null); });

  // Nút ⓘ có tooltip (rê chuột hoặc focus)
  function infoButton(text, label) {
    const button = el('button', 'info-btn');
    button.type = 'button';
    button.setAttribute('aria-label', label || 'Xem chi tiết');
    button.setAttribute('data-tip', text);
    button.appendChild(icon('info'));
    return button;
  }

  // ---------- Menu ⋯ ----------
  let open = null;  // { toggle, list }

  function closeMenu(returnFocus) {
    if (!open) return;
    open.list.hidden = true;
    open.toggle.setAttribute('aria-expanded', 'false');
    if (returnFocus) open.toggle.focus();
    open = null;
  }

  function placeMenu(toggle, list) {
    list.hidden = false;
    const rect = toggle.getBoundingClientRect();
    const box = list.getBoundingClientRect();
    let top = rect.bottom + 6;
    if (top + box.height > window.innerHeight - 8) top = Math.max(8, rect.top - box.height - 6);  // mở lên trên nếu hết chỗ phía dưới
    list.style.top = `${top}px`;
    list.style.left = 'auto';
    list.style.right = `${Math.max(8, window.innerWidth - rect.right)}px`;
  }

  function items(list) {
    return Array.from(list.querySelectorAll('[role="menuitem"]:not([disabled]):not([aria-disabled="true"])'));
  }

  function openMenu(toggle, list, focusFirst) {
    closeMenu(false);
    hideTip(null);
    placeMenu(toggle, list);
    toggle.setAttribute('aria-expanded', 'true');
    open = { toggle, list };
    if (focusFirst) {
      const first = items(list)[0];
      if (first) first.focus();
    }
  }

  // actions: [{ label, danger, disabled, title, href, onClick }]
  function rowMenu(label, actions) {
    const wrap = el('div', 'row-menu');
    const toggle = el('button', 'btn btn--ghost btn--icon btn--row row-menu__toggle');
    toggle.type = 'button';
    toggle.setAttribute('aria-haspopup', 'menu');
    toggle.setAttribute('aria-expanded', 'false');
    toggle.setAttribute('aria-label', label);
    toggle.appendChild(icon('more'));
    const list = el('div', 'row-menu__list');
    list.setAttribute('role', 'menu');
    list.hidden = true;
    actions.forEach((action) => {
      const node = action.href ? el('a', 'row-menu__item', action.label) : el('button', 'row-menu__item', action.label);
      if (action.href) node.href = action.href; else node.type = 'button';
      node.setAttribute('role', 'menuitem');
      node.tabIndex = -1;
      if (action.danger) node.classList.add('row-menu__item--danger');
      if (action.divider && list.childElementCount) node.classList.add('row-menu__item--divider');   // đường kẻ ngăn nhóm thao tác
      if (action.title) node.title = action.title;
      if (action.disabled) { node.setAttribute('aria-disabled', 'true'); if (!action.href) node.disabled = true; }
      node.addEventListener('click', (event) => {
        if (action.disabled) { event.preventDefault(); return; }
        closeMenu(false);
        if (action.onClick) action.onClick(event);
      });
      list.appendChild(node);
    });
    toggle.addEventListener('click', (event) => {
      event.stopPropagation();
      if (open && open.toggle === toggle) closeMenu(false); else openMenu(toggle, list, false);
    });
    toggle.addEventListener('keydown', (event) => {
      if (['ArrowDown', 'Enter', ' '].includes(event.key)) {
        event.preventDefault();
        event.stopPropagation();
        openMenu(toggle, list, true);
      }
    });
    list.addEventListener('keydown', (event) => {
      const nodes = items(list);
      const index = nodes.indexOf(document.activeElement);
      if (event.key === 'ArrowDown') { event.preventDefault(); nodes[(index + 1) % nodes.length].focus(); }
      else if (event.key === 'ArrowUp') { event.preventDefault(); nodes[(index - 1 + nodes.length) % nodes.length].focus(); }
      else if (event.key === 'Home') { event.preventDefault(); nodes[0].focus(); }
      else if (event.key === 'End') { event.preventDefault(); nodes[nodes.length - 1].focus(); }
      else if (event.key === 'Escape') { event.preventDefault(); event.stopPropagation(); closeMenu(true); }
      else if (event.key === 'Tab') { closeMenu(false); }
    });
    wrap.append(toggle, list);
    return wrap;
  }

  document.addEventListener('click', (event) => {
    if (open && !open.list.contains(event.target) && !open.toggle.contains(event.target)) closeMenu(false);
  });
  document.addEventListener('keydown', (event) => { if (event.key === 'Escape') closeMenu(true); });
  // Cuộn hoặc đổi cỡ cửa sổ: menu đi theo nút ⋯; chỉ đóng khi nút ⋯ đã ra khỏi màn hình
  function followToggle() {
    if (!open) return;
    const rect = open.toggle.getBoundingClientRect();
    if (rect.bottom < 0 || rect.top > window.innerHeight) closeMenu(false);
    else placeMenu(open.toggle, open.list);
  }
  window.addEventListener('resize', followToggle);
  window.addEventListener('scroll', followToggle, true);

  return { icon, el, normalize, infoButton, rowMenu, closeMenu };
})();


/* Ảnh sự kiện tải lỗi (404, file hỏng): đánh dấu .is-broken để CSS ẩn ảnh vỡ và hiện ô thay thế (xem _event_media.html).
   Xử lý cả ảnh đã lỗi TRƯỚC khi script này chạy (complete && naturalWidth === 0), ảnh lỗi muộn (sự kiện error, bắt ở giai
   đoạn capture vì error không nổi bọt) và thẻ nạp thêm bằng JS (MutationObserver). Bỏ qua ảnh mặc định (.event-media--default)
   và ảnh chi tiết (.event-media--detail). */
(function () {
  const SELECTOR = '.event-media:not(.event-media--default):not(.event-media--detail) > img.event-media__img';
  function mark(img) {
    const box = img.closest('.event-media');
    if (box) box.classList.add('is-broken');
  }
  function check(img) {
    if (img.complete && img.naturalWidth === 0 && img.getAttribute('src')) mark(img);
  }
  function scan(root) {
    if (!root || !root.querySelectorAll) return;
    if (root.matches && root.matches(SELECTOR)) check(root);
    root.querySelectorAll(SELECTOR).forEach(check);
  }
  document.addEventListener('error', (event) => {
    const img = event.target;
    if (img && img.tagName === 'IMG' && img.matches(SELECTOR)) mark(img);
  }, true);
  scan(document);
  window.addEventListener('load', () => scan(document));
  new MutationObserver((records) => records.forEach((record) => record.addedNodes.forEach((node) => {
    if (node.nodeType === 1) scan(node);
  }))).observe(document.documentElement, { childList: true, subtree: true });
})();
