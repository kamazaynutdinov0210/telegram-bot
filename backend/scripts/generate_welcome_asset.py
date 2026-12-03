"""Generate original ChronoMate branded welcome artwork for Telegram.

Renders a premium dark-navy / deep-purple hero illustration with a ChronoMate
wordmark, the ``PLAN • FOCUS • ACHIEVE`` tagline, and calendar/productivity
motifs. Artwork only — NO fake UI, NO fake buttons, NO screenshots. Real
interactivity comes from Telegram ``InlineKeyboardMarkup`` attached to the
message. Output is a real PNG usable with Telegram ``sendPhoto``.
"""

from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W = H = 1024
NAVY = (11, 11, 26)
NAVY_2 = (20, 14, 38)
PURPLE = (30, 16, 56)
VIOLET = (109, 40, 217)
ELECTRIC = (139, 92, 246)
LAVENDER = (196, 181, 253)
WHITE = (255, 255, 255)

OUT = Path(__file__).resolve().parent.parent / "app" / "assets" / "chronomate_welcome_premium.png"

FONT_CANDIDATES = [
    r"C:\Windows\Fonts\segoeuib.ttf",
    r"C:\Windows\Fonts\segoeui.ttf",
    r"C:\Windows\Fonts\arialbd.ttf",
    r"C:\Windows\Fonts\arial.ttf",
    r"C:\Windows\Fonts\calibrib.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
]


def _font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    candidates = FONT_CANDIDATES if bold else list(reversed(FONT_CANDIDATES))
    for path in candidates:
        try:
            if Path(path).is_file():
                return ImageFont.truetype(path, size)
        except Exception:
            continue
    return ImageFont.load_default()


def _gradient(img: Image.Image) -> None:
    top = NAVY
    bottom = PURPLE
    px = img.load()
    for y in range(H):
        t = y / H
        k = t * t * (3 - 2 * t)
        r = int(top[0] + (bottom[0] - top[0]) * k)
        g = int(top[1] + (bottom[1] - top[1]) * k)
        b = int(top[2] + (bottom[2] - top[2]) * k)
        for x in range(W):
            dx = (x - W * 0.78) / W
            dy = (y - H * 0.82) / H
            dist = math.sqrt(dx * dx + dy * dy)
            glow = max(0.0, 1.0 - dist * 1.8) * 0.35
            rr = min(255, int(r + (VIOLET[0] - r) * glow))
            gg = min(255, int(g + (VIOLET[1] - g) * glow))
            bb = min(255, int(b + (VIOLET[2] - b) * glow))
            px[x, y] = (rr, gg, bb)


def _draw_calendar(draw: ImageDraw.ImageDraw, cx: int, cy: int, size: int) -> None:
    left, top = cx - size // 2, cy - size // 2
    right, bottom = cx + size // 2, cy + size // 2
    draw.rounded_rectangle(
        [left, top + 36, right, bottom], radius=28, fill=(28, 20, 52), outline=ELECTRIC, width=4
    )
    draw.rounded_rectangle([left, top, right, top + 84], radius=28, fill=VIOLET)
    draw.rectangle([left, top + 56, right, top + 84], fill=VIOLET)
    for rx in (left + 70, right - 70):
        draw.ellipse([rx - 10, top + 14, rx + 10, top + 44], fill=WHITE)
    cols, rows = 5, 3
    cell_w = (right - left - 40) // cols
    cell_h = (bottom - (top + 100) - 30) // rows
    for r in range(rows):
        for c in range(cols):
            x = left + 20 + c * cell_w + cell_w // 2
            y = top + 110 + r * cell_h + cell_h // 2
            draw.rounded_rectangle([x - 8, y - 8, x + 8, y + 8], radius=3, fill=(70, 55, 110))
    hx = left + 20 + 2 * cell_w + cell_w // 2
    hy = top + 110 + 1 * cell_h + cell_h // 2
    draw.rounded_rectangle([hx - 16, hy - 16, hx + 16, hy + 16], radius=5, fill=ELECTRIC)
    draw.line(
        [(hx - 8, hy + 1), (hx - 2, hy + 8), (hx + 9, hy - 7)], fill=WHITE, width=4, joint="curve"
    )


def _draw_clock(draw: ImageDraw.ImageDraw, cx: int, cy: int, r: int) -> None:
    draw.ellipse([cx - r, cy - r, cx + r, cy + r], outline=ELECTRIC, width=4, fill=(24, 16, 46))
    draw.line([(cx, cy), (cx, cy - r + 16)], fill=WHITE, width=4)
    draw.line([(cx, cy), (cx + r - 22, cy + 6)], fill=ELECTRIC, width=4)
    draw.ellipse([cx - 4, cy - 4, cx + 4, cy + 4], fill=WHITE)


def main() -> None:
    img = Image.new("RGB", (W, H), NAVY)
    _gradient(img)
    draw = ImageDraw.Draw(img)

    for sx, sy, s in [(120, 150, 6), (900, 180, 5), (180, 760, 5), (880, 700, 7), (512, 90, 4)]:
        draw.line([(sx - s, sy), (sx + s, sy)], fill=LAVENDER, width=2)
        draw.line([(sx, sy - s), (sx, sy + s)], fill=LAVENDER, width=2)

    _draw_calendar(draw, 300, 470, 360)
    _draw_clock(draw, 790, 380, 96)

    draw.ellipse([680, 560, 800, 680], fill=VIOLET, outline=ELECTRIC, width=3)
    draw.line([(712, 622), (748, 660), (772, 596)], fill=WHITE, width=8, joint="curve")

    title_font = _font(96, bold=True)
    draw.text((512, 770), "ChronoMate", font=title_font, fill=WHITE, anchor="mm")
    tag_font = _font(34, bold=True)
    draw.text((512, 856), "PLAN  •  FOCUS  •  ACHIEVE", font=tag_font, fill=LAVENDER, anchor="mm")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    img.save(OUT, format="PNG")
    print(f"wrote {OUT} ({OUT.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
