import copy
from datetime import datetime
from html import escape
from pathlib import Path

from flask import current_app

from event_checkin.utils.timezone import utc_to_vn

CERTIFICATE_WIDTH = 2048
CERTIFICATE_HEIGHT = 1433
BLUE = "#0646c8"
RED = "#d71920"
LIGHT_BLUE = "#66c8ef"
PALE_BLUE = "#e6f8ff"


def resolve_font(size, bold=False, font_path=None, static_folder=None):
    try:
        from PIL import ImageFont
    except ImportError as error:
        raise RuntimeError("Pillow chưa được cài đặt, không thể tải font.") from error

    if static_folder is None:
        static_folder = current_app.static_folder

    candidates = []
    if font_path:
        font_path_obj = Path(font_path)
        if not font_path_obj.is_absolute():
            font_path_obj = Path(static_folder) / font_path_obj
        if font_path_obj.exists():
            candidates.append(font_path_obj)

    font_dir = Path(static_folder) / "fonts"
    candidates.append(font_dir / ("Roboto-Bold.ttf" if bold else "Roboto-Regular.ttf"))

    candidates.extend([
        "C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf",
        "C:/Windows/Fonts/Arial.ttf",
        "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf",
    ])

    tried = []
    for candidate in candidates:
        try:
            tried.append(str(candidate))
            return ImageFont.truetype(str(candidate), size)
        except OSError:
            continue

    raise RuntimeError(
        "Không tìm thấy font Unicode hợp lệ, chữ tiếng Việt có thể hiển thị sai. "
        "Hãy thêm static/fonts/Roboto-Regular.ttf và static/fonts/Roboto-Bold.ttf, hoặc cung cấp font_file hợp lệ. "
        f"Đã thử: {', '.join(tried)}"
    )


def render_certificate_svg(student_name, ma_cbsv, don_vi, certificate_code, issued_at=None):
    # issued_at comes in as UTC (datetime.utcnow()) -- convert before it's used for
    # display anywhere below, otherwise the printed date/day can be off by up to a
    # day for check-ins near the UTC/Vietnam day boundary.
    issued_at = utc_to_vn(issued_at or datetime.utcnow())
    issue_date = issued_at.strftime("%d/%m/%Y")
    safe_name = escape(student_name or "")
    safe_code = escape(certificate_code)
    safe_unit = escape(don_vi or "")
    safe_id = escape(ma_cbsv or "")

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{CERTIFICATE_WIDTH}" height="{CERTIFICATE_HEIGHT}" viewBox="0 0 {CERTIFICATE_WIDTH} {CERTIFICATE_HEIGHT}">
  <rect width="100%" height="100%" fill="#ffffff"/>
  <text x="1024" y="250" text-anchor="middle" font-family="Arial, sans-serif" font-size="54" font-weight="900" fill="{BLUE}">TRƯỜNG ĐẠI HỌC KHOA HỌC XÃ HỘI VÀ NHÂN VĂN, ĐHQG-HCM</text>
  <text x="1024" y="325" text-anchor="middle" font-family="Arial, sans-serif" font-size="54" font-weight="900" fill="{BLUE}">TRUNG TÂM THÔNG TIN, THƯ VIỆN VÀ BẢO TÀNG</text>
  <text x="1024" y="490" text-anchor="middle" font-family="Arial, sans-serif" font-size="100" font-weight="900" fill="{RED}">GIẤY CHỨNG NHẬN</text>
  <text x="455" y="620" font-family="Arial, sans-serif" font-size="72" font-weight="900" fill="{BLUE}">Sinh viên:</text>
  <text x="930" y="620" font-family="Arial, sans-serif" font-size="72" font-weight="900" fill="{BLUE}">{safe_name}</text>
  <text x="455" y="730" font-family="Arial, sans-serif" font-size="72" font-weight="900" fill="{BLUE}">Mã số sinh viên:</text>
  <text x="1065" y="730" font-family="Arial, sans-serif" font-size="72" font-weight="900" fill="{BLUE}">{safe_id}</text>
  <text x="455" y="840" font-family="Arial, sans-serif" font-size="72" font-weight="900" fill="{BLUE}">Khoa:</text>
  <text x="680" y="840" font-family="Arial, sans-serif" font-size="72" font-weight="900" fill="{BLUE}">{safe_unit}</text>
  <text x="1024" y="960" text-anchor="middle" font-family="Georgia, serif" font-size="58" font-weight="700" fill="{RED}">Đã tham dự Lễ Khai mạc triển lãm “Mảnh ghép” và</text>
  <text x="1024" y="1045" text-anchor="middle" font-family="Georgia, serif" font-size="58" font-weight="700" fill="{RED}">Talkshow: “Ký ức từ những mảnh ghép di sản”</text>
  <text x="1510" y="1155" text-anchor="middle" font-family="Arial, sans-serif" font-size="48" font-weight="900" fill="{BLUE}">TP. Hồ Chí Minh, ngày {issued_at.day} tháng {issued_at.month} năm {issued_at.year}</text>
  <text x="1510" y="1240" text-anchor="middle" font-family="Arial, sans-serif" font-size="48" font-weight="900" fill="{BLUE}">GIÁM ĐỐC</text>
  <text x="1510" y="1400" text-anchor="middle" font-family="Arial, sans-serif" font-size="48" font-weight="900" fill="{BLUE}">TS.Bùi Thu Hằng</text>
  <text x="1024" y="1415" text-anchor="middle" font-family="Arial, sans-serif" font-size="16" fill="#8aa0bd">Mã chứng nhận: {safe_code} - Ngày cấp: {issue_date}</text>
