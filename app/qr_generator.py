"""High-resolution QR Code generator with centered VNPT logo (or custom logo)."""

import io
import math
import os
from typing import Optional

import qrcode
from PIL import Image, ImageDraw, ImageFont

VNPT_BLUE = "#0066B3"
VNPT_LIGHT_BLUE = "#00A1E4"
VNPT_DARK_BLUE = "#004B87"

_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VNPT_LOGO_PATH = os.path.join(_PROJECT_ROOT, "static", "logo-vnpt.png")

_FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
    r"C:\Windows\Fonts\arialbd.ttf",
    r"C:\Windows\Fonts\segoeui.ttf",
]


def _load_bold_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for path in _FONT_CANDIDATES:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size=size)
            except Exception:
                continue
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def create_vnpt_logo_badge(badge_size: int) -> Image.Image:
    """Render a crisp VNPT logo badge using the official static/logo-vnpt.png (with procedural fallback)."""
    if os.path.exists(VNPT_LOGO_PATH):
        scale = 2
        s = badge_size * scale
        badge = Image.new("RGBA", (s, s), (255, 255, 255, 0))
        draw = ImageDraw.Draw(badge)
        pad = int(s * 0.04)
        radius = int(s * 0.22)
        border_w = max(2, int(s * 0.025))
        draw.rounded_rectangle(
            [pad, pad, s - pad, s - pad],
            radius=radius,
            fill=(255, 255, 255, 255),
            outline=VNPT_BLUE,
            width=border_w,
        )

        src = Image.open(VNPT_LOGO_PATH).convert("RGBA")
        bbox = src.getbbox()
        if bbox:
            src = src.crop(bbox)
        inner_max = int(s * 0.78)
        src.thumbnail((inner_max, inner_max), Image.Resampling.LANCZOS)
        ox = (s - src.width) // 2
        oy = (s - src.height) // 2
        badge.alpha_composite(src, (ox, oy))
        return badge.resize((badge_size, badge_size), Image.Resampling.LANCZOS)

    scale = 4
    s = badge_size * scale
    img = Image.new("RGBA", (s, s), (255, 255, 255, 0))
    draw = ImageDraw.Draw(img)

    # White rounded square background with subtle VNPT blue border
    pad = int(s * 0.04)
    radius = int(s * 0.22)
    border_w = max(2, int(s * 0.025))
    draw.rounded_rectangle(
        [pad, pad, s - pad, s - pad],
        radius=radius,
        fill=(255, 255, 255, 255),
        outline=VNPT_BLUE,
        width=border_w,
    )

    # Stylized VNPT orbital globe mark in upper portion
    cx = s / 2.0
    cy = s * 0.38
    r_outer = s * 0.22

    # Base deep-blue sphere
    draw.ellipse(
        [cx - r_outer, cy - r_outer, cx + r_outer, cy + r_outer],
        fill=VNPT_BLUE,
    )

    # Inner lighter-blue highlight crescent
    r_mid = r_outer * 0.78
    draw.ellipse(
        [cx - r_mid * 0.9, cy - r_mid * 1.05, cx + r_mid * 1.05, cy + r_mid * 0.85],
        fill=VNPT_LIGHT_BLUE,
    )

    # Three iconic white orbital swoosh arcs crossing the globe
    swoosh_w = max(2, int(s * 0.028))
    for angle_deg, rx_f, ry_f in ((-28, 1.30, 0.44), (24, 1.24, 0.38), (-4, 1.16, 0.32)):
        orb = Image.new("RGBA", (s, s), (0, 0, 0, 0))
        od = ImageDraw.Draw(orb)
        rx = r_outer * rx_f
        ry = r_outer * ry_f
        od.arc(
            [cx - rx, cy - ry, cx + rx, cy + ry],
            start=195,
            end=355,
            fill=(255, 255, 255, 245),
            width=swoosh_w,
        )
        od.arc(
            [cx - rx, cy - ry, cx + rx, cy + ry],
            start=15,
            end=165,
            fill=(255, 255, 255, 225),
            width=max(2, int(swoosh_w * 0.8)),
        )
        orb_rot = orb.rotate(angle_deg, resample=Image.Resampling.BICUBIC, center=(cx, cy))
        img = Image.alpha_composite(img, orb_rot)

    # Crisp central white dot for the orbital core
    draw = ImageDraw.Draw(img)
    r_core = r_outer * 0.22
    draw.ellipse(
        [cx - r_core, cy - r_core, cx + r_core, cy + r_core],
        fill=(255, 255, 255, 255),
    )

    # Bold "VNPT" wordmark cleanly centered below the globe
    font_size = int(s * 0.22)
    font = _load_bold_font(font_size)
    label = "VNPT"
    bbox = draw.textbbox((0, 0), label, font=font)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    tx = (s - tw) / 2.0 - bbox[0]
    ty = s * 0.65 - bbox[1]
    # Keep text nicely inside the rounded box
    max_ty = s - pad - border_w - th - int(s * 0.06) - bbox[1]
    ty = min(ty, max_ty)
    draw.text((tx, ty), label, font=font, fill=VNPT_BLUE)

    return img.resize((badge_size, badge_size), Image.Resampling.LANCZOS)


