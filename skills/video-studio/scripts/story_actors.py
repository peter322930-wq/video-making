"""Pillow-only talking presenters for a 720p stage. All artwork is drawn locally."""

from functools import lru_cache
from math import sin

from PIL import Image, ImageDraw

INK, HAIR, GLOSS = "#211f39", "#313458", "#545e92"
SKIN, LIGHT, SHADE, ROSE = "#ffcea5", "#ffe7bd", "#ec9279", "#ffa18e"
GOLD, WHITE = "#ffbc48", "#fff9e9"
COATS = {
    "kai": ("#315895", "#203e73", "#5e8ccc"),
    "lin": ("#dc513e", "#ae3937", "#ff8053"),
}


class _Plate:
    """Draw at 3x in stage coordinates, then cache only the needed rectangle."""

    def __init__(self, x, y, w, h):
        self.x, self.y = x, y
        self.image = Image.new("RGBA", (w * 3, h * 3))
        self.brush = ImageDraw.Draw(self.image)

    def point(self, x, y):
        return round((x - self.x) * 3), round((y - self.y) * 3)

    def oval(self, color, x, y, rx, ry=None):
        ry = rx if ry is None else ry
        self.brush.ellipse([self.point(x - rx, y - ry), self.point(x + rx, y + ry)], color)

    def path(self, color, start, *segments, width=0):
        # Pairs are straight ends. Four numbers mean quadratic control and end.
        x, y = start
        points = [self.point(x, y)]
        for segment in segments:
            if len(segment) == 2:
                points.append(self.point(*segment))
            else:
                a, b, u, v = segment
                for i in range(1, 17):
                    t = i / 16
                    q = 1 - t
                    points.append(
                        self.point(
                            q * q * x + 2 * q * t * a + t * t * u,
                            q * q * y + 2 * q * t * b + t * t * v,
                        )
                    )
            x, y = segment[-2:]
        if width:
            self.brush.line(points, color, width=3 * width, joint="curve")
        else:
            self.brush.polygon(points, color)

    def finish(self):
        size = self.image.width // 3, self.image.height // 3
        return self.image.resize(size, Image.Resampling.LANCZOS), self.x, self.y


# Keep related control points on the same line.
# fmt: off
@lru_cache(2)
def _shirt(who):
    a = _Plate(28, 335, 520, 415)
    main, low, high = COATS[who]
    a.path(main, (39, 748), (65, 568), (71, 492, 159, 470), (266, 431),
           (371, 433), (494, 460, 498, 539), (532, 748))
    a.path(high, (62, 591), (70, 483, 212, 454), (103, 503, 62, 591))
    a.path(low, (142, 743), (197, 665, 183, 536), (205, 629, 211, 743))
    a.path(low, (376, 742), (425, 656, 431, 546), (466, 675, 456, 742))
    a.path(SKIN, (253, 363), (253, 449), (322, 535, 371, 452), (363, 357))
    a.path(SHADE, (253, 367), (253, 430), (296, 462, 370, 441), (365, 363))
    if who == "kai":
        a.path(WHITE, (244, 439), (335, 542, 375, 444), (346, 593))
        a.path(low, (251, 420), (193, 464), (217, 557), (284, 509), (348, 595))
        a.path(high, (249, 419), (192, 462), (215, 532), (287, 492), (346, 593))
        a.path(low, (371, 425), (408, 455), (424, 541), (378, 506), (345, 595))
        a.path(high, (370, 425), (411, 455), (422, 528), (373, 494), (345, 595))
        a.path(low, (345, 591), (345, 744), width=4)
        for y in (608, 682):
            a.oval(WHITE, 358, y, 6)
        a.path(high, (224, 587), (303, 593), (302, 663), (260, 694, 223, 658))
        a.path(main, (225, 595), (302, 601), (300, 661), (260, 688, 225, 657))
    else:
        a.path(low, (228, 443), (322, 576, 392, 444), width=27)
        a.path("#ffb165", (232, 441), (320, 560, 387, 443), width=13)
        for y in (577, 638):
            a.path(high, (194, y), (325, y + 37, 432, y), width=18)
            a.path("#ffc980", (196, y + 17), (316, y + 53, 430, y + 17), width=4)
    return a.finish()


