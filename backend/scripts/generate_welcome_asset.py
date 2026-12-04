"""Generate the premium ChronoMate welcome artwork used by ``/start``.

Renders an original, agency-style brand illustration: a deep midnight-violet
atmosphere, a 3D floating calendar (left), a glass analog clock (right), a
translucent achievement badge, light trails, and the ChronoMate wordmark with
its ``PLAN • FOCUS • ACHIEVE`` tagline.

This is artwork only. There are no fake buttons, no UI mockups, no mock
Telegram chrome. All interactivity lives in the real Telegram
``InlineKeyboardMarkup`` attached to the photo.

Output: ``app/assets/chronomate_welcome_premium.png`` (1024x1024 PNG).
"""

from __future__ import annotations

import math
import random
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageOps

FINAL = 1024
SS = 2  # supersampling factor for smooth edges
SIZE = FINAL * SS

MIDNIGHT = (9, 8, 23)
INDIGO = (23, 16, 47)
VIOLET = (116, 59, 255)
PURPLE = (150, 63, 255)
LAVENDER = (201, 181, 255)
WHITE = (255, 255, 255)

OUT = Path(__file__).resolve().parent.parent / "app" / "assets" / "chronomate_welcome_premium.png"

FONT_CANDIDATES = [
    r"C:\Windows\Fonts\bahnschrift.ttf",
    r"C:\Windows\Fonts\segoeuib.ttf",
    r"C:\Windows\Fonts\arialbd.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
]


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #
def s(value: float) -> int:
    """Scale a design-space length (1024 grid) to the supersampled canvas."""
    return int(round(value * SS))


def b(x1: float, y1: float, x2: float, y2: float) -> tuple[int, int, int, int]:
    return (s(x1), s(y1), s(x2), s(y2))


def p(x: float, y: float) -> tuple[int, int]:
    return (s(x), s(y))


def font(size: int, bold: bool = True) -> ImageFont.FreeTypeFont:
    for path in FONT_CANDIDATES:
        if not Path(path).is_file():
            continue
        try:
            loaded = ImageFont.truetype(path, size)
        except OSError:
            continue
        if bold:
            try:
                loaded.set_variation_by_name("Bold")
            except OSError:
                pass
        return loaded
    return ImageFont.load_default()


def _stop_color(stops: list[tuple[float, tuple[int, int, int]]], t: float) -> tuple[int, int, int]:
    t = min(1.0, max(0.0, t))
    for i in range(len(stops) - 1):
        p0, c0 = stops[i]
        p1, c1 = stops[i + 1]
        if p0 <= t <= p1:
            k = 0.0 if p1 <= p0 else (t - p0) / (p1 - p0)
            k = k * k * (3 - 2 * k)
            return tuple(round(c0[j] + (c1[j] - c0[j]) * k) for j in range(3))
    return stops[-1][1]


def vgrad(size: tuple[int, int], stops: list[tuple[float, tuple[int, int, int]]]) -> Image.Image:
    """Fast vertical gradient: render a 1px strip, then stretch it."""
    w, h = size
    strip = Image.new("RGB", (1, h))
    draw = ImageDraw.Draw(strip)
    for y in range(h):
        draw.point((0, y), _stop_color(stops, y / max(1, h - 1)))
    return strip.resize((w, h), Image.BILINEAR)


def add_glow(
    base: Image.Image,
    center: tuple[int, int],
    rx: float,
    ry: float,
    color: tuple[int, int, int],
    strength: float = 1.0,
    power: float = 2.2,
) -> None:
    w, h = max(4, int(rx * 2)), max(4, int(ry * 2))
    halo = ImageOps.invert(Image.radial_gradient("L")).resize((w, h), Image.LANCZOS)
    alpha = halo.point(lambda v: int((v / 255.0) ** power * 255 * strength))
    layer = Image.new("RGBA", (w, h), (*color, 0))
    layer.putalpha(alpha)
    base.alpha_composite(layer, (int(center[0] - w / 2), int(center[1] - h / 2)))


