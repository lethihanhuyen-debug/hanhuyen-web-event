# Hướng dẫn admin: Check-in và gửi chứng chỉ

Tài liệu này dành cho cán bộ quản trị sự kiện. Mọi thao tác dưới đây cần **đăng nhập admin** trước.

## 1. Luồng làm việc

1. **Trong sự kiện:** người tham dự quét/nhập mã SV/CB ở trang **Check-in**. Màn hình báo
   *"Check-in thành công! Chứng chỉ sẽ được gửi qua email sau sự kiện."* — lúc này **chưa gửi email**.
2. **Sau sự kiện:** admin vào **Danh sách check-in**, kiểm tra, lọc trùng, xem trước chứng chỉ.
3. Admin bấm **Gửi chứng chỉ**. Hệ thống gửi lần lượt từng người, mỗi email cách nhau 2 giây.
4. Xử lý các dòng lỗi trong bảng **CẦN XỬ LÝ THỦ CÔNG**.

> Người tham dự phải **đăng ký sự kiện trên web** trước thì mới check-in được (họ tên và email lấy từ thông tin đăng ký).

## 2. Mở trang Danh sách check-in

- Trang **Quản trị** → nút **Danh sách check-in**, hoặc
- Trang chi tiết một sự kiện → nút xanh lá **Danh sách check-in**.

Chọn sự kiện ở ô **Sự kiện** dưới tiêu đề. Bốn ô số phía trên cho biết: đã check-in (số người), chưa gửi, đã gửi, lỗi.

**Lọc theo trạng thái** bằng các nút: Tất cả · Chưa gửi · Đã gửi · Lỗi · Trùng.

| Trạng thái | Ý nghĩa |
|---|---|
| Chưa gửi | Đã check-in, chưa gửi chứng chỉ |
| Đã gửi | Đã gửi email chứng chỉ thành công |
| Lỗi | Gửi không được — xem cột *Ghi chú lỗi* |
| Trùng | Lượt quét lặp lại của cùng một người — **không** được gửi |

Tên/email chữ mờ là thông tin tạm lấy theo đăng ký; sẽ được ghi chính thức khi gửi chứng chỉ.

## 3. Các nút thao tác

| Nút | Dùng khi |
|---|---|
| **Gửi chứng chỉ** | Gửi cho tất cả người đang *Chưa gửi*. Nếu đã tick chọn dòng, nút đổi thành **Gửi lại các dòng đã chọn** |
| **Lọc trùng** | Một người quét nhiều lần: giữ lần sớm nhất, các lần sau chuyển *Trùng* (không xóa) |
| **Thêm thủ công** | Thêm check-in cho người quên quét. Giờ mặc định là hiện tại, sửa được |
| **Xóa** | Xóa các dòng đã tick (check-in nhầm). Không hoàn tác được |
| **Tải file về** | Xuất Excel đúng danh sách đang hiển thị (theo bộ lọc) |

Không cần bấm **Lọc trùng** trước khi gửi: mỗi mã chỉ được gửi một lần trong mỗi đợt.

### Nhập cả danh sách check-in từ file Excel

Bấm **Thêm thủ công** (hoặc nút tròn xanh **+** cạnh bộ lọc) → phần **Nhập cả danh sách từ file Excel**:

1. Bấm **Tải file mẫu** để có đúng định dạng: cột **Mã CB/SV** (bắt buộc) và **Thời gian check-in** (`dd/MM/yyyy HH:mm`, giờ Việt Nam; để trống = giờ lúc nhập).
2. Bấm **+ Chọn file Excel** (.xlsx) — chọn được **nhiều file một lúc** (tối đa 20), bấm lại để thêm file. Chọn nhầm thì bấm **✕** cạnh tên file để bỏ ra.
3. Bấm **Kiểm tra file**. Hệ thống báo số dòng hợp lệ và liệt kê dòng lỗi kèm tên file, số dòng, lý do (thiếu mã, chưa đăng ký sự kiện, giờ sai định dạng hoặc ở tương lai…). Bước này **chưa lưu gì**.
4. Bấm **Nhập N dòng** để đưa các dòng hợp lệ vào danh sách (trạng thái *Chưa gửi*); dòng lỗi bị bỏ qua. **Nhập file không gửi email** — vẫn bấm Lọc trùng rồi Gửi chứng chỉ như bình thường.

