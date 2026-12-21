"""Original isometric parcel journey. All coordinates are in 720p design pixels."""

from math import cos, pi, sin

from PIL import Image, ImageDraw

PAPER, INK, TEAL, RED = "#F7F4EB", "#102C39", "#00786C", "#F15C34"
MILK, MINT, SEA = "#FFFEF5", "#C6E2D8", "#65BEAF"
KRAFT = ("#FFDB78", "#F5B448", "#DF8B35")
STEEL = (MILK, MINT, SEA)
ENAMEL = (SEA, TEAL, "#005551")


def paint(index):
    """Return a clean RGB plate with the title and subtitle areas left empty."""
    if type(index) is not int or not 0 <= index < 4:
        raise ValueError("Expected a parcel illustration index from 0 to 3")
    ox, oy = [(916, 390), (913, 386), (946, 410), (956, 416)][index]
    scale = 3
    tile = Image.new("RGB", (640 * scale, 500 * scale), PAPER)
    pen = ImageDraw.Draw(tile)

    def point(p):
        x, y = p if len(p) == 2 else (ox + p[0] - p[1], oy + 0.47 * (p[0] + p[1]) - p[2])
        return round((x - 600) * scale), round((y - 75) * scale)

    def line(color, width, *pts):
        pen.line(list(map(point, pts)), color, round(width * scale), joint="curve")

    def poly(color, *pts, edge=0):
        pen.polygon(list(map(point, pts)), color)
        if edge:
            line(INK, edge, *pts, pts[0])

    def dot(color, x, y, r):
        pen.ellipse((point((x - r, y - r)), point((x + r, y + r))), color)

    def box(x, y, z, w, d, h, colors, edge=1.65):
        u, v, t = x + w, y + d, z + h
        poly(colors[1], (x, v, z), (u, v, z), (u, v, t), (x, v, t), edge=edge)
        poly(colors[2], (u, y, z), (u, v, z), (u, v, t), (u, y, t), edge=edge)
        poly(colors[0], (x, y, t), (u, y, t), (u, v, t), (x, v, t), edge=edge)

    def carton(x, y, z, s):
        def side(a, b):
            return (x + a * s, y + s, z + b * s)

        def end(a, b):
            return (x + s, y + a * s, z + b * s)

        top = z + 0.89 * s
        box(x, y, z, s, s, 0.89 * s, KRAFT)
        for a, b, color in ((0.41, 0.59, TEAL), (0.49, 0.505, INK)):
            poly(color, (x, y + a * s, top), end(a, 0.89), end(b, 0.89), (x, y + b * s, top))
            tape = INK if color == INK else "#05645B"
            poly(tape, end(a, 0.89), end(a, 0.59), end(b, 0.59), end(b, 0.89))
        poly(MILK, side(0.10, 0.77), side(0.55, 0.77), side(0.55, 0.44), side(0.10, 0.44))
        for a in (0.15, 0.18, 0.22, 0.24, 0.29, 0.33, 0.37, 0.39, 0.415, 0.46):
            line(INK, max(1, 0.012 * s), side(a, 0.72), side(a, 0.61))
        line(TEAL, s * 0.024, side(0.15, 0.54), side(0.36, 0.54))
        for a in (0.17, 0.31):
            line(INK, s * 0.02, end(a, 0.13), end(a, 0.29))
            poly(INK, end(a - 0.048, 0.25), end(a, 0.33), end(a + 0.048, 0.25))
        line(INK, s * 0.018, end(0.10, 0.09), end(0.38, 0.09))
        poly(RED, side(0.72, 0.16), side(0.90, 0.16), side(0.90, 0.33), side(0.72, 0.33))
        line(MILK, 0.023 * s, side(0.76, 0.25), side(0.86, 0.25))

    def rays(x, y):
        for a in (-1.27, -0.74, -0.21):
            line(RED, 5, (x + 20 * cos(a), y + 20 * sin(a)), (x + 46 * cos(a), y + 46 * sin(a)))

    # Offset ink shadow and a fine screen of dots along its exposed edge.
    if index == 1:
        poly("#DDE6D9", (-196, -54, -40), (182, -54, -40), (182, 74, -40), (-196, 74, -40))
    elif index == 2:
        poly("#DDE6D9", (-202, -69, 0), (178, -69, 0), (178, 94, 0), (-202, 94, 0))
    else:
        a, b = (185, 97) if index == 0 else (198, 88)
        poly("#DDE6D9", (ox - a, oy), (ox + 12, oy - b), (ox + a, oy), (ox - 12, oy + b))
    sy = oy + [61, 61, 38, 61][index]
    for row in range(7):
        for i in range(13):
            dot("#7FAFA2", ox - 112 + 9 * i - 6 * row, sy + 4 * i - 6 * row, 1.5)

    if index == 0:
        dot(TEAL, 651, 346, 10)
        dot(MILK, 651, 346, 4)
        for x in range(672, 1165, 24):
            line(TEAL, 3, (x, 346), (x + 12, 346))
        line(TEAL, 4, (1165, 335), (1176, 346), (1165, 357))
        carton(-91, -91, 6, 182)
        rays(1097, 201)
    elif index == 1:
        for x in (-180, -7, 160):
            for y in (-60, 46):
                box(x, y, -40, 18, 14, 70, ENAMEL)
        box(-207, -61, 10, 414, 122, 32, ENAMEL)
        for x in range(-201, 200, 16):
            box(x, -56, 42, 14, 112, 4, STEEL, 1)
        box(4, -75, 38, 24, 15, 157, ENAMEL)
        for x, s in [(-191, 75), (-74, 95), (94, 78)]:
            carton(x, -s / 2, 46, s)
        box(4, 60, 38, 24, 15, 157, ENAMEL)
        box(-1, -77, 185, 34, 154, 29, STEEL)
        box(4, -23, 214, 24, 46, 12, (KRAFT[0], RED, "#B84529"))
        for x in (-193, -165, 105, 133, 161):
            line(MILK, 3, (x, 61, 33), (x + 9, 61, 25), (x, 61, 17))
    elif index == 2:
        for x in range(-181, 177, 67):
            line(TEAL, 4, (x, 113, 0), (x + 37, 113, 0))
        rim = [(cos(i * pi / 24), sin(i * pi / 24)) for i in range(48)]
        poly(INK, *[(123 + 31 * u, -49, 30 + 31 * v) for u, v in rim])
        box(-185, -75, 29, 351, 150, 27, (TEAL, INK, INK))
        box(-185, -76, 56, 208, 152, 132, ENAMEL)
        chevron = [(0, 164), (20, 164), (39, 137), (20, 110), (0, 110), (19, 137)]
        for x in (-165, -142, -119):
            poly(MILK, *[(x + u, 76, v) for u, v in chevron])
        box(24, -73, 51, 151, 146, 57, KRAFT)
        poly(KRAFT[1], (30, 73, 108), (30, 73, 185), (117, 73, 185), (163, 73, 108), edge=2)
        poly(KRAFT[0], (30, 73, 185), (30, -73, 185), (117, -73, 185), (117, 73, 185), edge=2)
        poly(INK, (117, 73, 185), (117, -73, 185), (163, -73, 108), (163, 73, 108), edge=2)
        poly(TEAL, (118, 62, 178), (118, -62, 178), (152, -62, 120), (152, 62, 120))
        poly(INK, (43, 73, 115), (43, 73, 173), (110, 73, 173), (144, 73, 115), edge=2)
        line(INK, 4, (44, 73, 101), (63, 73, 101))
        for y in (-58, 37):
            line(MILK, 9, (175, y, 84), (175, y + 21, 84))
        box(172, -76, 37, 10, 152, 15, (MINT, INK, INK))
        for z in (66, 73, 80):
            line(INK, 3, (175, -25, z), (175, 25, z))
        line(SEA, 9, (146, -2, 132), (123, -31, 169))
        line(SEA, 3, (146, 10, 132), (123, -19, 169))
        for x in (-129, 116):
            for r, color in [(37, INK), (22, MINT), (13, TEAL), (6, INK)]:
                poly(color, *[(x + r * u, 80, 37 + r * v) for u, v in rim])
        for j in range(3):
            line(RED, 4, (624 + j * 12, 222 + j * 21), (672 + j * 6, 244 + j * 18))
    else:
        box(-136, -16, 0, 300, 150, 15, STEEL)
        box(-136, -16, 15, 300, 30, 232, (MINT, "#E7DDC7", SEA))
        box(-78, 14, 15, 168, 9, 221, ENAMEL)
        box(-64, 23, 26, 140, 4, 197, ENAMEL)
        box(-44, 27, 152, 100, 5, 40, STEEL)
        box(53, 27, 119, 13, 11, 13, KRAFT)
        box(-127, 48, 15, 47, 47, 49, (INK, RED, "#B84732"))
        leaf = [(0, 0), (18, 12), (47, 18), (72, 13), (100, 0), (78, -11), (40, -16), (20, -13)]
        for dx, dy in [(-50, -55), (-3, -102), (39, -72)]:
            points = [
                (779 + (u * dx + v * dy) / 100, 342 + (u * dy - v * dx) / 100) for u, v in leaf
            ]
            poly(TEAL, *points, edge=1.3)
            line(INK, 1.5, (779, 342), (779 + 0.72 * dx, 342 + 0.72 * dy))
        carton(-4, 31, 15, 103)
        dot(INK, 1100, 204, 59)
        dot(RED, 1100, 201, 57)
        line(MILK, 12, (1072, 202), (1092, 222), (1130, 180))
        rays(1148, 154)
    result = Image.new("RGB", (1280, 720), PAPER)
    result.paste(tile.resize((640, 500), Image.Resampling.LANCZOS), (600, 75))
    return result