</svg>"""


def save_svg_certificate(output_path, student_name, ma_cbsv, don_vi, certificate_code, issued_at=None):
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        render_certificate_svg(student_name, ma_cbsv, don_vi, certificate_code, issued_at),
        encoding="utf-8",
    )
    return output_path


# Các trường có thể đặt lên chứng chỉ (khoá trong events.certificate_layout).
CERTIFICATE_FIELDS = ("student_name", "ma_cbsv", "don_vi", "issue_date", "certificate_code", "event_name")

# Vị trí mặc định -- CHỈ dùng cho sự kiện chưa từng lưu cấu hình trường nào (giữ
# nguyên cách in cũ). Sự kiện đã lưu cấu hình thì chỉ in đúng các trường có trong
# cấu hình: trường admin đã xoá trong trình thiết kế sẽ không bị in ra nữa.
FALLBACK_LAYOUT = {
    "student_name": {"x": 930, "y": 560, "size": 78, "color": BLUE, "bold": True, "align": "left"},
    "ma_cbsv": {"x": 1065, "y": 670, "size": 78, "color": BLUE, "bold": True, "align": "left"},
    "don_vi": {"x": 680, "y": 780, "size": 78, "color": BLUE, "bold": True, "align": "left"},
    "issue_date": {"x": 1120, "y": 1115, "size": 50, "color": BLUE, "bold": True, "align": "left"},
    "certificate_code": {"x": 760, "y": 1405, "size": 18, "color": "#7c97b8", "bold": False, "align": "left"},
}
DEFAULT_FIELD_STYLE = {"size": 48, "color": BLUE, "bold": True, "align": "left"}
# Neo chữ khi vẽ: y là TÂM DỌC của dòng chữ (giữa đỉnh và chân chữ), x theo căn trái/giữa/phải.
# Trình thiết kế cũng đặt khung chữ theo tâm dọc (translateY(-50%)), nên chữ in ra trùng với mẫu.
ANCHOR_MAP = {"left": "lm", "center": "mm", "right": "rm"}
MIN_FONT_SIZE = 10
# Layout lưu trước khi đổi sang neo giữa: y là mép TRÊN khung chữ trong trình thiết kế
# (line-height 1.15) -> tâm dọc = y + 0.575 * cỡ chữ.
LEGACY_TOP_TO_MIDDLE = 0.575


def to_middle_anchor(layout):
    """Bản sao layout với y = tâm dọc của chữ, đánh dấu _meta.anchor = "middle".
    Layout cũ (chưa có dấu) lưu y theo mép trên -> cộng nửa dòng để chữ đứng đúng chỗ
    admin đã đặt. Layout đã có dấu thì giữ nguyên. Không ghi vào DB; lần Lưu kế tiếp
    trong trình thiết kế sẽ lưu luôn theo kiểu mới."""
    if not isinstance(layout, dict):
        return layout
    meta = layout.get("_meta") if isinstance(layout.get("_meta"), dict) else {}
    if meta.get("anchor") == "middle":
        return layout
    out = copy.deepcopy(layout)
    for field in CERTIFICATE_FIELDS:
        config = out.get(field)
        if not isinstance(config, dict):
            continue
        y = config.get("y")
        if isinstance(y, bool) or not isinstance(y, (int, float)):
            continue
        size = config.get("size")
        if isinstance(size, bool) or not isinstance(size, (int, float)):
            size = DEFAULT_FIELD_STYLE["size"]
        config["y"] = int(round(y + size * LEGACY_TOP_TO_MIDDLE))
    out["_meta"] = {**meta, "anchor": "middle"}
    return out


def certificate_values(student_name, ma_cbsv, don_vi, certificate_code, issued_at=None, event_name=None):
    """Nội dung chữ của từng trường. issued_at là UTC (datetime.utcnow()) -- đổi sang
    giờ Việt Nam trước khi in ngày cấp."""
    issued_at = utc_to_vn(issued_at or datetime.utcnow())
    return {
        "student_name": student_name or "",
        "ma_cbsv": str(ma_cbsv or ""),
        "don_vi": don_vi or "",
        "issue_date": f"TP. Hồ Chí Minh, ngày {issued_at.day} tháng {issued_at.month} năm {issued_at.year}",
        "certificate_code": f"Mã chứng nhận: {certificate_code}",
        "event_name": event_name or "",
    }


def _fields_to_draw(layout):
    layout = to_middle_anchor(layout if isinstance(layout, dict) else {})
    saved = {
        field: config for field, config in layout.items()
        if field in CERTIFICATE_FIELDS and isinstance(config, dict)
        and config.get("x") is not None and config.get("y") is not None
    }
    if saved:
        return saved
    return {field: dict(config) for field, config in to_middle_anchor(dict(FALLBACK_LAYOUT)).items() if field in CERTIFICATE_FIELDS}


def effective_layout(layout):
    """Cấu hình đang được dùng để in (trình xem trước ở trang check-in cần biết cả khi
    sự kiện chưa lưu trường nào): các trường + khung gốc (rộng, cao) của toạ độ."""
    meta = layout.get("_meta") if isinstance(layout, dict) else None
    width = height = None
    if isinstance(meta, dict):
        try:
            width, height = int(meta.get("width")), int(meta.get("height"))
        except (TypeError, ValueError):
            width = height = None
    fields = {}
    for field, config in _fields_to_draw(layout).items():
        merged = {**DEFAULT_FIELD_STYLE, **config}
        fields[field] = {key: merged[key] for key in ("x", "y", "size", "color", "bold", "align", "max_width", "font_file", "font_name") if merged.get(key) is not None}
    return {"fields": fields, "width": width or CERTIFICATE_WIDTH, "height": height or CERTIFICATE_HEIGHT}


def render_certificate_image(template_path, values, layout=None):
    """Hàm vẽ DUY NHẤT cho mọi chứng chỉ: bản PDF/PNG gửi đi và ảnh xem trước của
    admin đều gọi hàm này, nên xem trước giống hệt bản gửi thật. Trả về ảnh Pillow
    (RGB), hoặc None nếu thiếu Pillow / ảnh nền / font."""
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        return None
    if not template_path or not Path(template_path).exists():
        # Không tự tạo nền trắng hoặc đồ họa mẫu nếu không có ảnh nền do người dùng tải lên.
        return None

    image = Image.open(template_path).convert("RGB")
    draw = ImageDraw.Draw(image)
    layout_meta = layout.get("_meta") if isinstance(layout, dict) else None
    base_width = int(layout_meta.get("width")) if isinstance(layout_meta, dict) and layout_meta.get("width") else CERTIFICATE_WIDTH
    base_height = int(layout_meta.get("height")) if isinstance(layout_meta, dict) and layout_meta.get("height") else CERTIFICATE_HEIGHT
    scale_x = image.width / max(base_width, 1)
    scale_y = image.height / max(base_height, 1)
    scale_font = min(scale_x, scale_y)

    for field, saved_config in _fields_to_draw(layout).items():
        text_value = values.get(field) or ""
        if not text_value:
            continue
        config = {**DEFAULT_FIELD_STYLE, **saved_config}
        align = str(config.get("align") or "left").lower()
        if align not in ANCHOR_MAP:
            align = "left"
        x = int(config["x"] * scale_x)
        y = int(config["y"] * scale_y)
        size = max(MIN_FONT_SIZE, int(round(config["size"] * scale_font)))
        bold_flag = bool(config.get("bold"))
        font_path = config.get("font_path") or config.get("font_file")
        max_width = config.get("max_width")
        max_width = int(max_width * scale_x) if max_width else None
        try:
            selected_font = resolve_font(size, bold=bold_flag, font_path=font_path, static_folder=current_app.static_folder)
            # max_width: tự thu nhỏ chữ (vd. họ tên quá dài) cho vừa bề rộng tối đa
            while max_width and size > MIN_FONT_SIZE:
                left, _, right, _ = draw.textbbox((0, 0), text_value, font=selected_font)
                if right - left <= max_width:
                    break
                size -= 2
                selected_font = resolve_font(size, bold=bold_flag, font_path=font_path, static_folder=current_app.static_folder)
        except RuntimeError as exc:
            current_app.logger.error("Không thể tải font khi vẽ chứng chỉ: %s", exc)
            return None
        draw.text((x, y), text_value, fill=config.get("color") or BLUE, font=selected_font, anchor=ANCHOR_MAP[align])
    return image


def save_png_certificate(output_path, student_name, ma_cbsv, don_vi, certificate_code, issued_at=None, template_path=None, layout=None, event_name=None):
    values = certificate_values(student_name, ma_cbsv, don_vi, certificate_code, issued_at, event_name)
    image = render_certificate_image(template_path, values, layout)
    if image is None:
        return None
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    image.save(output_path)
    return output_path


def save_pdf_certificate(output_path, student_name, ma_cbsv, don_vi, certificate_code, issued_at=None, template_path=None, layout=None, event_name=None):
    values = certificate_values(student_name, ma_cbsv, don_vi, certificate_code, issued_at, event_name)
    image = render_certificate_image(template_path, values, layout)
    if image is None:
        return None
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    image.save(output_path, "PDF", resolution=72.0, quality=95, optimize=True)
    return output_path
