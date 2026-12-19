/* Engine chung cho "Hiệu ứng theo mùa": vẽ hạt rơi/bay trên 1 canvas phủ toàn màn hình.
   Mỗi hiệu ứng là 1 file <tên>.json cùng thư mục (xem README.md) -- engine không biết gì về từng mùa cụ thể.
   Trang chủ: <script defer src=".../engine.js" data-khai-bao=".../giang-sinh.json">  (tự chạy)
   Trang quản trị ("Xem thử"): nạp không kèm data-khai-bao rồi gọi HieuUng.batDau(url) / HieuUng.dung(). */
(function () {
  'use strict';
  const giamChuyenDong = window.matchMedia('(prefers-reduced-motion: reduce)');
  const manHinhNho = window.matchMedia('(max-width: 768px)');
  const ngauNhien = (khoang) => khoang[0] + Math.random() * (khoang[1] - khoang[0]);

  let khaiBao = null;   // hiệu ứng đang được yêu cầu (đã tải JSON)
  let luot = 0;         // tăng mỗi lần batDau/dung: kết quả tải cũ về muộn thì bỏ
  let canvas = null;
  let ctx = null;
  let cacHat = [];
  let rong = 0;
  let cao = 0;
  let khungHinh = 0;    // id requestAnimationFrame, 0 = đang không chạy
  let lanTruoc = 0;

  /* Vẽ sẵn mỗi hình ra 1 ảnh nhỏ (tọa độ khai báo: -50..50), khi chạy chỉ việc dán -> nhẹ máy */
  function veHinh(hinh, coLonNhat, tiLe) {
    const anh = document.createElement('canvas');
    const canh = Math.max(1, Math.ceil(coLonNhat * tiLe));
    anh.width = anh.height = canh;
    const g = anh.getContext('2d');
    g.translate(canh / 2, canh / 2);
    g.scale(canh / 104, canh / 104);
    g.lineCap = g.lineJoin = 'round';
    hinh.lop.forEach((lop) => {
      const duong = new Path2D(lop.d);
      const soLap = lop.lap || 1;
      for (let i = 0; i < soLap; i += 1) {
        g.save();
        g.rotate((Math.PI * 2 * i) / soLap);
        if (lop.to) { g.fillStyle = lop.to; g.fill(duong); }
        if (lop.vien) { g.strokeStyle = lop.vien; g.lineWidth = lop.net || 2; g.stroke(duong); }
        g.restore();
      }
    });
    return anh;
  }

  function chonHinh(cacHinh) {
    let so = Math.random() * cacHinh.reduce((tong, h) => tong + (h.ty_le || 1), 0);
    return cacHinh.find((h) => (so -= h.ty_le || 1) < 0) || cacHinh[0];
  }

  function taoHat(hinh) {
    return {
      hinh,
      co: ngauNhien(hinh.kich_thuoc || khaiBao.kich_thuoc),
      x: Math.random() * rong,
      y: Math.random() * cao,
      tocDo: ngauNhien(khaiBao.toc_do),
      huong: Math.random() < 0.5 ? -1 : 1,     // chỉ dùng cho kiểu "bay"
      pha: Math.random() * Math.PI * 2,
      nhip: 0.6 + Math.random() * 0.8,
      goc: hinh.xoay === false ? 0 : Math.random() * Math.PI * 2,
      vanXoay: hinh.xoay === false ? 0 : (Math.random() * 2 - 1) * (khaiBao.xoay || 0),
      doMo: ngauNhien(khaiBao.do_mo || [0.6, 0.9]),
    };
  }

  function datKichThuoc() {
    const tiLe = Math.min(window.devicePixelRatio || 1, 2);
    rong = document.documentElement.clientWidth;   // không tính thanh cuộn dọc
    cao = window.innerHeight;
    canvas.width = Math.round(rong * tiLe);
    canvas.height = Math.round(cao * tiLe);
    ctx.setTransform(tiLe, 0, 0, tiLe, 0, 0);
    const can = manHinhNho.matches ? khaiBao.so_hat.dien_thoai : khaiBao.so_hat.may_tinh;
    while (cacHat.length < can) cacHat.push(taoHat(chonHinh(khaiBao.hinh)));
    cacHat.length = can;
  }

  function capNhat(hat, giay) {
    hat.pha += hat.nhip * giay;
    hat.goc += hat.vanXoay * giay;
    const le = hat.co;
    if (khaiBao.chuyen_dong === 'bay') {
      hat.x += hat.huong * hat.tocDo * giay;
      hat.y += Math.sin(hat.pha * 2) * (khaiBao.lac || 0) * giay;
      if (hat.x > rong + le) { hat.x = -le; hat.y = Math.random() * cao; }
      if (hat.x < -le) { hat.x = rong + le; hat.y = Math.random() * cao; }
    } else {
      hat.y += hat.tocDo * giay;
      hat.x += ((khaiBao.gio || 0) + Math.sin(hat.pha) * (khaiBao.lac || 0)) * giay;
      if (hat.y > cao + le) { hat.y = -le; hat.x = Math.random() * rong; }
      if (hat.x > rong + le) hat.x = -le;
      if (hat.x < -le) hat.x = rong + le;
    }
  }

  function ve(luc) {
    khungHinh = window.requestAnimationFrame(ve);
    const giay = Math.max(0, Math.min((luc - lanTruoc) / 1000, 0.05));  // chặn bước nhảy lớn khi máy giật
    lanTruoc = luc;
    ctx.clearRect(0, 0, rong, cao);
    cacHat.forEach((hat) => {
      capNhat(hat, giay);
      ctx.save();
      ctx.globalAlpha = hat.doMo;
      ctx.translate(hat.x, hat.y);
      ctx.rotate(hat.goc);
      if (hat.hinh.dap_canh) ctx.scale(0.55 + 0.45 * Math.abs(Math.sin(hat.pha * hat.hinh.dap_canh)), 1);
      ctx.drawImage(hat.hinh.anh, -hat.co / 2, -hat.co / 2, hat.co, hat.co);
      ctx.restore();
    });
  }

  function tamDung() {
    if (khungHinh) window.cancelAnimationFrame(khungHinh);
    khungHinh = 0;
  }

  function tiepTuc() {
    if (khungHinh || !canvas || document.hidden) return;
    lanTruoc = window.performance.now();
    khungHinh = window.requestAnimationFrame(ve);
  }

  function goBo() {
    tamDung();
    if (canvas) canvas.remove();
    canvas = ctx = null;
    cacHat = [];
  }

  function hien() {
    goBo();
    if (!khaiBao || giamChuyenDong.matches) return;
    const tiLe = Math.min(window.devicePixelRatio || 1, 2);
    khaiBao.hinh.forEach((h) => { h.anh = veHinh(h, (h.kich_thuoc || khaiBao.kich_thuoc)[1], tiLe); });
    canvas = document.createElement('canvas');
    canvas.className = 'hieu-ung-mua';
    canvas.setAttribute('aria-hidden', 'true');
    // position:fixed + pointer-events:none: không chặn bấm, không sinh thanh cuộn; z-index dưới header (100) và menu (90)
    canvas.style.cssText = 'position:fixed;left:0;top:0;width:100%;height:100%;pointer-events:none;z-index:50';
    document.body.appendChild(canvas);
    ctx = canvas.getContext('2d');
    datKichThuoc();
    tiepTuc();
  }

  async function batDau(url) {
    const cuaToi = ++luot;
    khaiBao = null;
    goBo();
    if (giamChuyenDong.matches) return false;
    const response = await fetch(url);
    if (!response.ok) throw new Error('Không tải được khai báo hiệu ứng (' + response.status + ').');
    const data = await response.json();
    if (cuaToi !== luot) return false;
    khaiBao = data;
    hien();
    return true;
  }

  function dung() {
    luot += 1;
    khaiBao = null;
    goBo();
  }

  document.addEventListener('visibilitychange', () => (document.hidden ? tamDung() : tiepTuc()));
  window.addEventListener('resize', () => { if (canvas) datKichThuoc(); });

  window.HieuUng = { batDau, dung, giamChuyenDong: () => giamChuyenDong.matches };

  const tuDong = document.currentScript && document.currentScript.dataset.khaiBao;
  const chay = () => batDau(tuDong).catch((error) => console.warn(error.message));
  // Người dùng bật/tắt "giảm chuyển động" khi trang đang mở
  giamChuyenDong.addEventListener('change', () => {
    if (giamChuyenDong.matches) dung(); else if (tuDong) chay();
  });
  if (tuDong) chay();
})();