Lưu ý: để cột mã ở dạng **Text** trong Excel, nếu không mã bắt đầu bằng số 0 sẽ bị mất số 0. Mã lặp lại hoặc đã check-in trước vẫn được nhập — bấm **Lọc trùng** sau đó. File `.xls` cũ: mở bằng Excel rồi lưu lại dạng `.xlsx`. Tối đa 20 file, 5MB mỗi file, tổng 5.000 dòng mỗi lần.

## 4. Xem trước và chỉnh chứng chỉ

**Chỉnh cho cả sự kiện** (áp dụng cho mọi chứng chỉ): bấm **Chỉnh mẫu chứng chỉ**.
- Bấm tên trường bên trái để thêm (Họ tên, Mã CB/SV, Đơn vị, Ngày cấp, Mã chứng nhận, Tên sự kiện), kéo thả để đặt vị trí. Trường mới mặc định **căn trái**.
- Thanh công cụ của trường: cỡ chữ, màu, căn lề, đậm, font riêng, **Rộng tối đa** (tên dài sẽ tự thu nhỏ cho vừa).
- **Xem trước bản thật**: xem đúng chứng chỉ sẽ gửi đi, chưa cần lưu.
- **Lưu** để áp dụng. **Khôi phục mặc định** để bỏ thay đổi chưa lưu.
- Trường nào xóa khỏi trình thiết kế sẽ **không** được in lên chứng chỉ.

**Chỉnh cho từng người** (tên quá dài, sai dấu): bấm **Xem trước** ở dòng của người đó → sửa ô họ tên → **Xem lại** → **Lưu**. Bảng hiện dòng *"In: …"*. Bấm **Khôi phục mặc định** để dùng lại tên gốc.

Chứng chỉ gửi thật luôn dùng đúng cấu hình và tên đã lưu ở bước này.

## 5. Gửi chứng chỉ

1. Bấm **Gửi chứng chỉ** → hộp thoại *"Sẽ gửi chứng chỉ cho N người. Tiếp tục?"* → **OK**.
2. Khung theo dõi hiện:
   - Thanh tiến độ **"Đã gửi X / N — Lỗi: Y"**
   - Dòng vàng **"Đang gửi tới: <mã> — <họ tên>"**
   - **Nhật ký gửi**: thời gian, mã, họ tên, email, kết quả ✓ / ✗ kèm lý do
3. Việc gửi chạy trên máy chủ: **đóng tab vẫn gửi tiếp**, mở lại trang sẽ thấy tiến độ. Trong lúc gửi, nút Gửi bị khóa.
4. Xong đợt sẽ có dòng tổng kết số thành công / lỗi.

Email gửi đi ghi họ tên, tên sự kiện và **giờ check-in** của người đó (không phải giờ gửi), kèm file chứng chỉ PDF, một đường dẫn **Tải chứng nhận** và một đường dẫn **Xác minh chứng nhận**. Hai đường dẫn này là riêng của từng người (dạng `/c/…` và `/verify/t/…`, không đoán được từ mã chứng nhận); nhắc người nhận không chia sẻ.

- Trang xác minh công khai chỉ hiện họ tên, tên sự kiện, ngày cấp và trạng thái; không hiện email, mã CB/SV, đơn vị.
- **Thư gửi trước 11/2026** có đường dẫn cũ theo mã chứng nhận. Đường dẫn cũ vẫn mở được trang xác minh, nhưng muốn tải file thì người nhận phải nhập đúng **mã CB/SV** của mình (sai quá 5 lần trong 15 phút sẽ bị chặn tạm). Người nhận vẫn còn file PDF đính kèm trong thư cũ. Cần đường dẫn mới thì bấm **Gửi lại** cho người đó.
- Admin xem/tải chứng chỉ trong trang quản trị như cũ; tài khoản nhân viên check-in (staff) không xem/tải được chứng chỉ.

Nếu máy chủ bị khởi động lại giữa chừng: người chưa gửi vẫn ở trạng thái *Chưa gửi* — chỉ cần bấm **Gửi chứng chỉ** lần nữa, người đã nhận sẽ không bị gửi lại.

## 6. Xử lý dòng lỗi

Sau khi gửi, các dòng lỗi hiện trong bảng viền đỏ **CẦN XỬ LÝ THỦ CÔNG** (dòng đã gửi thành công không hiện ở đây).

| Lý do lỗi thường gặp | Cách xử lý |
|---|---|
| Không tìm thấy mã … | Mã bị quét/nhập sai → sửa ô **Mã CB/SV** |
| Thiếu email người nhận | Nhập email vào ô **Email** |
| Email không hợp lệ | Sửa lại email |
| Lỗi gửi email: … | Lỗi máy chủ thư — thử gửi lại sau; nếu vẫn lỗi, báo bộ phận IT |
| Lỗi tạo chứng chỉ: … | Kiểm tra mẫu chứng chỉ của sự kiện |

