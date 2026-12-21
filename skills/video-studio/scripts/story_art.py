"""Two-character reverse angles with a moving background and hand-drawn balloons."""

from functools import lru_cache

from PIL import Image, ImageDraw, ImageFilter, ImageOps
from story_actors import actor
from story_room import room
from timeline import H, W, check


@lru_cache(maxsize=1)
def background():
    return room().filter(ImageFilter.GaussianBlur(4))


def split_line(text):
    text = text.strip()
    if len(text) <= 9:
        return [text]
    # Keep the punctuation with its clause. Favour a nearby word boundary.
    options = range(max(1, len(text) - 10), min(len(text), 11))

    def cost(i):
        penalty = 0 if text[i - 1] in " ，、。！？,.:?!" else 3
        if text[i] in "，、。！？：,.:?!":
            penalty += 12
        return abs(len(text) - i * 2) + penalty

    pos = min(options, key=cost)
    return [part.strip() for part in (text[:pos], text[pos:]) if part.strip()]


def balloon(root, style, text, right, second):
    from compose import typeset

    width = W - 612 - style["safe_x"]
    masks = [typeset(root, style, line, 50, 26, width - 112, 65) for line in split_line(text)]
    w = max(290, max(m.width for m in masks) + 98)
    h = 59 + sum(m.height for m in masks) + 10 * (len(masks) - 1)
    # Draw an offset shadow and a single continuous ink edge around the tail.
    paper = Image.new("RGBA", (2 * (w + 14), 2 * (h + 55)))
    pen = ImageDraw.Draw(paper)
    for y, color, inset in [(11, "#21182f66", 0), (4, "#191322", 0), (4, "#fffdf8", 5)]:
        pen.rounded_rectangle(
            (12 + 2 * inset, 2 * (y + inset), 12 + 2 * (w - inset), 2 * (h + y - inset)),
            radius=min(h - 2 * inset, 122),
            fill=color,
        )
        x = 144 + 5 * inset
        top = 2 * (h + y)
        pen.polygon(
            [(x + 26, top - 35), (x - 8, top + 58 - 4 * inset), (x + 146 - 9 * inset, top - 36)],
            fill=color,
        )
    if right:
        paper = ImageOps.mirror(paper)
    y = 66
    for m in masks:
        mask = m.resize((2 * m.width, 2 * m.height), Image.Resampling.BICUBIC)
        x = w + 6 - m.width
        paper.paste("#191322", (x, y, x + mask.width, y + mask.height), mask)
        y += mask.height + 20
    b = paper.resize((paper.width // 2, paper.height // 2), Image.Resampling.LANCZOS)
    tilt = (3 if second else -3) * (-1 if right else 1)
    return b.rotate(tilt, Image.Resampling.BICUBIC, expand=True)


def stage(root, style, shot, cues, fps):
    """Build per-shot art once. Use the absolute frame for all animation."""
    spec = shot["dialogue"]
    right = spec["side"] == "right"
    items = []
    for j, cue in enumerate(cues):
        b = balloon(root, style, cue["text"], right, j == 1)
        x = (
            max(style["safe_x"], (666 - b.width) // 2)
            if right
            else min(W - style["safe_x"] - b.width, W - (666 + b.width) // 2)
        )
        y = (86 if len(cues) == 2 else 203) + 235 * j
        check(y + b.height <= H - style["safe_y"] - 62, "Dialogue needs more subtitle space")
        items.append((cue["start"], x, y, b))

    def draw(n):
        age = n - shot["start"]
        u = age / max(1, shot["end"] - shot["start"] - 1)
        motion = style["motion"]
        pan = round(64 + (u - 0.5) * 56 * motion * (-1 if right else 1))
        im = background().crop((pan, 0, pan + W, H))
        level = int(spec["mouth"][age]) / 9 if "mouth" in spec else 0
        sprite = actor(spec["actor"], spec["pose"], age, fps, level, motion)
        if right:
            sprite = ImageOps.mirror(sprite)
        im.paste(sprite, (W - sprite.width if right else 0, 0), sprite)
        for at, x, y, b in items:
            if n < at:
                break
            ramp = style["entry_frames"]
            if ramp and n - at < ramp and motion:
                t = (n - at + 1) / ramp
                scale = 1 - 0.38 * (1 - t) ** 3
                small = b.resize(
                    (round(scale * b.width), round(scale * b.height)), Image.Resampling.BICUBIC
                )
                x += (b.width - small.width) // 2
                y += (b.height - small.height) // 2
                b = small
            im.paste(b, (x, y), b)
        return im

    return draw
