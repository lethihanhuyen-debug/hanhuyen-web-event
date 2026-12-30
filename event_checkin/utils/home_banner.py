"""Ảnh nền banner trang chủ (admin tải lên ở /admin/home-banner).

Lưu đúng MỘT file `home-banner.<đuôi>` trong thư mục ảnh sự kiện (static/events), không cần bảng/migration: có file thì dùng làm
ảnh nền, không có thì trang chủ dùng nền màu. Thay ảnh an toàn: kiểm tra -> ghi file tạm cùng thư mục -> os.replace sang tên chính thức
-> xóa file đuôi cũ. Lỗi ở bất kỳ bước nào thì ảnh đang dùng giữ nguyên. Không nén lại ảnh (giữ nguyên bản người dùng tải)."""
import os
import secrets
from pathlib import Path

from flask import url_for
from PIL import Image

from event_checkin.utils.event_image import ALLOWED_FORMATS, EVENT_IMAGE_SUBDIR, ImageRejected, image_dir, open_image

STEM = "home-banner"
MAX_BYTES = 3 * 1024 * 1024
RECOMMENDED_WIDTH = 1600
TOO_BIG_MESSAGE = "Ảnh nặng hơn 3MB. Vui lòng chọn ảnh nhẹ hơn (gợi ý 1920x700)."
BLUR_WARNING = "Ảnh có thể bị mờ"
EXTENSIONS = tuple(ALLOWED_FORMATS.values())      # .png .jpg .webp


def is_banner_file(name):
    """True với file của banner (kể cả file tạm đang ghi dở): các công cụ dọn ảnh thừa trong static/events phải bỏ qua."""
    return name.startswith(STEM) or name.startswith("." + STEM)


def _final_paths():
    return [image_dir() / (STEM + ext) for ext in EXTENSIONS]


def _existing():
    return [path for path in _final_paths() if path.is_file()]


def current():
    """Thông tin ảnh đang dùng hoặc None. url kèm ?v=<thời gian sửa file> để thay ảnh là thấy ngay, không dính cache."""
    files = _existing()
    if not files:
        return None
    path = max(files, key=lambda item: item.stat().st_mtime)
    stat = path.stat()
    width = height = None
    try:
        with Image.open(path) as image:
            width, height = image.size
    except Exception:  # noqa: BLE001 -- file hỏng: vẫn trả về để admin thấy và thay lại
        pass
    return {
        "name": path.name, "bytes": stat.st_size, "width": width, "height": height,
        "url": url_for("static", filename=f"{EVENT_IMAGE_SUBDIR}/{path.name}", v=int(stat.st_mtime)),
        "warning": BLUR_WARNING if width and width < RECOMMENDED_WIDTH else None,
    }


def save(data):
    """Kiểm tra rồi thay ảnh. Ném ImageRejected (kèm câu tiếng Việt) nếu ảnh không hợp lệ; ảnh cũ không bị đụng tới."""
    if len(data) > MAX_BYTES:
        raise ImageRejected(TOO_BIG_MESSAGE)
    image, fmt = open_image(data)
    ext = ALLOWED_FORMATS[fmt]
    folder = image_dir()
    folder.mkdir(parents=True, exist_ok=True)
    final = folder / (STEM + ext)
    temp = folder / f".{STEM}.{secrets.token_hex(6)}.tmp"
    try:
        with open(temp, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp, final)                       # nguyên tử: người xem thấy ảnh cũ hoặc ảnh mới, không bao giờ file dở
    except Exception:
        temp.unlink(missing_ok=True)
        raise
    for path in _final_paths():
        if path != final:
            path.unlink(missing_ok=True)              # đổi đuôi (jpg -> png): chỉ còn đúng một ảnh
    return {"width": image.width, "height": image.height, "warning": BLUR_WARNING if image.width < RECOMMENDED_WIDTH else None}


def delete():
    """Xóa ảnh (và file tạm sót lại). Trả về số file đã xóa."""
    removed = 0
    for path in _final_paths():
        if path.is_file():
            path.unlink()
            removed += 1
    for path in image_dir().glob(f".{STEM}.*.tmp") if image_dir().is_dir() else []:
        path.unlink(missing_ok=True)
    return removed