@lru_cache(2)
def _head(who):
    a = _Plate(53, 29, 456, 433)
    bob = who == "lin"
    if bob:
        a.path(INK, (105, 230), (103, 67, 281, 68), (451, 54, 461, 226),
               (452, 355, 497, 403), (459, 459, 381, 437), (343, 391),
               (263, 393), (230, 461, 90, 432), (116, 406, 118, 373), (87, 404, 62, 394),
               (104, 345, 105, 230))
        a.path(HAIR, (132, 253), (149, 374, 111, 419), (159, 414, 161, 373),
               (172, 395, 164, 416), (219, 388), (190, 260))
        a.path(HAIR, (447, 242), (447, 373, 476, 408), (426, 404, 422, 331))
    else:
        a.oval(INK, 282, 230, 167, 160)
    a.oval(SHADE, 437, 283, 23, 39)
    a.path(SKIN, (156, 241), (182, 88, 331, 118), (459, 114, 444, 277),
           (461, 361, 377, 405), (341, 430, 283, 409), (148, 369, 156, 241))
    a.path(SHADE, (174, 267), (176, 374, 316, 417), (170, 394, 165, 281))
    a.path("#ffb08b", (174, 161), (373, 121), (444, 221), (389, 223, 348, 176),
           (305, 222, 252, 224), (269, 199), (207, 228, 177, 281))
    a.oval("#ffbe93", 151, 296, 34, 42)
    a.path(SHADE, (131, 293), (141, 277, 162, 296), (143, 292, 149, 314), width=6)
    for x, y, w in ((236, 304, 30), (423, 298, 19)):
        a.oval(ROSE, x, y, w, 13)
        for j in (-9, 0, 9):
            a.path("#e77d72", (x + j-3, y + 5), (x + j+3, y - 5), width=2)
    a.path(SHADE, (349, 276), (349, 286, 362, 299), (360, 309, 340, 305), (349, 299, 349, 276))
    a.oval(LIGHT, 356, 295, 5, 3)
    if bob:
        a.path(HAIR, (122, 278), (74, 188, 149, 112), (197, 56, 289, 68),
               (377, 44, 427, 126), (479, 187, 451, 279), (433, 208, 376, 165),
               (388, 193, 415, 208), (365, 203, 342, 154), (304, 198, 261, 205),
               (286, 189, 292, 171), (250, 209, 207, 211), (185, 235, 192, 291),
               (202, 352, 179, 376), (190, 332, 161, 281), (146, 252, 122, 278))
        a.path(GLOSS, (132, 211), (152, 93, 275, 80), (201, 111, 190, 158),
               (217, 128), (159, 198), (162, 172))
        a.path(GLOSS, (304, 80), (393, 71, 425, 165), (388, 119), (396, 141))
        for k in (0, 20):
            a.path(GOLD, (148-k, 154+k), (188-k, 189+k), width=9)
        a.oval(GOLD, 150, 331, 11)
        a.oval(WHITE, 147, 328, 4)
    else:
        a.path(HAIR, (170, 302), (151, 253, 119, 270), (105, 245, 111, 209),
               (91, 222, 67, 219), (98, 197, 111, 138), (113, 164, 126, 164),
               (131, 111, 202, 92), (243, 84, 262, 48), (276, 59, 271, 79),
               (333, 49, 388, 73), (362, 85), (438, 79, 469, 169),
               (462, 166, 454, 158), (472, 211, 441, 224), (418, 182, 362, 152),
               (371, 178, 407, 199), (346, 193, 326, 159), (281, 206, 236, 209),
               (265, 186, 271, 164), (242, 204, 190, 223), (194, 280, 170, 302))
        a.path(GLOSS, (120, 199), (141, 114, 240, 104), (193, 133),
               (283, 74, 341, 76), (301, 96, 284, 122), (320, 109),
               (282, 149, 219, 157), (245, 134), (164, 157, 146, 193), (158, 162))
        a.path(GLOSS, (353, 97), (418, 85, 439, 152), (391, 121), (401, 139))
        a.path("#7687ad", (193, 142), (222, 116, 270, 101), (235, 124), (242, 125))
    return a.finish()


# fmt: on
@lru_cache(80)
def _eyes(who, pose, blink):
    a = _Plate(215, 177, 232, 120)
    for side in (-1, 1):
        x, y = 331 + side * 69, 261 - 3 * side
        lift = 9 if pose == "surprise" or (side > 0 and pose == "ask") else 0
        slope = -9 if pose == "ask" else side * 4
        a.path(
            HAIR,
            (x - 29, y - 39 - lift - slope),
            (x, y - 56 - lift, x + 28, y - 42 - lift + slope),
            (x + 23, y - 35 - lift + slope),
            (x, y - 43 - lift, x - 29, y - 39 - lift - slope),
        )
        if pose == "smile" or blink == 8:
            a.path(
                INK, (x - 18, y + 5), (x, y + 19 if blink == 8 else y - 23, x + 18, y + 4), width=7
            )
            continue
        height = 1 - blink / 8
        if pose == "surprise":
            a.oval(WHITE, x, y, 25, 28 * height)
        a.oval(INK, x + 4, y, 14 if who == "lin" else 12, 21 * height)
        a.oval("#64506a", x + 4, y + 11 * height, 7, 5 * height)
        a.oval(WHITE, x + 8, y - 10 * height, 4, 4 * height)
        if who == "lin":
            a.path(
                INK,
                (x + 4, y - 15 * height),
                (x + 4 + side * 23, y - 24 * height),
                (x + 4 + side * 16, y - 10 * height, x + 4, y - 9 * height),
            )
    return a.finish()


