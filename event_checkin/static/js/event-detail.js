// Trang chi tiết sự kiện: nút "Chia sẻ", thanh "Đăng ký tham gia" cố định trên điện thoại, và cột form dính khi cuộn (máy tính).
(function () {
  var status = document.getElementById('shareStatus');
  var button = document.getElementById('shareBtn');

  function say(text) {
    if (!status) return;
    status.textContent = text;
    window.setTimeout(function () { status.textContent = ''; }, 3000);
  }

  function copy(url) {
    if (navigator.clipboard && window.isSecureContext) {
      return navigator.clipboard.writeText(url);
    }
    return new Promise(function (resolve, reject) {
      var box = document.createElement('textarea');
      box.value = url;
      box.setAttribute('readonly', '');
      box.style.position = 'fixed';
      box.style.opacity = '0';
      document.body.appendChild(box);
      box.select();
      var ok = false;
      try { ok = document.execCommand('copy'); } catch (e) { ok = false; }
      document.body.removeChild(box);
      ok ? resolve() : reject(new Error('copy'));
    });
  }

  if (button) {
    // Màn hình cảm ứng (điện thoại/máy tính bảng) có hộp chia sẻ của hệ điều hành thì dùng; máy tính để bàn thì chép link.
    var touch = window.matchMedia && window.matchMedia('(pointer: coarse)').matches;
    button.addEventListener('click', function () {
      var url = button.dataset.url || window.location.href;
      if (touch && navigator.share) {
        navigator.share({ title: button.dataset.title, text: button.dataset.text, url: url }).catch(function () {});
        return;
      }
      copy(url).then(function () { say('Đã sao chép liên kết'); },
                     function () { window.prompt('Sao chép liên kết:', url); });
    });
  }

  // Thanh "Đăng ký tham gia" trên điện thoại: cuộn tới form, đặt con trỏ vào ô đầu tiên (nút cố định dưới màn hình trên điện thoại cũng vậy).
  var card = document.getElementById('registerCard');
  var form = document.getElementById('registerForm');
  if (card && form) {
    var reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    document.querySelectorAll('[data-register-cta]').forEach(function (link) {
      link.addEventListener('click', function (event) {
        event.preventDefault();
        card.scrollIntoView({ behavior: reduce ? 'auto' : 'smooth', block: 'start' });
        var first = document.getElementById('ma_cbsv');
        if (first) first.focus({ preventScroll: true });
      });
    });
    // Thanh cố định (chỉ hiện trên điện thoại): tự ẩn khi form đã hiện trên màn hình, và chừa chỗ cuối trang để không che nội dung
    var sticky = document.getElementById('regSticky');
    if (sticky && 'IntersectionObserver' in window) {
      new IntersectionObserver(function (entries) {
        var visible = entries[0].isIntersecting;
        sticky.classList.toggle('is-hidden', visible);
        document.body.classList.toggle('has-reg-sticky', !visible);
      }, { threshold: 0.15 }).observe(card);
    }
  }

  // Từ 1024px hai cột: cột nào NGẮN hơn thì dính theo khi cuộn (dưới header); cột ngắn mà cao hơn phần màn hình còn lại thì không dính.
  var left = document.getElementById('detailLeft');
  var aside = document.getElementById('detailAside');
  if (left && aside) {
    var wide = window.matchMedia('(min-width: 1024px)');
    var fit = function () {
      left.classList.remove('is-stuck');
      aside.classList.remove('is-stuck');
      if (!wide.matches) return;
      var header = document.querySelector('.site-header');
      var room = window.innerHeight - (header ? header.offsetHeight : 0) - 32;
      var shorter = left.offsetHeight < aside.offsetHeight ? left : aside;
      if (left.offsetHeight !== aside.offsetHeight && shorter.offsetHeight <= room) shorter.classList.add('is-stuck');
    };
    fit();
    window.addEventListener('resize', fit);
    window.addEventListener('load', fit);          // ảnh tải xong làm cột trái cao hơn
    if ('ResizeObserver' in window) {
      var sizes = [0, 0];
      var watch = new ResizeObserver(function () {
        var now = [left.offsetHeight, aside.offsetHeight];
        if (Math.abs(now[0] - sizes[0]) < 2 && Math.abs(now[1] - sizes[1]) < 2) return;
        sizes = now;
        window.requestAnimationFrame(fit);
      });
      watch.observe(left);
      watch.observe(aside);
    }
  }
})();
