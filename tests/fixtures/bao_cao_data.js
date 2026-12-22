/* Dữ liệu MẪU cho test (đã ẩn danh: số liệu và người ký là giá trị giả, chỉ giữ cấu trúc như data.js cũ). */
window.REPORTS = {
  "2025-2026": {
    label: "Năm học 2025–2026",
    period: "01/10/2025 – 30/9/2026",
    org: "Trung tâm Thông tin, Thư viện và Bảo tàng",
    school: "Trường Đại học Khoa học Xã hội và Nhân văn, ĐHQG-HCM",
    date: "01/01/2000",
    signer: "Nguyễn Văn Mẫu",
    visits: [
      { key: "direct", label: "Trực tiếp tại thư viện", value: 155216 },
      { key: "online", label: "Trực tuyến", value: 18363 },
      { key: "museum", label: "Tham quan Phòng Truyền thống & bảo tàng", value: 4251 },
      { key: "ebook",  label: "Truy cập tài liệu điện tử", value: 237417, note: "trong đó 187.633 lượt xem toàn văn" }
    ],
    fulltext: 187633,
    services: 2115,
    trainingSessions: 5807,
    accounts: 6150,
    storageTB: 17,
    titles: [
      { group: "Phát triển", label: "Tài liệu truyền thống", value: 2375 },
      { group: "Phát triển", label: "Tài liệu điện tử (160 sách + 350 tạp chí)", value: 503 },
      { group: "Số hóa / tải", label: "Tải tài liệu", value: 2222 },
      { group: "Số hóa / tải", label: "Số hóa", value: 150 },
      { group: "Xử lý", label: "Xử lý tài liệu truyền thống", value: 1765 },
      { group: "Xử lý", label: "Xử lý tài liệu điện tử", value: 1699 }
    ],
    pages: [
      { label: "Xử lý tài liệu điện tử", value: 157666 },
      { label: "Tải tài liệu", value: 62228 },
      { label: "Số hóa", value: 54675 }
    ],
    copies: { acquired: 3833, processed: 3001 },
    ebooks: { books: 160, journals: 350 },
    inventory: 98292, preserved: 4752, artifacts: 35,
    partnerLibs: 8, deptsHandover: 8,
    publishing: [
      { label: "Nộp lưu chiểu", titles: 38, copies: 1246 },
      { label: "Bàn giao phát hành", titles: 37, copies: 7859 },
      { label: "Phát hành", titles: null, copies: 4141 }
    ],
    events: 29, eventAttendance: 14007, fanpage: 1.65,
    eventHighlights: ["Ngày hội Sách và Văn hóa đọc", "Cuộc thi “Bác Hồ trong trái tim tôi”", "Triển lãm / talkshow di sản", "Chào đón tân sinh viên", "Tập huấn năng lực số"],
    bookCabinets: { done: 20, titles: 3014, copies: 3202, valueMillion: 244, planned: 6 },
    tasks: [
      { id: 1, name: "Phát triển nguồn tài nguyên, nghiệp vụ và bảo tàng", short: "Tài nguyên & bảo tàng", done: 100 },
      { id: 2, name: "Dịch vụ, phục vụ người sử dụng, truyền thông và sự kiện", short: "Dịch vụ & sự kiện", done: 100 },
      { id: 3, name: "Chuyển đổi số, CNTT và cơ sở vật chất", short: "Chuyển đổi số & CSVC", done: 100 },
      { id: 4, name: "Xuất bản, phát hành tài liệu giảng dạy", short: "Xuất bản & phát hành", done: 100 },
      { id: 5, name: "Sở hữu trí tuệ, bảo đảm chất lượng và phục vụ cộng đồng", short: "SHTT & chất lượng", done: 100 }
    ],
    plan: {
      label: "Kế hoạch 2026–2027",
      start: "2026-10-01", end: "2027-09-30",
      milestones: [{ date: "2027-04-26", text: "Ngày Sở hữu trí tuệ thế giới" }],
      tasks: [
        { id: 1, target: 100, goal: "06 tủ sách", items: ["Hồ sơ đấu thầu mua sắm tài liệu; sưu tầm bộ sưu tập hiện vật", "Xây dựng tài nguyên giáo dục mở (OER)", "Xây dựng thêm 06 “Tủ sách yêu thương”", "Kiểm kê, xử lý kỹ thuật tài liệu bàn giao từ các đơn vị"] },
        { id: 2, target: 100, goal: "≥ 01 dịch vụ hỗ trợ nghiên cứu", items: ["Rà soát đề cương môn học, nâng chỉ số đáp ứng tài liệu", "Duy trì số hóa/tải & biên mục theo quy định bản quyền", "Phát triển ít nhất 01 dịch vụ hỗ trợ nghiên cứu", "Tăng cường hướng dẫn người dùng, truyền thông, sự kiện"] },
        { id: 3, target: 100, items: ["Triển khai chính thức L’ima (DRM) tích hợp DSpace", "Hoàn thiện website tiếng Anh; chuyển dữ liệu số hóa sang PDF/A", "“Không gian thực tế ảo & trải nghiệm di sản số”, camera IP bảo tàng", "Ứng dụng Event Check-in, liên thông dữ liệu bạn đọc với Sierra"] },
        { id: 4, target: 100, items: ["Biên tập, xuất bản tài liệu giảng dạy đã thẩm định", "Xét chọn đề cương biên soạn, biên dịch năm 2027", "Tái bản, lưu chiểu, phát hành; thanh quyết toán", "Triển khai Đề án tài liệu giảng dạy giai đoạn 2026–2030"] },
        { id: 5, target: 100, items: ["Rà soát văn bản về trích dẫn, chống đạo văn, thương hiệu", "Hưởng ứng Ngày Sở hữu trí tuệ thế giới 26/4/2027", "Giám sát tuân thủ SHTT; xử lý hồ sơ sử dụng thương hiệu", "Cung cấp minh chứng kiểm định, bảo đảm chất lượng"] }
      ]
    },
    assessment: {
      good: ["Được Ban Giám hiệu, Ban Giám đốc quan tâm chỉ đạo; các bộ phận phối hợp chặt chẽ", "Phần mềm nghiệp vụ và cơ sở dữ liệu vận hành ổn định"],
      hard: ["Khối lượng công việc lớn, đa lĩnh vực, nhiều cơ sở; phụ thuộc tiến độ phối hợp liên đơn vị", "Hạ tầng, không gian lưu trữ, số hóa & bảo quản còn hạn chế", "Một số tác giả chậm chỉnh sửa bản thảo; kinh phí chuyển đổi số hạn chế"],
      win:  ["Phát triển, xử lý, bảo quản tài nguyên; nâng cấp hạ tầng số, chuẩn hóa dữ liệu", "Số sự kiện, lượt tham gia và tương tác Fanpage (số mẫu)", "“Tủ sách yêu thương” lan tỏa tri thức tới trường học vùng sâu vùng xa"],
      propose: ["Bố trí kinh phí, đầu tư hạ tầng, dung lượng lưu trữ, thiết bị số hóa & bảo quản", "Tăng cường phối hợp với khoa/phòng/ban; đôn đốc tác giả, Nhà xuất bản, nhà in", "Quan tâm nhân sự & bồi dưỡng cho số hóa, CNTT, SHTT, kiểm tra trùng lặp, bảo tàng"]
    }
  }
};
