// Phiếu đăng ký có mã QR: dùng ở trang đăng ký (sau khi gửi thành công) và trang "Sự kiện của tôi".
(function () {
  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text) node.textContent = text;          // dữ liệu người dùng nhập: chỉ gán textContent, không dùng innerHTML
    return node;
  }

  function fileName(ticket) {
    return 'ma-qr-' + String(ticket.ma_cbsv).replace(/[^A-Za-z0-9_-]+/g, '_') + '.png';
  }

  // In / Lưu PDF: chép phiếu ra thẳng <body> rồi CSS in chỉ hiện bản chép đó (xem style.css, "Phiếu đăng ký")
  function print(card) {
    const root = el('div');
    root.id = 'ticketPrintRoot';
    const copy = card.cloneNode(true);
    copy.querySelectorAll('.ticket__actions').forEach((node) => node.remove());
    root.appendChild(copy);
    document.body.appendChild(root);
    document.body.classList.add('printing-ticket');
    const done = () => {
      document.body.classList.remove('printing-ticket');
      root.remove();
      window.removeEventListener('afterprint', done);
    };
    window.addEventListener('afterprint', done);
    window.print();
  }

  function render(ticket) {
    const card = el('section', 'ticket');
    card.setAttribute('aria-label', 'Phiếu đăng ký ' + ticket.ten_su_kien);
    card.tabIndex = -1;
    card.appendChild(el('h3', 'ticket__event', ticket.ten_su_kien));

    const list = el('dl', 'ticket__info');
    [['Họ tên', ticket.ho_ten], ['Mã CB/SV', ticket.ma_cbsv], ['Email', ticket.email], ['Đơn vị', ticket.don_vi],
     ['Thời gian', ticket.thoi_gian], ['Địa điểm', ticket.dia_diem]].forEach(([label, value]) => {
      if (!value) return;
      list.appendChild(el('dt', '', label));
      list.appendChild(el('dd', '', value));
    });
    card.appendChild(list);

    const image = el('img', 'ticket__qr');
    image.src = ticket.qr;
    image.alt = 'Mã QR check-in của ' + ticket.ho_ten;
    image.width = 240;
    image.height = 240;
    card.appendChild(image);
    card.appendChild(el('p', 'ticket__note', 'Hãy lưu lại mã QR này (tải về hoặc in) và mang đến để check-in.'));

    const actions = el('div', 'ticket__actions');
    const download = el('a', 'btn btn--primary', 'Tải mã QR');
    download.href = ticket.qr;
    download.download = fileName(ticket);
    const printButton = el('button', 'btn btn--outline', 'In / Lưu PDF');
    printButton.type = 'button';
    printButton.addEventListener('click', () => print(card));
    actions.append(download, printButton);
    card.appendChild(actions);
    return card;
  }

  window.EventTicket = { render };
})();