def _prepare_custom_logo_badge(logo_bytes: bytes, badge_size: int) -> Image.Image:
    """Wrap an uploaded custom logo in a clean white rounded-square badge for reliable scanning."""
    badge = Image.new("RGBA", (badge_size, badge_size), (255, 255, 255, 0))
    draw = ImageDraw.Draw(badge)
    pad = max(2, int(badge_size * 0.04))
    radius = int(badge_size * 0.22)
    draw.rounded_rectangle(
        [pad, pad, badge_size - pad, badge_size - pad],
        radius=radius,
        fill=(255, 255, 255, 255),
        outline="#CBD5E1",
        width=max(2, int(badge_size * 0.02)),
    )

    inner_max = int(badge_size * 0.78)
    src = Image.open(io.BytesIO(logo_bytes)).convert("RGBA")
    src.thumbnail((inner_max, inner_max), Image.Resampling.LANCZOS)
    ox = (badge_size - src.width) // 2
    oy = (badge_size - src.height) // 2
    badge.alpha_composite(src, (ox, oy))
    return badge


def generate_qr_png(
    content: str,
    size: int = 1024,
    fg_color: str = VNPT_BLUE,
    bg_color: str = "#FFFFFF",
    logo_mode: str = "vnpt",
    custom_logo_bytes: Optional[bytes] = None,
    caption: str = "",
) -> bytes:
    """Generate a scannable high-res PNG QR code with optional centered VNPT/custom logo and caption."""
    text = (content or "").strip()
    if not text:
        raise ValueError("Vui lòng nhập đường link hoặc nội dung cần tạo QRCode.")

    size = max(320, min(int(size), 2048))
    fg_color = (fg_color or VNPT_BLUE).strip()
    if not fg_color.startswith("#") or len(fg_color) not in (4, 7):
        fg_color = VNPT_BLUE

    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_H,  # 30% error correction for centered logo
        box_size=16,
        border=3,
    )
    qr.add_data(text)
    qr.make(fit=True)

    qr_img = qr.make_image(fill_color=fg_color, back_color=bg_color).convert("RGBA")
    qr_img = qr_img.resize((size, size), Image.Resampling.NEAREST)

    # Center logo badge (~22% of QR width — well within 30% H-level error correction budget)
    badge: Optional[Image.Image] = None
    badge_size = int(math.floor(size * 0.22))
    if logo_mode == "vnpt":
        badge = create_vnpt_logo_badge(badge_size)
    elif logo_mode == "custom" and custom_logo_bytes:
        badge = _prepare_custom_logo_badge(custom_logo_bytes, badge_size)

    if badge is not None:
        pos = ((size - badge.width) // 2, (size - badge.height) // 2)
        qr_img.alpha_composite(badge, pos)

    # Optional caption footer below QR code
    cap = (caption or "").strip()
    if cap:
        cap_font_size = max(18, int(size * 0.042))
        font = _load_bold_font(cap_font_size)
        tmp_draw = ImageDraw.Draw(qr_img)
        bbox = tmp_draw.textbbox((0, 0), cap, font=font)
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]
        # Shrink font if caption is wider than QR width
        max_w = int(size * 0.90)
        while tw > max_w and cap_font_size > 14:
            cap_font_size -= 2
            font = _load_bold_font(cap_font_size)
            bbox = tmp_draw.textbbox((0, 0), cap, font=font)
            tw = bbox[2] - bbox[0]
            th = bbox[3] - bbox[1]

        extra_h = th + int(size * 0.07)
        canvas = Image.new("RGBA", (size, size + extra_h), (255, 255, 255, 255))
        canvas.alpha_composite(qr_img, (0, 0))
        cd = ImageDraw.Draw(canvas)
        tx = (size - tw) / 2.0 - bbox[0]
        ty = size + (extra_h - th) / 2.0 - bbox[1] - int(size * 0.015)
        cd.text((tx, ty), cap, font=font, fill=fg_color)
        qr_img = canvas

    buf = io.BytesIO()
    qr_img.convert("RGB").save(buf, format="PNG", optimize=True)
    return buf.getvalue()