Sửa xong bấm **Lưu & gửi lại** ở dòng đó. Bấm **Tải danh sách lỗi** để xuất Excel các dòng lỗi.

## 7. Gửi lại khi sinh viên báo không nhận được email

- **Một người:** bấm **Gửi lại** ở dòng của người đó. Hộp thoại hỏi *"Người này đã được gửi X lần, gửi lại?"* và cho **sửa email nhận** (khi sinh viên báo email khác) → **Gửi lại**.
- **Nhiều người:** tick chọn các dòng → bấm **Gửi lại các dòng đã chọn**. Dòng *Trùng* được bỏ qua.

Mỗi lần gửi lại, cột *Số lần gửi* tăng thêm 1. Nên nhắc sinh viên kiểm tra cả thư mục **Spam/Quảng cáo**.

## 8. Quay số may mắn

Quay số ngay trên hệ thống. Danh sách quay lấy từ những người **đã check-in** của sự kiện: mỗi mã CB/SV chỉ có **1 suất** dù quét nhiều lần, và người gửi chứng chỉ lỗi vẫn được quay (lỗi email không liên quan đến việc có mặt).

**Vào trang:** menu **Quay số may mắn** (thanh trên cùng) → danh sách các sự kiện đã thiết lập.

### 8.1. Thiết lập một sự kiện
1. Bấm **+ Thiết lập sự kiện mới**, **chọn sự kiện** (chỉ hiện sự kiện chưa thiết lập). Sự kiện không đổi được sau khi đã lưu.
2. **Tuỳ chọn:** *Cho phép một người trúng nhiều giải* (mặc định tắt: người đã trúng bị loại khỏi các lượt sau).
3. **Hình nền:** bấm **Chọn hình mới**. Kích thước khuyến nghị **2560 × 1440 px (16:9)**, JPG/PNG/WEBP, tối đa 5MB. Ảnh khác tỉ lệ sẽ tự co/cắt giữa cho vừa khung, không méo. Nên để trống vùng giữa ảnh để mã hiện rõ. Không chọn thì dùng hình mặc định; **Khôi phục mặc định** để bỏ hình riêng.
4. **Giải thưởng:** mỗi dòng gồm *Tên giải* và *Số lượng* (từ 1 trở lên). Bấm **＋ Thêm giải** để thêm dòng, **▲ ▼** để đổi thứ tự, **Xóa** để bỏ dòng. Giải đã có người trúng thì không xóa được và không giảm số lượng xuống dưới số đã trúng.
5. Bấm **Lưu thiết lập**. Tất cả được lưu vào cơ sở dữ liệu (mở lại ở máy khác vẫn còn). Có lỗi thì dòng sai được tô đỏ và dữ liệu đang nhập không mất. Rời trang khi chưa lưu, trình duyệt sẽ cảnh báo.

Sau khi lưu, trang **chi tiết sự kiện** mới hiện nút **Quay số trúng thưởng**.

### 8.2. Quay
1. Từ trang chi tiết sự kiện (hoặc nút **Mở màn hình quay** ở danh sách) mở màn hình quay, bấm **Toàn màn hình** để chiếu. Màn hình **chỉ hiện mã**, không hiện họ tên.
2. Chọn **Giải** rồi bấm **QUAY** (hoặc phím Space). Mỗi lần quay **1 người**.
3. Kết quả hiện ra nhưng chưa chốt: bấm **Lưu** để chốt, hoặc **Quay lại** để bỏ kết quả và quay lại. Đang có kết quả chờ thì không quay thêm được (kể cả ở tab khác); tải lại trang vẫn thấy kết quả đang chờ.
4. Nút **➜** ở góc dưới bên phải xem danh sách người đã trúng theo từng giải.

### 8.3. Người vắng mặt
Vào **Sửa thiết lập**, mục *Kết quả trúng thưởng*: bấm **Hủy (vắng mặt)** ở dòng của người đó. Họ được đưa lại vào danh sách quay; giải có thêm 1 suất trống để quay bổ sung. Bản hủy vẫn được giữ để đối chiếu.

### 8.4. Xuất kết quả
Ở trang thiết lập bấm **Xuất Excel**: sheet *Trung thuong* gồm mã, họ tên, giờ trúng; sheet *Da huy* (nếu có) liệt kê người đã hủy. Họ tên lấy theo thứ tự: tên sửa tay cho chứng chỉ → tên lúc check-in → tên đăng ký.

