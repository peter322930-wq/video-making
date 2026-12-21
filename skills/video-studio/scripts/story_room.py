"""A hand-built sunset café plate with 128 pixels of horizontal camera travel."""

from functools import lru_cache
from random import Random

import numpy as np
from PIL import Image, ImageDraw

WOOD = "#532c3c"
INK = "#281f39"
BRASS = "#e99650"


@lru_cache(maxsize=1)
def room() -> Image.Image:
    """Return the shared RGB background. Crop it before compositing actors."""
    rng = Random(137)
    art = Image.new("RGB", (2816, 1440), "#17434b")
    pen = ImageDraw.Draw(art, "RGBA")

    def box(x, y, w, h, fill, radius=0):
        pen.rounded_rectangle((2 * x, 2 * y, 2 * (x + w), 2 * (y + h)), radius * 2, fill)

    def oval(x, y, rx, ry, fill):
        pen.ellipse((2 * (x - rx), 2 * (y - ry), 2 * (x + rx), 2 * (y + ry)), fill)

    def shape(fill, *points):
        pen.polygon([(2 * x, 2 * y) for x, y in points], fill)

    # Hand-glazed tile and a dark wood window with brass trim.
    for x in range(-28, 1408, 62):
        for y in range(8, 540, 62):
            box(x, y, 59, 59, rng.choice(["#20615d", "#1c585a", "#206561"]), 5)
            box(x + 4, y + 3, 43, 2, "#9ad1a34c", 1)
    box(289, 0, 830, 461, INK)
    box(300, 0, 808, 447, BRASS)
    sky = Image.new("RGB", (1, 5))
    sky.putdata([(25, 32, 86), (71, 62, 133), (189, 89, 124), (255, 168, 88), (179, 63, 91)])
    art.paste(sky.resize((1576, 844), Image.Resampling.BILINEAR), (620, 48))
    for _ in range(68):
        oval(rng.randrange(312, 1096), rng.randrange(30, 232), 1, 1, "#ffe3b7bb")
    oval(751, 183, 42, 42, "#ffda84")
    for x, y in [(377, 193), (662, 212), (840, 158)]:
        shape("#ffb19c99", (x, y), (x + 68, y - 7), (x + 88, y - 5), (x + 179, y - 9), (x + 90, y))
    for layer, color in enumerate(("#98547b", "#593964", "#282344")):
        x = 310
        while x < 1098:
            w = min(rng.randrange(36, 94), 1098 - x)
            y = rng.randrange(220, 328) + layer * 50
            box(x, y, w, 446 - y, color)
            box(x + w // 4, y - 9, w // 2, 12, color)
            box(x, y, w // 4, 446 - y, "#190d353f")
            for a in range(x + 5, x + w - 7, 12):
                for b in range(y + 10, 440, 15):
                    if rng.random() < 0.46:
                        box(a, b, 6, 5, rng.choice(["#f9b45e", "#fca87583", "#9e99cc97"]))
            x += w
    for x in (493, 902):
        box(x, 24, 14, 422, WOOD)
        box(x, 24, 2, 422, "#d47755")
    for y in (37, 54, 71, 88):
        box(308, y, 790, 11, "#412844")
        box(308, y, 790, 2, "#9d534f")
    box(982, 20, 2, 139, INK)
    oval(983, 159, 5, 9, BRASS)
    box(0, 0, 1408, 25, WOOD)
    box(0, 23, 1408, 6, BRASS)
    box(263, 444, 882, 38, WOOD, 8)
    box(263, 444, 882, 6, BRASS, 3)

    def plant(x, y):
        for dx, dy in [(-54, -115), (22, -141), (64, -106), (-45, -77), (24, -83)]:
            dx *= -1 if x < 700 else 1
            dy += rng.randint(-9, 12)
            pen.line((2 * x, 2 * y - 62, 2 * (x + dx), 2 * (y + dy)), "#225147", 6)
            tip = (x + dx, y + dy)
            leaf = [
                (x, y - 43),
                (x + dx * 0.37 - 13, y + dy * 0.8),
                tip,
                (x + dx * 0.63 + 14, y + dy * 0.8),
            ]
            shape("#226552", *leaf)
            shape("#79ad68", *leaf[:3])
        shape("#c4563b", (x - 34, y - 50), (x + 34, y - 50), (x + 24, y), (x - 24, y))
        box(x - 38, y - 53, 76, 11, "#ef8751", 3)

    for side in (13, 1143):
        for y in (211, 392):
            x = side
            while x < side + 220:
                h, w = rng.randrange(60, 131), rng.randrange(14, 28)
                box(x, y - h, w, h, rng.choice(["#d06444", "#b48058", "#403461", "#187479"]), 3)
                for row in (y - h + 9, y - h + 15, y - 12):
                    box(x, row, w, 2, "#ffce7db8")
                x += w + 2
            box(side - 12, y, 269, 19, WOOD, 3)
            box(side - 12, y, 269, 4, BRASS)
    for x in (431, 977):
        plant(x, 444)
    # Brass pendants, upholstered bench and a table edge.
    for x in (321, 1087):
        box(x - 3, 0, 6, 118, INK)
        box(x - 19, 87, 38, 35, BRASS, 6)
        pen.pieslice((2 * x - 166, 212, 2 * x + 166, 526), 180, 360, "#123d44")
        box(x - 83, 184, 166, 23, "#123d44")
        box(x - 89, 188, 178, 9, "#6c423c", 4)
        shape("#ffac3d1a", (x - 79, 212), (x + 79, 212), (x + 150, 444), (x - 150, 444))
        oval(x, 209, 94, 21, BRASS)
        oval(x, 209, 84, 16, "#fff394")
        oval(x, 206, 26, 24, "#fff9cd")
    box(0, 484, 1408, 236, WOOD)
    for x in range(-23, 1408, 97):
        box(x, 496, 95, 194, "#953f49", 21)
        box(x + 7, 499, 81, 7, "#da6750", 4)
        oval(x + 47, 562, 7, 7, WOOD)
    box(0, 646, 1408, 74, "#bb694a")
    box(0, 646, 1408, 7, "#ffb869")
    for _ in range(42):
        box(rng.randrange(1408), rng.randrange(654, 720), rng.randrange(31, 185), 1, "#670d2e35")

    rgb = np.array(art.resize((1408, 720), Image.Resampling.LANCZOS), dtype=np.float32)
    y, x = np.ogrid[:720, :1408]
    for cx, cy, width in [(321, 218, 131), (1087, 218, 131), (751, 204, 172)]:
        glow = np.exp(-((x - cx) ** 2 + (y - cy) ** 2) / width**2)
        rgb += (glow**3 + 0.45 * glow)[..., None] * [84, 43, 11]
    rgb[496:646] *= np.linspace(1.05, 0.72, 150)[:, None, None]
    rgb[646:] += np.exp(-(((x - 704) / 347) ** 2))[..., None] * [57, 37, 16]
    rgb *= (1 - 0.14 * ((x - 704) / 704) ** 2 - 0.09 * (y / 720) ** 2)[..., None]
    rgb += np.random.default_rng(43).normal(0, 2.5, (720, 1408, 1))
    return Image.fromarray(rgb.clip(0, 255).astype(np.uint8))