def grad_box(
    base: Image.Image,
    box: tuple[int, int, int, int],
    radius: int,
    stops: list[tuple[float, tuple[int, int, int]]],
) -> None:
    x1, y1, x2, y2 = box
    w, h = x2 - x1, y2 - y1
    if w <= 0 or h <= 0:
        return
    grad = vgrad((w, h), stops).convert("RGBA")
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w - 1, h - 1), radius=radius, fill=255)
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    layer.paste(grad, (0, 0), mask)
    base.alpha_composite(layer, (x1, y1))


def grad_circle(
    base: Image.Image,
    center: tuple[int, int],
    radius: int,
    stops: list[tuple[float, tuple[int, int, int]]],
    opacity: float = 1.0,
) -> None:
    d = max(2, radius * 2)
    grad = vgrad((d, d), stops).convert("RGBA")
    mask = Image.new("L", (d, d), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, d - 1, d - 1), fill=255)
    layer = Image.new("RGBA", (d, d), (0, 0, 0, 0))
    layer.paste(grad, (0, 0), mask)
    if opacity < 1.0:
        layer.putalpha(layer.getchannel("A").point(lambda v: int(v * opacity)))
    base.alpha_composite(layer, (center[0] - radius, center[1] - radius))


def drop_shadow(
    base: Image.Image,
    box: tuple[int, int, int, int],
    radius: int,
    offset: tuple[int, int],
    blur: int,
    alpha: int,
) -> None:
    layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
    ImageDraw.Draw(layer).rounded_rectangle(
        (box[0] + offset[0], box[1] + offset[1], box[2] + offset[0], box[3] + offset[1]),
        radius=radius,
        fill=(3, 2, 10, alpha),
    )
    base.alpha_composite(layer.filter(ImageFilter.GaussianBlur(blur)))


def glass_box(
    base: Image.Image,
    box: tuple[int, int, int, int],
    radius: int,
    color: tuple[int, int, int],
    alpha: int,
) -> None:
    layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
    ImageDraw.Draw(layer).rounded_rectangle(box, radius=radius, fill=(*color, alpha))
    base.alpha_composite(layer)


def soft_shape(base: Image.Image, draw_fn, blur: float) -> None:
    layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
    draw_fn(ImageDraw.Draw(layer))
    base.alpha_composite(layer.filter(ImageFilter.GaussianBlur(blur)))


def bezier(
    p0: tuple[float, float],
    p1: tuple[float, float],
    p2: tuple[float, float],
    steps: int = 140,
) -> list[tuple[float, float]]:
    points = []
    for i in range(steps + 1):
        t = i / steps
        x = (1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0]
        y = (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1]
        points.append((x, y))
    return points


def light_trail(
    base: Image.Image,
    p0: tuple[float, float],
    ctrl: tuple[float, float],
    p1: tuple[float, float],
    color: tuple[int, int, int],
    width: float,
    strength: float,
) -> None:
    pts = [p(x, y) for x, y in bezier(p0, ctrl, p1)]
    layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    n = len(pts)
    for i in range(n - 1):
        t = i / (n - 1)
        envelope = math.sin(math.pi * t) ** 1.3
        alpha = int(255 * strength * envelope)
        w = max(1, int(width * (0.35 + 0.65 * envelope)))
        draw.line([pts[i], pts[i + 1]], fill=(*color, alpha), width=w)
    base.alpha_composite(layer.filter(ImageFilter.GaussianBlur(s(0.7))))


def tracked_text(
    draw: ImageDraw.ImageDraw,
    center: tuple[int, int],
    text: str,
    typeface: ImageFont.FreeTypeFont,
    fill: tuple[int, ...],
    tracking: int,
    baseline: bool = True,
) -> int:
    widths = [typeface.getlength(ch) for ch in text]
    total = sum(widths) + tracking * (len(text) - 1)
    x = center[0] - total / 2
    anchor = "ls" if baseline else "lm"
    for ch, w in zip(text, widths, strict=True):
        draw.text((x, center[1]), ch, font=typeface, fill=fill, anchor=anchor)
        x += w + tracking
    return int(total)


