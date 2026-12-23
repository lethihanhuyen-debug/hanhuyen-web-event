# Hiệu ứng theo mùa

- `engine.js`: lo việc rơi/bay, không biết gì về từng mùa.
- `<tên>.json`: khai báo 1 hiệu ứng. **Thêm mùa mới = thêm 1 file** (tên file chỉ gồm chữ thường, số, `-`, `_`);
  trang quản trị tự hiện nó, không phải sửa code.

| Trường | Ý nghĩa |
|---|---|
| `ten`, `thu_tu` | Tên, thứ tự trên trang quản trị |
| `chuyen_dong` | `roi` (rơi) hoặc `bay` (bay ngang) |
| `so_hat` | Số hạt `may_tinh` / `dien_thoai` |
| `kich_thuoc`, `toc_do`, `do_mo` | `[nhỏ nhất, lớn nhất]`: px, px/giây, độ đậm 0–1 |
| `gio`, `lac`, `xoay` | Gió (px/giây), độ lắc (px/giây), tốc độ xoay (radian/giây) |
| `trang_tri` | (tuỳ chọn) ảnh treo góc trên phải: `anh` (file cùng thư mục), `rong` theo máy, `cach_phai` (px cách mép phải) theo máy |
| `chay_ngang` | (tuỳ chọn) ảnh lâu lâu chạy trái → phải: `anh`, `rong`, `lan_dau`, `cach`, `thoi_gian` (giây) |
| `mau` | Màu chủ đạo của cả web khi bật (biến `--theme-*`, xem `theme.css`); chọn màu đủ đậm cho chữ trắng |
| `hinh` | Danh sách hình; `ty_le` = tần suất, `xoay: false` = không xoay, `dap_canh` = nhịp đập cánh |
| `hinh[].lop` | Lớp vẽ: `d` (đường SVG, tọa độ -50..50), `to` (màu nền), `vien` + `net` (viền), `lap` (xoay lặp n lần) |

Nền trang màu trắng nên không dùng hạt màu trắng. Hình tự vẽ, không dùng thư viện ngoài hay ảnh của người khác.