### 8.5. Xóa thiết lập
Ở danh sách **Quay số may mắn** bấm **Xóa thiết lập**. Sẽ xóa giải thưởng, kết quả trúng (kể cả bản hủy) và ảnh nền của sự kiện đó; **không** xóa sự kiện và dữ liệu check-in. Nếu đã có kết quả, hộp xác nhận ghi rõ số kết quả sẽ mất và bạn phải **gõ lại đúng tên sự kiện**. Nên xuất Excel trước. Xóa xong, sự kiện quay lại danh sách "chưa thiết lập".

## 9. Ô "câu hỏi" ở form đăng ký (tuỳ chọn theo sự kiện)

Dùng khi muốn thu câu hỏi của người tham dự gửi đến diễn giả/MC.

### 9.1. Bật cho một sự kiện
1. Quản trị → **Sự kiện** → **Thêm sự kiện** hoặc **Sửa** sự kiện.
2. Bật công tắc **"Cho phép người đăng ký đặt câu hỏi"** (mặc định tắt).
3. Ô **"Tiêu đề câu hỏi"** hiện ra, điền sẵn *"Câu hỏi bạn muốn gửi đến diễn giả"*; sửa nếu muốn nhãn khác (tối đa 255 ký tự). Lưu sự kiện.

Form đăng ký của sự kiện đó sẽ có thêm ô nhiều dòng với nhãn là tiêu đề bạn đặt kèm "(không bắt buộc)". Người đăng ký được bỏ trống; tối đa **1000 ký tự** (có bộ đếm). Sự kiện khác không bị ảnh hưởng.

### 9.2. Xem và xuất câu hỏi
Mở sự kiện → trang chi tiết:
- Bảng "Danh sách tham dự" có cột **Câu hỏi** (câu dài được rút gọn, **bấm vào** để xem đầy đủ).
- Chip **"Có câu hỏi · n"**: chỉ hiện người có gửi câu hỏi; n là số câu hỏi đã nhận. Ô tìm kiếm cũng tìm được theo nội dung câu hỏi.
- **Xuất Excel**: file danh sách đăng ký có thêm cột "Câu hỏi".
- **Xuất câu hỏi**: file Excel riêng gồm Họ tên, Đơn vị, Câu hỏi, Thời gian đăng ký (chỉ những người có câu hỏi), dùng để gửi cho diễn giả/MC.

### 9.3. Lưu ý
- Câu hỏi được lưu cùng lượt đăng ký; người đăng ký **không sửa lại** sau khi đã gửi.
- Nếu bạn **tắt công tắc** sau khi đã có người gửi câu hỏi: câu hỏi **không bị xóa**, chỉ ẩn ô trên form đăng ký; cột, chip và nút xuất ở trang admin vẫn còn để bạn xem và xuất.
- Triển khai bản này lên server cần chạy migration m005 theo đúng thứ tự trong `DEPLOYMENT.md` (backup → chép code → m005 → khởi động lại app).

## 10. Tài khoản, vai trò và mật khẩu

Hệ thống có 3 vai trò:

| Vai trò | Làm được |
|---|---|
| **Nhân viên check-in** (staff) | Xem danh sách sự kiện và người đăng ký (không thấy email, số điện thoại, câu hỏi); mở trang check-in và check-in cho người tham dự. Không sửa/xóa/xuất/gửi chứng chỉ. |
| **Quản trị viên** (admin) | Tạo, sửa sự kiện; check-in; gửi chứng chỉ; xuất Excel; quản lý đơn vị; quay số. **Không** xóa sự kiện, không quản lý tài khoản. |
| **Quản trị cao cấp** (super_admin) | Toàn quyền: thêm việc xóa sự kiện, quản lý tài khoản, xem nhật ký hoạt động. |