@lru_cache(112)
def _mouth(pose, level):
    a = _Plate(280, 316, 118, 83)
    lip = "#783645"
    if not level:
        bend = {"smile": 380, "ask": 331, "explain": 364, "surprise": 346}[pose]
        a.path(lip, (311, 345), (343, bend, 369, 342), width=6)
    elif pose in ("ask", "surprise"):
        a.oval(lip, 340, 348, 15 + level * 0.26, 4 + level)
        if level > 7:
            a.oval("#f67c74", 340, 350 + level * 0.56, 11, level * 0.34)
    else:
        width = 40 if pose == "smile" else 33
        a.path(
            lip,
            (340 - width, 339),
            (337, 351, 340 + width, 337),
            (347, 357 + level * 3, 340 - width, 339),
        )
        if level > 5:
            a.path(WHITE, (315, 344), (340, 349, 364, 343), (341, 356, 315, 344))
        if level > 10:
            a.oval("#ef7372", 343, 344 + 1.25 * level, 13, level * 0.21)
    return a.finish()


# fmt: off
@lru_cache(8)
def _gesture(who, pose):
    a = _Plate(280, 256, 316, 504)
    main, low, high = COATS[who]
    if pose == "ask":
        a.path(SHADE, (300, 384), (308, 371, 324, 380), (378, 404), (345, 433),
               (294, 419, 312, 406))
        a.path(SKIN, (370, 517), (347, 466), (286, 430, 305, 414), (315, 407, 342, 422),
               (291, 391, 311, 381), (325, 378, 377, 405), (404, 411, 409, 446), (446, 507))
        a.path(SHADE, (323, 413), (355, 433), width=4)
        a.path(low, (343, 508), (438, 466), (527, 655), (554, 748, 422, 750))
        a.path(main, (365, 502), (440, 469), (521, 654), (554, 746, 446, 746))
        a.path(high, (349, 508), (441, 469), width=13)
    else:
        a.path(SKIN, (449, 551), (458, 449), (513, 446), (524, 546))
        if pose == "explain":
            a.path(SKIN, (461, 477), (405, 397, 426, 392), (435, 385, 456, 411),
                   (463, 321), (463, 286, 481, 293), (489, 297, 486, 375),
                   (502, 365, 511, 385), (531, 376, 535, 398),
                   (555, 398, 541, 435), (509, 481))
            for j in range(3):
                x = 482 + j * 23
                a.path(SHADE, (x, 378+j * 10), (x - 5, 418+j * 5, x + 12, 414+j * 6), width=4)
        else:
            a.path(SKIN, (462, 478), (400, 385, 418, 378), (426, 372, 451, 400),
                   (451, 324), (455, 286, 469, 311), (479, 361), (474, 293),
                   (486, 260, 500, 292), (502, 360), (514, 308), (535, 280, 538, 316),
                   (528, 373), (553, 335), (577, 326, 574, 353), (550, 424, 511, 476))
        a.path(SHADE, (452, 404), (477, 409, 474, 439), width=4)
        a.path(low, (385, 730), (427, 509), (549, 520), (553, 726, 495, 745))
        a.path(main, (414, 731), (447, 509), (548, 521), (557, 735, 483, 744))
        a.path(high, (427, 512), (549, 523), width=15)
    return a.finish()


# fmt: on
def actor(who, pose, frame, fps, mouth, motion=1.0):
    """Return a fresh 600x720 RGBA portrait. Use a shot-relative frame number."""
    if who not in COATS or pose not in ("ask", "smile", "surprise", "explain"):
        raise ValueError("Unknown presenter or gesture")
    if fps <= 0 or frame < 0 or not 0 <= motion <= 2 or not 0 <= mouth <= 1:
        raise ValueError("Invalid frame, fps, motion or mouth opening")
    t = frame / fps + (0.19 if who == "lin" else 0.0)
    breath = round(3 * motion * sin(3.3 * t))
    nod = round(motion * (3 * sin(4.2 * t) + 2 * sin(7 * t)))
    sway = round(3 * motion * sin(2.9 * t))
    beat = max(0, 1 - abs((t % 2.77) - 1.27) / 0.1)
    blink = round(8 * beat * min(1, motion))
    image = Image.new("RGBA", (600, 720))

    def put(plate, x=0, y=0):
        layer, left, top = plate
        image.alpha_composite(layer, (left + x, top + y + breath))

    put(_shirt(who))
    put(_head(who), sway, nod)
    put(_eyes(who, pose, blink), sway, nod)
    put(_mouth(pose, round(24 * mouth)), sway, nod)
    lift = round(7 * motion * sin(4 * t))
    put(_gesture(who, pose), sway + (0 if pose == "ask" else 13), nod if pose == "ask" else lift)
    return image
