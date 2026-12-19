# Hiệu ứng theo mùa

- `engine.js`: lo việc rơi/bay, không biết gì về từng mùa.
- `<tên>.json`: khai báo 1 hiệu ứng. **Thêm mùa mới = thêm 1 file** (tên file chỉ gồm chữ thường, số, `-`, `_`);
  trang quản trị tự hiện nó, không phải sửa code.

| Trường | Ý nghĩa |
|---|---|
| `ten`, `mo_ta`, `thu_tu` | Tên, mô tả, thứ tự trên trang quản trị |
| `lich` | Lịch mặc định hằng năm `{"tu": "DD/MM", "den": "DD/MM"}` (được vắt qua năm mới) |
| `theo_ngay_cu_the` | `true`: không lặp hằng năm, quản trị chọn ngày/tháng/năm (dùng cho Tết âm lịch) |
| `chuyen_dong` | `roi` (rơi) hoặc `bay` (bay ngang) |
| `so_hat` | Số hạt `may_tinh` / `dien_thoai` |
| `kich_thuoc`, `toc_do`, `do_mo` | `[nhỏ nhất, lớn nhất]`: px, px/giây, độ đậm 0–1 |
| `gio`, `lac`, `xoay` | Gió (px/giây), độ lắc (px/giây), tốc độ xoay (radian/giây) |
| `hinh` | Danh sách hình; `ty_le` = tần suất, `xoay: false` = không xoay, `dap_canh` = nhịp đập cánh |
| `hinh[].lop` | Lớp vẽ: `d` (đường SVG, tọa độ -50..50), `to` (màu nền), `vien` + `net` (viền), `lap` (xoay lặp n lần) |

Nền trang màu trắng nên không dùng hạt màu trắng. Hình tự vẽ, không dùng thư viện ngoài hay ảnh của người khác.
