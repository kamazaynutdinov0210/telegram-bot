"""Generate ChronoMate visual assets (no external image service required).

Run:  python -m scripts.make_assets   (from backend/, in the venv)
Produces real PNG files in app/assets/.
"""

from __future__ import annotations

import math
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ASSETS = Path(__file__).resolve().parent.parent / "app" / "assets"
SIZE = 1024

NAVY_TOP = (0x0B, 0x0F, 0x1A)
VIOLET_BOTTOM = (0x1A, 0x12, 0x33)
PURPLE = (0x7C, 0x3A, 0xED)
ELECTRIC = (0x8B, 0x5C, 0xF6)
LAVENDER = (0xA7, 0x8B, 0xFA)
PALE = (0xC4, 0xB5, 0xFD)
WHITE = (255, 255, 255)
MIDPURPLE = (0x4C, 0x1D, 0x95)
DARKPURPLE = (0x6D, 0x28, 0xD9)

random.seed(7)


def _font(size: int, bold: bool = True):
    candidates = [
        r"C:\Windows\Fonts\segoeuib.ttf" if bold else r"C:\Windows\Fonts\segoeui.ttf",
        r"C:\Windows\Fonts\arialbd.ttf" if bold else r"C:\Windows\Fonts\arial.ttf",
        r"C:\Windows\Fonts\seguisb.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    for path in candidates:
        try:
            return ImageFont.truetype(path, size)
        except Exception:
            continue
    return ImageFont.load_default()


def _base(size: int = SIZE) -> Image.Image:
    grad = Image.new("RGB", (size, size), NAVY_TOP)
    d = ImageDraw.Draw(grad)
    for y in range(size):
        t = y / size
        d.line([(0, y), (size, y)], fill=(
            int(NAVY_TOP[0] + (VIOLET_BOTTOM[0] - NAVY_TOP[0]) * t),
            int(NAVY_TOP[1] + (VIOLET_BOTTOM[1] - NAVY_TOP[1]) * t),
            int(NAVY_TOP[2] + (VIOLET_BOTTOM[2] - NAVY_TOP[2]) * t),
        ))
    img = grad.convert("RGBA")

    # radial purple glow
    glow = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    cx, cy = size // 2, int(size * 0.42)
    gd.ellipse([cx - 380, cy - 380, cx + 380, cy + 380], fill=(*ELECTRIC, 60))
    glow = glow.filter(ImageFilter.GaussianBlur(140))
    img = Image.alpha_composite(img, glow)

    # subtle particles
    d = ImageDraw.Draw(img)
    for _ in range(70):
        x = random.randint(0, size)
        y = random.randint(0, size)
        r = random.choice([1, 1, 2, 2, 3])
        a = random.randint(50, 170)
        d.ellipse([x - r, y - r, x + r, y + r], fill=(255, 255, 255, a))
    return img


def _centered(draw: ImageDraw.ImageDraw, text: str, y: int, font, fill, size: int = SIZE) -> None:
    bbox = draw.textbbox((0, 0), text, font=font)
    w = bbox[2] - bbox[0]
    draw.text(((size - w) / 2, y), text, font=font, fill=fill)


def _glow_shape(img: Image.Image, draw_fn, color, blur=24, alpha=170) -> Image.Image:
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    draw_fn(ld, (*color, alpha))
    layer = layer.filter(ImageFilter.GaussianBlur(blur))
    return Image.alpha_composite(img, layer)


def _checkmark(draw: ImageDraw.ImageDraw, cx: int, cy: int, r: int, color, width=16) -> None:
    pts = [(cx - int(r * 0.5), cy + int(r * 0.05)), (cx - int(r * 0.12), cy + int(r * 0.42)), (cx + int(r * 0.55), cy - int(r * 0.4))]
    draw.line(pts, fill=color, width=width, joint="curve")
    for px, py in (pts[0], pts[1], pts[2]):
        draw.ellipse([px - width // 2, py - width // 2, px + width // 2, py + width // 2], fill=color)


def _rounded(draw, box, radius, fill, outline=None, width=0):
    draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)


def make_welcome() -> Image.Image:
    img = _base()
    d = ImageDraw.Draw(img)
    cx, cy = SIZE // 2, int(SIZE * 0.40)
    cal_w = cal_h = 400
    x0, y0 = (SIZE - cal_w) // 2, cy - cal_h // 2

    def cal_layer(ld, color):
        ld.rounded_rectangle([x0, y0, x0 + cal_w, y0 + cal_h], radius=46, outline=color, width=10)
    img = _glow_shape(img, cal_layer, LAVENDER, blur=28)
    d = ImageDraw.Draw(img)

    _rounded(d, [x0, y0, x0 + cal_w, y0 + cal_h], 46, MIDPURPLE, outline=LAVENDER, width=4)
    header_h = 88
    _rounded(d, [x0, y0, x0 + cal_w, y0 + header_h], 46, PURPLE)
    d.rectangle([x0, y0 + header_h - 22, x0 + cal_w, y0 + header_h], fill=PURPLE)
    for ring_x in (x0 + 88, x0 + cal_w - 88):
        _rounded(d, [ring_x - 14, y0 - 20, ring_x + 14, y0 + 28], 10, PALE)
    cell, gap = 58, 13
    gtop, gleft = y0 + header_h + 28, x0 + 30
    for row in range(4):
        for col in range(5):
            bx = gleft + col * (cell + gap)
            by = gtop + row * (cell + gap)
            _rounded(d, [bx, by, bx + cell, by + cell], 11, DARKPURPLE)
    hx = gleft + 2 * (cell + gap)
    hy = gtop + (cell + gap)
    _rounded(d, [hx, hy, hx + cell, hy + cell], 11, LAVENDER)

    # premium checkmark badge
    bx, by, br = x0 + cal_w - 36, y0 + cal_h - 36, 88
    img = _glow_shape(img, lambda ld, color: ld.ellipse([bx - br, by - br, bx + br, by + br], fill=color), LAVENDER, blur=30)
    d = ImageDraw.Draw(img)
    d.ellipse([bx - br, by - br, bx + br, by + br], fill=PURPLE, outline=WHITE, width=6)
    _checkmark(d, bx, by, int(br * 0.62), WHITE, width=15)

    d = ImageDraw.Draw(img)
    _centered(d, "ChronoMate", y0 + cal_h + 60, _font(92), WHITE)
    _centered(d, "Plan  •  Focus  •  Achieve", y0 + cal_h + 190, _font(42, bold=False), PALE)
    return img


def _screen_title(img, title, subtitle, title_color=WHITE, sub_color=PALE, y0=70):
    d = ImageDraw.Draw(img)
    d.text((80, y0), title, font=_font(72), fill=title_color)
    d.text((82, y0 + 96), subtitle, font=_font(38, bold=False), fill=sub_color)


def make_plan() -> Image.Image:
    img = _base()
    # calendar grid
    d = ImageDraw.Draw(img)
    cx0, cy0, cw, ch = 120, 300, 520, 470
    def layer(ld, color):
        ld.rounded_rectangle([cx0, cy0, cx0 + cw, cy0 + ch], radius=36, outline=color, width=8)
    img = _glow_shape(img, layer, LAVENDER, blur=22)
    d = ImageDraw.Draw(img)
    _rounded(d, [cx0, cy0, cx0 + cw, cy0 + ch], 36, (0x16, 0x12, 0x2E), outline=LAVENDER, width=3)
    _rounded(d, [cx0, cy0, cx0 + cw, cy0 + 84], 36, PURPLE)
    d.rectangle([cx0, cy0 + 62, cx0 + cw, cy0 + 84], fill=PURPLE)
    cell, gap = 70, 16
    gtop, gleft = cy0 + 110, cx0 + 24
    for row in range(4):
        for col in range(5):
            bx = gleft + col * (cell + gap)
            by = gtop + row * (cell + gap)
            _rounded(d, [bx, by, bx + cell, by + cell], 12, DARKPURPLE)
    _rounded(d, [gleft + 2 * (cell + gap), gtop + (cell + gap), gleft + 2 * (cell + gap) + cell, gtop + (cell + gap) + cell], 12, LAVENDER)

    # checklist panel
    px, py = 700, 320
    d.rounded_rectangle([px, py, px + 200, py + 420], radius=24, fill=(0x18, 0x12, 0x32), outline=LAVENDER, width=3)
    for i in range(4):
        iy = py + 50 + i * 90
        d.rounded_rectangle([px + 24, iy, px + 56, iy + 32], radius=8, outline=LAVENDER, width=3)
        if i < 2:
            _checkmark(d, px + 40, iy + 16, 16, LAVENDER, width=5)
        d.line([(px + 74, iy + 16), (px + 172, iy + 16)], fill=PALE, width=6)

    _screen_title(img, "Plan Center", "Organize your schedule, tasks, assignments, and deadlines.")
    return img


def make_focus() -> Image.Image:
    img = _base()
    d = ImageDraw.Draw(img)
    cx, cy, r = SIZE // 2, 520, 300
    def ring(ld, color):
        ld.ellipse([cx - r, cy - r, cx + r, cy + r], outline=color, width=14)
    img = _glow_shape(img, ring, LAVENDER, blur=26)
    d = ImageDraw.Draw(img)
    d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=MIDPURPLE, width=18)
    d.ellipse([cx - r + 26, cy - r + 26, cx + r - 26, cy + r - 26], outline=LAVENDER, width=8)
    # progress arc
    d.arc([cx - r, cy - r, cx + r, cy + r], start=-90, end=220, fill=PURPLE, width=18)
    d.arc([cx - r + 26, cy - r + 26, cx + r - 26, cy + r - 26], start=-90, end=220, fill=LAVENDER, width=8)
    # timer text
    _centered(d, "25:00", cy - 55, _font(110), WHITE)
    _centered(d, "focus", cy + 70, _font(44, bold=False), PALE)
    # small tick marks
    for i in range(60):
        ang = math.radians(i * 6)
        x1 = cx + int((r + 28) * math.cos(ang)); y1 = cy + int((r + 28) * math.sin(ang))
        x2 = cx + int((r + 40) * math.cos(ang)); y2 = cy + int((r + 40) * math.sin(ang))
        d.line([(x1, y1), (x2, y2)], fill=(*LAVENDER, 90), width=3)
    _screen_title(img, "Focus Center", "Protect your attention and build consistent study habits.")
    return img


def make_achieve() -> Image.Image:
    img = _base()
    d = ImageDraw.Draw(img)
    base_y = 820
    # rising bars
    bars = [(200, 320), (360, 460), (520, 240), (680, 560), (840, 400)]
    for bx, bh in bars:
        def mk(bx=bx, bh=bh):
            def layer(ld, color, bx=bx, bh=bh):
                ld.rounded_rectangle([bx, base_y - bh, bx + 96, base_y], radius=18, fill=color)
            return layer
        img = _glow_shape(img, mk(), PURPLE, blur=20, alpha=120)
        d = ImageDraw.Draw(img)
        _rounded(d, [bx, base_y - bh, bx + 96, base_y], 18, PURPLE)
        _rounded(d, [bx, base_y - bh, bx + 96, base_y - bh + 18], 9, LAVENDER)
    # trophy
    tx, ty = 512, 300
    d.polygon([(tx - 90, ty - 70), (tx + 90, ty - 70), (tx + 70, ty + 70), (tx - 70, ty + 70)], fill=LAVENDER)
    _rounded(d, [tx - 30, ty + 70, tx + 30, ty + 150], 8, LAVENDER)
    _rounded(d, [tx - 70, ty + 150, tx + 70, ty + 180], 10, LAVENDER)
    d.line([(tx - 90, ty - 40), (tx - 130, ty + 20)], fill=LAVENDER, width=14)
    d.line([(tx + 90, ty - 40), (tx + 130, ty + 20)], fill=LAVENDER, width=14)
    _screen_title(img, "Achievement Center", "Understand your progress and celebrate completed work.")
    return img


def make_library() -> Image.Image:
    img = _base()
    d = ImageDraw.Draw(img)
    # folder
    fx, fy, fw, fh = 150, 380, 720, 420
    def layer(ld, color):
        ld.rounded_rectangle([fx, fy + 60, fx + fw, fy + fh], radius=30, fill=color)
    img = _glow_shape(img, layer, LAVENDER, blur=24, alpha=120)
    d = ImageDraw.Draw(img)
    _rounded(d, [fx, fy + 60, fx + fw, fy + fh], 30, MIDPURPLE, outline=LAVENDER, width=4)
    _rounded(d, [fx, fy, fx + 280, fy + 90], 24, PURPLE)
    # document peeking out
    d.rounded_rectangle([fx + 140, fy + 120, fx + 460, fy + 340], radius=18, fill=(0xF5, 0xF3, 0xFF))
    for i in range(4):
        d.line([(fx + 200, fy + 170 + i * 40), (fx + 410, fy + 170 + i * 40)], fill=PURPLE, width=8)
    d.rounded_rectangle([fx + 520, fy + 150, fx + 700, fy + 360], radius=18, fill=PALE)
    for i in range(4):
        d.line([(fx + 560, fy + 200 + i * 40), (fx + 670, fy + 200 + i * 40)], fill=MIDPURPLE, width=8)
    _screen_title(img, "Your Library", "Keep your study materials, files, notes, and documents organized.")
    return img


def make_settings() -> Image.Image:
    img = _base()
    d = ImageDraw.Draw(img)
    cx, cy, r = SIZE // 2, 520, 220
    def layer(ld, color):
        ld.ellipse([cx - r, cy - r, cx + r, cy + r], outline=color, width=16)
    img = _glow_shape(img, layer, LAVENDER, blur=24)
    d = ImageDraw.Draw(img)
    # gear teeth
    for i in range(12):
        ang = math.radians(i * 30)
        x1 = cx + int(r * math.cos(ang)); y1 = cy + int(r * math.sin(ang))
        x2 = cx + int((r + 46) * math.cos(ang)); y2 = cy + int((r + 46) * math.sin(ang))
        d.line([(x1, y1), (x2, y2)], fill=LAVENDER, width=22)
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=MIDPURPLE, outline=LAVENDER, width=16)
    d.ellipse([cx - r + 50, cy - r + 50, cx + r - 50, cy + r - 50], fill=(0x1A, 0x12, 0x33))
    d.ellipse([cx - 44, cy - 44, cx + 44, cy + 44], fill=PURPLE)
    _screen_title(img, "Settings & Support", "Customize ChronoMate and get help whenever you need it.")
    return img


ASSETS.mkdir(parents=True, exist_ok=True)

MAKERS = {
    "chronomate_welcome.png": make_welcome,
    "chronomate_plan.png": make_plan,
    "chronomate_focus.png": make_focus,
    "chronomate_achieve.png": make_achieve,
    "chronomate_library.png": make_library,
    "chronomate_settings.png": make_settings,
}

if __name__ == "__main__":
    for filename, maker in MAKERS.items():
        out = ASSETS / filename
        maker().convert("RGB").save(out, "PNG", optimize=True)
        print("saved", out.name, out.stat().st_size, "bytes")