### 10.1. Quản lý tài khoản (chỉ quản trị cao cấp)
Vào **Quản trị → Quản lý tài khoản**.
- **Thêm tài khoản**: nhập tên đăng nhập, chọn vai trò (email tùy chọn, cần nếu muốn dùng "Quên mật khẩu"). Hệ thống sinh **mật khẩu tạm và chỉ hiện một lần**: hãy chép và gửi cho người dùng. Người đó phải đổi mật khẩu ngay ở lần đăng nhập đầu tiên.
- **Sửa**: đổi vai trò hoặc email. Đổi vai trò thì tài khoản đó bị đăng xuất khỏi mọi thiết bị và phải đăng nhập lại.
- **Đặt lại mật khẩu**: sinh mật khẩu tạm mới (người dùng quên mật khẩu mà chưa có email).
- **Khóa / Mở khóa**: tài khoản bị khóa bị đăng xuất ngay và không đăng nhập được.
- **Xóa**: chỉ xóa được tài khoản chưa gắn với dữ liệu nào. Tài khoản đã tạo sự kiện hoặc check-in thì hãy **khóa** thay vì xóa.
- Không thể tự khóa, tự xóa, tự đổi vai trò của chính mình, và luôn phải còn ít nhất một quản trị cao cấp đang hoạt động.

### 10.2. Đổi mật khẩu, quên mật khẩu
- Bấm vào **tên của bạn ở góc phải màn hình** để đổi mật khẩu. Mật khẩu tối thiểu 8 ký tự, gồm cả chữ và số. Đổi xong, các thiết bị khác bị đăng xuất.
- Quên mật khẩu: ở trang đăng nhập bấm **Quên mật khẩu?**, nhập email của tài khoản. Nếu email đúng, hệ thống gửi liên kết đặt lại (hiệu lực 30 phút, dùng được một lần). Nếu email không thuộc tài khoản nào, hệ thống báo "Email này chưa đăng ký tài khoản"; nếu tài khoản đang bị khóa, hệ thống báo tài khoản bị khóa. Mỗi email và mỗi máy chỉ được yêu cầu tối đa 3 lần trong 15 phút, quá số lần sẽ được báo thử lại sau. Tài khoản chưa có email hoặc đã bị khóa thì không nhận được liên kết, hãy nhờ quản trị cao cấp đặt lại.
- Chính quản trị cao cấp quên mật khẩu: nhờ người quản trị kỹ thuật chạy trên máy chủ `scripts\reset-superadmin.py <tên_đăng_nhập>` (xem `DEPLOYMENT.md`).

### 10.3. Nhật ký hoạt động (chỉ quản trị cao cấp)
**Quản trị → Nhật ký hoạt động** cho biết ai đã làm gì, lúc nào (giờ Việt Nam), từ địa chỉ IP nào: đăng nhập (kể cả thất bại), tạo/sửa/xóa sự kiện, gửi chứng chỉ, xuất dữ liệu, đổi vai trò, khóa/xóa tài khoản... Lọc theo người, loại thao tác, khoảng ngày. Nhật ký chỉ xem, không sửa hay xóa được.

### 10.4. Xóa sự kiện
Chỉ quản trị cao cấp thấy nút **Xóa**. Hộp xác nhận ghi rõ số người đăng ký, số lượt check-in và chứng chỉ sẽ mất vĩnh viễn.

### 10.5. Check-in
Check-in cần đăng nhập (nhân viên check-in trở lên); người tham dự không tự check-in. Quét một mã đã check-in thì trang cảnh báo "đã check-in lúc … bởi …" nhưng lượt quét vẫn được ghi, người đó chỉ nhận một chứng chỉ. Sự kiện đã kết thúc vẫn check-in được trong một khoảng thời gian ngắn (mặc định 5 giờ), sau đó chỉ quản trị viên thêm tay.

## 11. Hiệu ứng theo mùa (quản trị viên trở lên)
**Quản trị → Hiệu ứng theo mùa**. Hiệu ứng chỉ hiện ở trang chủ, cùng lúc chỉ một.
- **Chế độ chung**: Tắt tất cả (mặc định, chưa bật thì trang chủ không có hiệu ứng) / Tự động theo lịch / Luôn bật một hiệu ứng (bỏ qua lịch và công tắc).
- Lịch mặc định hằng năm: tuyết 01/12 – 05/01, anh đào 01/03 – 31/03, Halloween 25/10 – 01/11, Nhà giáo 15/11 – 21/11.
- **Tết** không có lịch mặc định: mỗi năm chọn ngày bắt đầu và kết thúc (tối đa 90 ngày); hết hạn thì tự tắt.
- Hai lịch trùng nhau thì hiệu ứng có khoảng ngày ngắn hơn được chạy; trang quản trị hiện cảnh báo.
- **Xem thử** chạy 15 giây ngay trên trang quản trị, không đổi cài đặt. Bấm **Lưu cài đặt** mới áp dụng.
- Máy bật "giảm chuyển động" (prefers-reduced-motion) sẽ không thấy hiệu ứng, kể cả khi xem thử.
