"""Four original 720p parcel-tracking screens for the website walkthrough."""

from pathlib import Path

from compose import font_path
from PIL import Image, ImageDraw, ImageFont

# Safe annotation areas (x, y, width, height) for input, action and result.
BOXES = [None, [76, 294, 462, 96], [546, 294, 188, 96], [76, 406, 658, 148]]
PAPER, INK, TEAL, ORANGE = "#F7F4EB", "#102C39", "#00786C", "#F15C34"


def paint(index):
    """Return a fresh RGB still. Keep the bottom 150 pixels free for captions."""
    if type(index) is not int or index not in range(len(BOXES)):
        raise ValueError("Expected a tracking state from 0 through 3")
    image = Image.new("RGB", (2560, 1440), PAPER)
    draw = ImageDraw.Draw(image)
    face = font_path(Path("."), {"font": None}, "abc")
    muted, white, mint = "#536B71", "#FFFFFF", "#D4EBDF"

    def xy(coords):
        return tuple(2 * v for v in coords)

    def text(x, y, label, size, color=INK, anchor="lm"):
        font = (
            ImageFont.truetype(face, 2 * size) if face else ImageFont.load_default(size=2 * size)
        )
        draw.text(xy((x, y)), label, color, font, anchor=anchor)

    def line(points, color=INK, width=2):
        draw.line(xy(points), color, width * 2, joint="curve")

    def poly(points, color):
        draw.polygon(xy(points), color)

    def dot(x, y, r, color):
        draw.ellipse(xy((x - r, y - r, x + r, y + r)), color)

    # Ribbon mark and site navigation.
    poly((84, 48, 106, 36, 128, 48, 106, 60), ORANGE)
    poly((84, 53, 104, 64, 104, 87, 84, 76), TEAL)
    poly((108, 64, 128, 53, 128, 76, 108, 87), INK)
    text(144, 62, "LOOP PARCEL", 27)
    text(764, 62, "Tracking", 19, TEAL)
    text(903, 62, "Shipping", 19)
    text(1044, 62, "Help", 19)
    draw.rounded_rectangle(xy((1120, 44, 1196, 80)), 36, mint)
    text(1158, 62, "DEMO", 15, TEAL, "mm")
    line((84, 109, 1196, 109), "#CDD6CF", 1)
    line((764, 108, 853, 108), TEAL, 4)

    text(80, 184, "Track a parcel", 67)
    text(84, 254, "Enter the number from your shipping label.", 23, muted)
    draw.rounded_rectangle(
        xy((84, 302, 530, 382)), 28, white, TEAL if index == 1 else "#9FB4B0", 4
    )
    field = "LP20947316" if index else "Tracking number"
    text(108, 342, field, 28 if index else 25, INK if index else muted)
    draw.rounded_rectangle(xy((554, 302, 726, 382)), 28, INK if index == 2 else TEAL)
    if index == 2:
        dot(687, 342, 18, ORANGE)
    text(577, 342, "Track", 27, white)
    line((678, 342, 696, 342), white, 3)
    line((688, 333, 697, 342, 688, 351), white, 3)

    if index == 3:
        draw.rounded_rectangle(xy((84, 414, 726, 546)), 28, mint)
        dot(121, 451, 17, TEAL)
        line((112, 451, 119, 458, 131, 444), white, 3)
        text(150, 451, "Delivered", 28, TEAL)
        text(700, 451, "12 Jun  /  14:32", 20, INK, "rm")
        line((120, 491, 686, 491), TEAL, 3)
        for x, label, anchor in [
            (120, "Collected", "lm"),
            (403, "In transit", "mm"),
            (686, "Delivered", "rm"),
        ]:
            dot(x, 491, 8, TEAL)
            text(x, 518, label, 16, INK, anchor)
    else:
        dot(98, 443, 14, muted)
        dot(98, 443, 12, PAPER)
        text(98, 443, "?", 18, muted, "mm")
        text(125, 443, "Where can I find my tracking number?", 18, muted)

    # Parcel with two-tone packing tape and a miniature shipping label.
    dot(998, 344, 195, mint)
    for x, y in ((836, 269), (850, 283), (820, 297)):
        line((x, y, 942, y), white, 5)
    draw.ellipse(xy((855, 443, 1140, 492)), "#ABD2C2")
    poly((880, 302, 996, 244, 1112, 302, 996, 360), "#FFD799")
    poly((880, 302, 996, 360, 996, 475, 880, 417), "#F5AF65")
    poly((996, 360, 1112, 302, 1112, 417, 996, 475), "#DA8546")
    poly((924, 280, 956, 264, 1072, 322, 1040, 338), ORANGE)
    poly((1040, 338, 1072, 322, 1072, 367, 1065, 365, 1056, 375, 1048, 373, 1040, 383), "#AE4129")
    poly((899, 337, 962, 369, 962, 416, 899, 384), white)
    for n in (0, 4, 7, 13, 17, 21, 26, 31, 34, 38, 42, 46):
        line((907 + n, 349 + n / 2, 907 + n, 365 + n / 2), INK, 1 + n % 3)
    line((907, 373, 940, 389), TEAL, 4)
    draw.arc(xy((787, 201, 1218, 488)), 190, 301, TEAL, 6)
    dot(791, 321, 12, ORANGE)
    poly((1069, 212, 1141, 212, 1105, 272), TEAL)
    dot(1105, 208, 37, TEAL)
    dot(1105, 208, 15, white)
    if index == 3:
        line((1096, 208, 1103, 214, 1114, 201), TEAL, 4)
    return image.resize((1280, 720), Image.Resampling.LANCZOS)