# --------------------------------------------------------------------------- #
# composition
# --------------------------------------------------------------------------- #
def paint_background(canvas: Image.Image) -> None:
    gradient = vgrad(
        (SIZE, SIZE),
        [
            (0.0, MIDNIGHT),
            (0.42, (16, 11, 36)),
            (0.78, (26, 16, 53)),
            (1.0, (17, 11, 36)),
        ],
    ).convert("RGBA")
    canvas.alpha_composite(gradient)

    add_glow(canvas, p(300, 300), 780, 760, VIOLET, 0.16, 2.5)
    add_glow(canvas, p(790, 300), 640, 620, PURPLE, 0.13, 2.5)
    add_glow(canvas, p(512, 860), 620, 430, VIOLET, 0.10, 2.6)
    add_glow(canvas, p(512, 560), 900, 900, (70, 40, 140), 0.08, 2.0)

    # very subtle concentric brand rings for atmospheric depth
    def rings(draw: ImageDraw.ImageDraw) -> None:
        draw.ellipse(b(-240, -120, 720, 840), outline=(*LAVENDER, 18), width=s(1))
        draw.ellipse(b(340, 60, 1240, 960), outline=(*LAVENDER, 12), width=s(1))

    soft_shape(canvas, rings, s(1.0))

    # cinematic rake light from the top-left
    def rake(draw: ImageDraw.ImageDraw) -> None:
        draw.polygon(
            [(0, 0), (s(760), 0), (0, s(760))],
            fill=(*LAVENDER, 16),
        )

    soft_shape(canvas, rake, s(150))

    # vignette + grain live on the background so foreground art stays crisp
    radial = ImageOps.invert(Image.radial_gradient("L")).resize((SIZE, SIZE), Image.LANCZOS)
    vignette = radial.point(lambda v: 208 + int(v * 0.184))
    dimmed = ImageChops.multiply(canvas.convert("RGB"), Image.merge("RGB", (vignette,) * 3))

    rng = random.Random(11)
    noise = Image.new("L", (SIZE // 8, SIZE // 8))
    noise.putdata([rng.randint(0, 255) for _ in range((SIZE // 8) ** 2)])
    noise = noise.resize((SIZE, SIZE), Image.NEAREST).filter(ImageFilter.GaussianBlur(1))
    grained = Image.blend(
        dimmed, ImageChops.screen(dimmed, Image.merge("RGB", (noise,) * 3)), 0.012
    )
    canvas.alpha_composite(grained.convert("RGBA"))


def paint_calendar(canvas: Image.Image) -> None:
    x1, y1, x2, y2 = 108, 214, 458, 562
    face = b(x1, y1, x2, y2)
    drop_shadow(canvas, face, s(46), (s(6), s(30)), s(34), 165)

    # extruded 3D body (downward thickness slices, deepest first)
    for i in range(24, 0, -1):
        off = s(i * 0.95)
        grad_box(
            canvas,
            (face[0], face[1] + off, face[2], face[3] + off),
            s(44),
            [(0.0, (44, 26, 84)), (1.0, (18, 11, 38))],
        )

    # metallic front face
    grad_box(
        canvas,
        face,
        s(44),
        [(0.0, (104, 62, 190)), (0.34, (66, 36, 132)), (1.0, (38, 21, 80))],
    )
    ImageDraw.Draw(canvas).rounded_rectangle(
        face, radius=s(44), outline=(*LAVENDER, 90), width=s(1.1)
    )

    # rim light along the top-left edges
    def rim_light(draw: ImageDraw.ImageDraw) -> None:
        draw.line(
            [(face[0] + s(52), face[1] + s(2)), (face[2] - s(52), face[1] + s(2))],
            fill=(*LAVENDER, 215),
            width=s(2.2),
        )
        draw.line(
            [(face[0] + s(2), face[1] + s(52)), (face[0] + s(2), face[3] - s(52))],
            fill=(*LAVENDER, 110),
            width=s(1.6),
        )
        draw.line(
            [(face[2] - s(2), face[1] + s(70)), (face[2] - s(2), face[3] - s(56))],
            fill=(*LAVENDER, 70),
            width=s(1.4),
        )

    soft_shape(canvas, rim_light, s(1.6))

    # header band with binder rings
    header = (face[0], face[1], face[2], face[1] + s(104))
    grad_box(canvas, header, s(44), [(0.0, (128, 74, 228)), (1.0, (86, 44, 170))])
    ImageDraw.Draw(canvas).rectangle(
        (header[0], header[1] + s(50), header[2], header[3]), fill=(86, 44, 170, 255)
    )

    for cx in (256, 322):
        grad_box(
            canvas,
            b(cx - 8, 200, cx + 8, 250),
            s(8),
            [(0.0, (232, 224, 255)), (1.0, (160, 140, 214))],
        )
        ImageDraw.Draw(canvas).rounded_rectangle(
            b(cx - 3.5, 214, cx + 3.5, 242), radius=s(3.5), fill=(60, 34, 110, 255)
        )

    def header_gloss(draw: ImageDraw.ImageDraw) -> None:
        draw.rounded_rectangle(
            (header[0] + s(12), header[1] + s(9), header[2] - s(12), header[1] + s(38)),
            radius=s(16),
            fill=(*WHITE, 42),
        )

    soft_shape(canvas, header_gloss, s(7))

    # lavender grid panel
    panel = b(130, 332, 436, 540)
    grad_box(canvas, panel, s(26), [(0.0, (48, 31, 94)), (1.0, (26, 17, 54))])
    ImageDraw.Draw(canvas).rounded_rectangle(
        panel, radius=s(26), outline=(*LAVENDER, 55), width=s(1)
    )

    cols, rows = 5, 4
    pad, gap = 18, 9
    grid_w = (436 - 130) - pad * 2
    grid_h = (540 - 332) - pad * 2
    cell_w = (grid_w - gap * (cols - 1)) / cols
    cell_h = (grid_h - gap * (rows - 1)) / rows
    highlight = (2, 1)

    for r in range(rows):
        for c in range(cols):
            cx = 130 + pad + c * (cell_w + gap)
            cy = 332 + pad + r * (cell_h + gap)
            cell = b(cx, cy, cx + cell_w, cy + cell_h)
            if (c, r) == highlight:
                add_glow(
                    canvas, p(cx + cell_w / 2, cy + cell_h / 2), s(52), s(46), VIOLET, 0.95, 2.0
                )
                grad_box(canvas, cell, s(9), [(0.0, (178, 108, 255)), (1.0, (112, 54, 232))])
                hx = p(cx + cell_w / 2, cy + cell_h / 2)
                w = s(2.6)
                ImageDraw.Draw(canvas).line(
                    [
                        (hx[0] - s(7), hx[1] + s(0.5)),
                        (hx[0] - s(2), hx[1] + s(6)),
                        (hx[0] + s(8), hx[1] - s(6)),
                    ],
                    fill=WHITE,
                    width=w,
                    joint="curve",
                )
            else:
                glass_box(canvas, cell, s(9), (208, 190, 255), 110)
                ImageDraw.Draw(canvas).line(
                    [
                        (cell[0] + s(7), cell[1] + s(1)),
                        (cell[2] - s(7), cell[1] + s(1)),
                    ],
                    fill=(*WHITE, 30),
                    width=s(1),
                )

    # glass sheen sweeping across the face
    def sheen(draw: ImageDraw.ImageDraw) -> None:
        draw.polygon(
            [
                (face[0] + s(30), face[1] + s(120)),
                (face[0] + s(150), face[1] + s(120)),
                (face[0] + s(60), face[3] - s(20)),
                (face[0] + s(8), face[3] - s(20)),
            ],
            fill=(*WHITE, 16),
        )

    soft_shape(canvas, sheen, s(15))


def paint_clock(canvas: Image.Image) -> None:
    cx, cy, r = 772, 372, 120
    center = p(cx, cy)
    drop_shadow(canvas, b(cx - r, cy - r, cx + r, cy + r), s(r), (s(6), s(26)), s(30), 150)
    add_glow(canvas, center, s(r + 52), s(r + 52), VIOLET, 0.35, 2.2)

    grad_circle(
        canvas,
        center,
        s(r),
        [(0.0, (178, 136, 255)), (0.5, (96, 56, 190)), (1.0, (48, 26, 100))],
    )
    ImageDraw.Draw(canvas).ellipse(
        b(cx - r, cy - r, cx + r, cy + r), outline=(*LAVENDER, 130), width=s(1.4)
    )

    face_r = r - 15
    grad_circle(
        canvas,
        center,
        s(face_r),
        [(0.0, (38, 26, 74)), (0.55, (24, 16, 50)), (1.0, (14, 10, 30))],
    )
    ImageDraw.Draw(canvas).ellipse(
        b(cx - face_r, cy - face_r, cx + face_r, cy + face_r),
        outline=(*WHITE, 34),
        width=s(1),
    )

    # ticks
    draw = ImageDraw.Draw(canvas)
    for i in range(60):
        angle = math.radians(i * 6)
        major = i % 5 == 0
        outer = face_r - s(10)
        inner = outer - (s(12) if major else s(6))
        x1 = center[0] + math.sin(angle) * s(inner)
        y1 = center[1] - math.cos(angle) * s(inner)
        x2 = center[0] + math.sin(angle) * s(outer)
        y2 = center[1] - math.cos(angle) * s(outer)
        draw.line(
            [(x1, y1), (x2, y2)],
            fill=(*LAVENDER, 210 if major else 70),
            width=s(2.6) if major else s(1),
        )

    def hand(angle_deg: float, length: float, base_w: float, tip_w: float, color: tuple) -> None:
        angle = math.radians(angle_deg)
        ux, uy = math.sin(angle), -math.cos(angle)
        nx, ny = -uy, ux
        tip = (center[0] + ux * s(length), center[1] + uy * s(length))
        back = (center[0] - ux * s(10), center[1] - uy * s(10))
        poly = [
            (back[0] + nx * s(base_w), back[1] + ny * s(base_w)),
            (tip[0] + nx * s(tip_w), tip[1] + ny * s(tip_w)),
            (tip[0] - nx * s(tip_w), tip[1] - ny * s(tip_w)),
            (back[0] - nx * s(base_w), back[1] - ny * s(base_w)),
        ]
        draw.polygon(poly, fill=color)
        draw.ellipse(
            b(
                tip[0] / SS - tip_w,
                tip[1] / SS - tip_w,
                tip[0] / SS + tip_w,
                tip[1] / SS + tip_w,
            ),
            fill=color,
        )

    hand(305, 62, 5.6, 3.4, (240, 235, 255))
    hand(60, 92, 4.6, 2.4, (250, 246, 255))

    # second hand
    angle = math.radians(184)
    ux, uy = math.sin(angle), -math.cos(angle)
    draw.line(
        [
            (center[0] - ux * s(20), center[1] - uy * s(20)),
            (center[0] + ux * s(94), center[1] + uy * s(94)),
        ],
        fill=(*PURPLE, 235),
        width=s(1.8),
    )

    # center cap
    grad_circle(canvas, center, s(9), [(0.0, (222, 208, 255)), (1.0, (120, 70, 230))])
    draw.ellipse(b(cx - 3, cy - 3, cx + 3, cy + 3), fill=WHITE)

    # glass highlight arc
    def arc(draw: ImageDraw.ImageDraw) -> None:
        draw.arc(
            b(cx - r + 4, cy - r + 4, cx + r - 4, cy + r - 4),
            start=198,
            end=296,
            fill=(*WHITE, 105),
            width=s(2.4),
        )
        draw.arc(
            b(cx - r + 2, cy - r + 2, cx + r - 2, cy + r - 2),
            start=208,
            end=268,
            fill=(*WHITE, 190),
            width=s(2.0),
        )

    soft_shape(canvas, arc, s(0.8))


def paint_badge(canvas: Image.Image) -> None:
    cx, cy, r = 506, 588, 86
    center = p(cx, cy)
    add_glow(canvas, center, s(r + 58), s(r + 58), PURPLE, 0.45, 2.1)
    drop_shadow(canvas, b(cx - r, cy - r, cx + r, cy + r), s(r), (s(6), s(22)), s(24), 150)

    grad_circle(
        canvas,
        center,
        s(r),
        [(0.0, (156, 96, 255)), (0.52, (108, 54, 222)), (1.0, (60, 28, 138))],
        opacity=0.94,
    )
    ImageDraw.Draw(canvas).ellipse(
        b(cx - r, cy - r, cx + r, cy + r), outline=(*LAVENDER, 165), width=s(2)
    )
    ImageDraw.Draw(canvas).ellipse(
        b(cx - r + 13, cy - r + 13, cx + r - 13, cy + r - 13),
        outline=(*WHITE, 60),
        width=s(1.2),
    )

    def badge_glass(draw: ImageDraw.ImageDraw) -> None:
        draw.arc(
            b(cx - r + 7, cy - r + 7, cx + r - 7, cy + r - 7),
            start=196,
            end=286,
            fill=(*WHITE, 130),
            width=s(2.6),
        )

    soft_shape(canvas, badge_glass, s(0.9))

    pts = [
        (center[0] - s(31), center[1] + s(1)),
        (center[0] - s(8), center[1] + s(25)),
        (center[0] + s(35), center[1] - s(24)),
    ]

    def check_glow(draw: ImageDraw.ImageDraw) -> None:
        draw.line(pts, fill=(*WHITE, 130), width=s(15), joint="curve")

    soft_shape(canvas, check_glow, s(8))
    ImageDraw.Draw(canvas).line(pts, fill=WHITE, width=s(9), joint="curve")
    for x, y in pts:
        ImageDraw.Draw(canvas).ellipse((x - s(4.5), y - s(4.5), x + s(4.5), y + s(4.5)), fill=WHITE)

    # sparkle
    def sparkle(draw: ImageDraw.ImageDraw) -> None:
        sx, sy = p(cx + 54, cy - 56)
        draw.line([(sx - s(9), sy), (sx + s(9), sy)], fill=(*LAVENDER, 200), width=s(1.6))
        draw.line([(sx, sy - s(9)), (sx, sy + s(9))], fill=(*LAVENDER, 200), width=s(1.6))

    soft_shape(canvas, sparkle, s(1.2))


def paint_trails(canvas: Image.Image) -> None:
    light_trail(canvas, (452, 250), (600, 158), (742, 262), LAVENDER, 2.0, 0.48)
    light_trail(canvas, (776, 498), (796, 640), (688, 768), VIOLET, 1.8, 0.42)
    light_trail(canvas, (196, 600), (150, 686), (240, 750), LAVENDER, 1.3, 0.24)


def paint_type(canvas: Image.Image) -> None:
    add_glow(canvas, p(512, 800), s(430), s(150), VIOLET, 0.22, 2.4)

    title_size = s(100)
    title_font = font(title_size, bold=True)
    tracking = s(7)
    max_width = s(736)

    while title_font.getlength("CHRONOMATE") + tracking * 9 > max_width and title_size > s(60):
        title_size -= 2
        title_font = font(title_size, bold=True)

    def title_glow(draw: ImageDraw.ImageDraw) -> None:
        tracked_text(draw, p(512, 846), "CHRONOMATE", title_font, (*VIOLET, 140), tracking)

    soft_shape(canvas, title_glow, s(13))
    tracked_text(ImageDraw.Draw(canvas), p(512, 846), "CHRONOMATE", title_font, WHITE, tracking)

    tag_font = font(s(26), bold=True)
    tag_tracking = s(6)
    tagline = "PLAN  •  FOCUS  •  ACHIEVE"
    tracked_text(
        ImageDraw.Draw(canvas),
        p(512, 900),
        tagline,
        tag_font,
        (*LAVENDER, 255),
        tag_tracking,
        baseline=False,
    )


def floor_shadow(
    canvas: Image.Image,
    box: tuple[int, int, int, int],
    alpha: int,
    blur: int,
) -> None:
    layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    ImageDraw.Draw(layer).ellipse(box, fill=(4, 2, 12, alpha))
    canvas.alpha_composite(layer.filter(ImageFilter.GaussianBlur(blur)))


def paint_bokeh(canvas: Image.Image, seed: int = 3) -> None:
    rng = random.Random(seed)
    layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    for _ in range(10):
        x, y = rng.uniform(60, 964), rng.uniform(60, 960)
        radius = rng.uniform(9, 24)
        draw.ellipse(
            b(x - radius, y - radius, x + radius, y + radius),
            fill=(*PURPLE, rng.randint(10, 22)),
        )
    canvas.alpha_composite(layer.filter(ImageFilter.GaussianBlur(s(10))))


def paint_particles(canvas: Image.Image, seed: int = 7) -> None:
    rng = random.Random(seed)
    draw = ImageDraw.Draw(canvas)
    for _ in range(70):
        x = rng.uniform(60, 964)
        y = rng.uniform(70, 960)
        if 350 < x < 690 and 720 < y < 940:  # keep the wordmark clean
            continue
        if 90 < x < 620 and 190 < y < 700:  # calendar + badge cluster
            continue
        if 640 < x < 910 and 240 < y < 510:  # clock
            continue
        radius = rng.uniform(0.7, 2.1)
        alpha = rng.randint(30, 120)
        draw.ellipse(b(x - radius, y - radius, x + radius, y + radius), fill=(*LAVENDER, alpha))
        if rng.random() < 0.18:
            arm = radius + rng.uniform(2.0, 5.0)
            draw.line(
                [(s(x - arm), s(y)), (s(x + arm), s(y))],
                fill=(*LAVENDER, alpha // 2),
                width=s(0.8),
            )
            draw.line(
                [(s(x), s(y - arm)), (s(x), s(y + arm))],
                fill=(*LAVENDER, alpha // 2),
                width=s(0.8),
            )


def finish(canvas: Image.Image) -> Image.Image:
    return canvas.convert("RGB").resize((FINAL, FINAL), Image.LANCZOS)


def main() -> None:
    canvas = Image.new("RGBA", (SIZE, SIZE), (*MIDNIGHT, 255))
    paint_background(canvas)
    paint_bokeh(canvas)
    paint_trails(canvas)
    add_glow(canvas, p(238, 250), s(300), s(280), PURPLE, 0.18, 2.3)
    floor_shadow(canvas, b(150, 546, 474, 626), 135, s(30))
    floor_shadow(canvas, b(692, 470, 862, 528), 95, s(24))

    calendar = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    paint_calendar(calendar)
    calendar = calendar.rotate(-2.5, resample=Image.BICUBIC, center=p(283, 395))
    canvas.alpha_composite(calendar)

    paint_clock(canvas)
    paint_badge(canvas)
    paint_type(canvas)
    paint_particles(canvas)
    image = finish(canvas)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    image.save(OUT, format="PNG", optimize=True)
    print(f"wrote {OUT} ({OUT.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
