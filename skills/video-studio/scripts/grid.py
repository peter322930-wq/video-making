"""Inward, beat-divisible mosaic transition for the 720p compositor."""

from math import cos, pi, sin

from PIL import Image, ImageDraw

SIZE = (1280, 720)
# Cell indices are row-major. The left column clears first and the focal point last.
SPIRAL = (0, 3, 6, 7, 8, 5, 2, 1, 4)


def bounds(cell):
    y, x = divmod(cell, 3)
    w, h = SIZE
    return x * w // 3, y * h // 3, (x + 1) * w // 3, (y + 1) * h // 3


def orbit(tile, phase, opacity, style):
    """Draw a small, fading orbital marker at the active cell's centre."""
    # Supersample the emblem alone. The incoming and outgoing pixels stay at 1:1.
    emblem = Image.new("RGBA", (384, 384))
    pen = ImageDraw.Draw(emblem)
    angle = phase * pi
    pen.ellipse((84, 84, 300, 300), fill=style["ink"])
    pen.arc((56, 56, 328, 328), -90, -90 + phase * 360, style["paper"], 5)
    pen.ellipse((108, 108, 276, 276), fill=style["accent"])
    pen.ellipse((126, 111, 270, 255), fill=style["ink"])
    pen.ellipse((178, 178, 206, 206), fill=style["paper"])
    radius = 136
    x, y = 192 + radius * sin(2 * angle), 192 - radius * cos(2 * angle)
    pen.ellipse((x - 14, y - 14, x + 14, y + 14), fill=style["spark"])
    side = round(76 + 20 * sin(angle))
    mark = emblem.resize((side, side), Image.Resampling.LANCZOS)
    mask = mark.getchannel("A").point(lambda a: round(a * opacity))
    tile.paste(mark, ((tile.width - side) // 2, (tile.height - side) // 2), mask)


def reveal(
    last: Image.Image, current: Image.Image, age: int, duration: int, style: dict
) -> Image.Image:
    """Return one independent RGB frame. Both sources use the same pixel coordinates."""
    if last.size != SIZE or current.size != SIZE:
        raise ValueError("Mosaic requires two 1280x720 frames")
    if age < 0:
        return last.convert("RGB")
    if age >= duration - 1:
        return current.convert("RGB")

    # Integer phase arithmetic prevents drift if duration is not divisible by nine.
    done, remainder = divmod((age + 1) * len(SPIRAL), duration)
    frame = last.convert("RGB")
    for cell in SPIRAL[:done]:
        box = bounds(cell)
        frame.paste(current.crop(box), box)
    if remainder:
        box = bounds(SPIRAL[done])
        t = remainder / duration
        fade = t * t * (3 - 2 * t)
        tile = Image.blend(frame.crop(box), current.crop(box).convert("RGB"), fade)
        # Omit the marker on cuts too short to show a rise and a fall.
        if duration >= 36:
            orbit(tile, t, sin(pi * t) ** 2, style)
        frame.paste(tile, box)
    return frame
