"""Small frame compositor. All shots and captions use absolute, half-open frame ranges."""

import subprocess as sp
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps
from timeline import H, W, asset, check

FF = ["ffmpeg", "-v", "error", "-nostdin", "-xerror", "-threads", "2", "-filter_threads", "2"]


def smooth(t):
    return t * t * (3 - 2 * t)


def ease(t):
    return 1 - (1 - t) ** 3


def font_path(root, s, text):
    if s["font"]:
        return str(asset(root, s["font"]))
    if not text.isascii():
        bases = [
            "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
            "/System/Library/Fonts/PingFang.ttc",
            "C:/Windows/Fonts/msjhbd.ttc",
        ]
    else:
        bases = [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
            "C:/Windows/Fonts/arialbd.ttf",
        ]
    return next((p for p in bases if Path(p).is_file()), None)


def beat_mask(size, beats, font, origin, step):
    """Mark each text pixel with its first visible group. Cue length is capped at 200."""
    order = Image.new("L", size, len(beats))
    prefix = "".join(beat["text"] for beat in beats)
    for group in range(len(beats) - 1, 0, -1):
        prefix = prefix[: -len(beats[group]["text"])]
        if step:
            order.paste(group, (0, 0, size[0], len(prefix) * step))
        else:
            mask = Image.new("L", size)
            ImageDraw.Draw(mask).text(origin, prefix, font=font, fill=255)
            # Prefixes identify glyphs only. All edge antialiasing comes from the full run.
            order.paste(group, mask=mask.point(lambda a: 255 if a else 0))
    return order


def typeset(root, s, text, px, minpx, max_width, max_height, vertical=False, beats=None):
    path = font_path(root, s, text)
    if not path and not text.isascii():
        raise ValueError("Provide a project-relative font for non-ASCII text")
    for size in range(px, minpx - 1, -2):
        font = ImageFont.truetype(path, size) if path else ImageFont.load_default(size=size)
        lines = list(text) if vertical else [text]
        boxes = [font.getbbox(t) for t in lines]
        width = max(right - left for left, _, right, _ in boxes)
        step = max(size + 3, max(b - t for _, t, _, b in boxes))
        height = step * len(lines) if vertical else boxes[0][3] - boxes[0][1]
        if width > max_width or height > max_height or not width or not height:
            continue
        mask = Image.new("L", (width, height))
        for i, (t, (x0, y0, x1, y1)) in enumerate(zip(lines, boxes)):
            x = (width - x1 + x0) // 2 - x0
            y = i * step - y0 + ((step - y1 + y0) // 2 if vertical else 0)
            ImageDraw.Draw(mask).text((x, y), t, font=font, fill=255)
        if beats:
            mask.info["order"] = beat_mask(mask.size, beats, font, (x, y), step if vertical else 0)
        return mask
    raise ValueError(f"Text does not fit. Split or shorten: {text}")


def outlined(mask, fill, edge):
    block = Image.new("RGBA", mask.size, edge)
    block.putalpha(mask.filter(ImageFilter.MaxFilter(9)))
    block.paste(fill, (0, 0, *mask.size), mask)
    return block


def lettering(root, s, cue):
    kind = cue.get("layout", "caption")
    is_panel = kind in ("caption", "banner", "vertical")
    vert = kind == "vertical"
    max_width = min(cue.get("max_width", W), W - 2 * s["safe_x"])
    if kind in ("left", "right"):
        max_width = min(max_width, 568)
    max_height = H - 2 * s["safe_y"]
    color = cue.get("color", "paper")
    accent = s[cue.get("mark", "accent")]
    panel = s["paper" if color == "ink" else "ink"]
    pad = 20 if is_panel else 0
    if kind == "subtitle":
        body = typeset(
            root, s, cue["text"], s["caption_px"], 24, max_width - 10, 57, beats=cue.get("beats")
        )
        mask = ImageOps.expand(body, border=5)
        block = outlined(mask, s[color], panel)
        if "beats" in cue:
            block.info["groups"] = (
                mask,
                ImageOps.expand(body.info["order"], border=5),
                s[color],
                panel,
            )
        return (W - block.width) // 2, H - s["safe_y"] - block.height, block
    size = s["caption_px"] if kind == "caption" else s["title_px"]
    body = typeset(
        root,
        s,
        cue["text"],
        size,
        min(26, size),
        max_width - 2 * pad,
        max_height - 2 * pad,
        vert,
        cue.get("beats"),
    )
    label = cue.get("label")
    if label:
        small = typeset(root, s, label, 19, 14, max_width - 64, 35)
    w = max(body.width + 2 * pad, small.width + 64 if label else 0)
    h = body.height + 2 * pad + (small.height + 27 if label else 0)
    check(h <= max_height, "Text block outside safe area")
    block = Image.new("RGBA", (w, h), panel if is_panel else (0, 0, 0, 0))
    shift = (
        w - pad - body.width
        if kind == "right"
        else (w - body.width) // 2
        if kind == "center"
        else pad
    )
    draw = ImageDraw.Draw(block)
    if label:
        x = (
            w - small.width - 64
            if kind == "right"
            else (w - small.width - 64) // 2
            if kind == "center"
            else 0
        )
        draw.rectangle((x, small.height // 2 - 2, x + 44, small.height // 2 + 2), fill=accent)
        block.paste(s[color], (x + 64, 0, x + 64 + small.width, small.height), small)
    if is_panel:
        draw.rectangle((0, 0, 5, h) if not vert else (0, 0, w, 5), fill=accent)
    box = (shift, h - pad - body.height, shift + body.width, h - pad)
    if "beats" in cue:
        # Preserve the panel, label and accent while only the body changes.
        block.info["reveal"] = (box, block.crop(box), body.info["order"])
    block.paste(s[color], box, body)
    x = (
        s["safe_x"]
        if kind == "left"
        else W - s["safe_x"] - w
        if kind in ("right", "vertical")
        else (W - w) // 2
    )
    y = H - h - s["safe_y"] if kind == "caption" else (H - h) // 2
    return x, y, block


def overlay(frame, s, cue, block, n):
    x, y, b = block
    if cue.get("layout") == "subtitle":
        beats = cue.get("beats")
        if beats and n < beats[-1]["at"]:
            mask, order, fill, edge = b.info["groups"]
            count = sum(beat["at"] <= n for beat in beats)
            visible = mask.copy()
            visible.paste(0, (0, 0, *mask.size), order.point(lambda i: 255 if i > count else 0))
            b = outlined(visible, fill, edge)
        frame.paste(b, (x, y), b)
        return
    if "beats" in cue:
        beats = cue["beats"]
        if n < beats[-1]["at"]:
            count = sum(beat["at"] <= n for beat in beats)
            box, background, order = b.info["reveal"]
            b = b.copy()
            b.paste(background, box, order.point(lambda i: 255 if i > count else 0))
        frame.paste(b, (x, y), b)
        return
    duration = min(s["entry_frames"], (cue["end"] - cue["start"]) // 2)
    t = ease(min(1, (n - cue["start"] + 1) / duration)) if duration else 1
    if t < 1:
        # Reveal from the reading edge, keeping the moving fragment inside its final bounds.
        if cue.get("layout") == "vertical":
            b = b.crop((0, 0, b.width, max(1, round(b.height * t))))
        elif cue.get("layout") == "right":
            start = round((b.width - 1) * (1 - t))
            x += start
            b = b.crop((start, 0, b.width, b.height))
        else:
            b = b.crop((0, 0, max(1, round(b.width * t)), b.height))
    frame.paste(b, (x, y), b)


def transition(last, current, mode, t):
    if mode == "dissolve":
        return Image.blend(last, current, smooth(t))
    mask = Image.new("L", (W, H))
    d = ImageDraw.Draw(mask)
    if mode == "iris":
        r = round(736 * ease(t))
        d.ellipse((640 - r, 360 - r, 640 + r, 360 + r), fill=255)
    if mode == "wipe":
        x = round((W + 210) * smooth(t))
        d.polygon([(0, 0), (x, 0), (x - 210, H), (0, H)], fill=255)
    if mode == "blinds":
        for j in range(8):
            amount = min(1, max(0, 1.4 * t - 0.4 * j / 7))
            if amount > 0:
                d.rectangle((j * 160, 0, j * 160 + 159, round(H * ease(amount))), fill=255)
    return Image.composite(current, last, mask)


def clip(root, shot, fps, first, count):
    src = asset(root, shot["source"])
    seek = shot.get("trim_s", 0)
    skip = first - shot["start"]
    fit = shot.get("fit", "cover")
    ratio = "max" if fit == "cover" else "min"
    # Apply input display aspect ratio before making square pixels.
    vf = (
        f"fps={fps}:start_time=0,trim=start_frame={skip},setpts=PTS-STARTPTS,scale=2*{ratio}(640\\,round(360*dar)):2*{ratio}(360\\,round(640/dar)):flags=lanczos,setsar=1,"
        + ("crop=1280:720" if fit == "cover" else "pad=1280:720:(ow-iw)/2:(oh-ih)/2:black")
    )
    cmd = FF + [
        "-protocol_whitelist",
        "file,pipe",
        "-ss",
        str(seek),
        "-i",
        src,
        "-map",
        "0:v:0",
        "-vf",
        vf,
        "-fps_mode",
        "passthrough",
        "-frames:v",
        str(count),
        "-pix_fmt",
        "rgb24",
        "-f",
        "rawvideo",
        "-",
    ]
    with sp.Popen(cmd, stdout=sp.PIPE) as decoder:
        try:
            for i in range(count):
                block = decoder.stdout.read(W * H * 3)
                check(len(block) == W * H * 3, f"Video too short at frame {first + i}: {src.name}")
                yield Image.frombytes("RGB", (W, H), block)
            check(decoder.wait() == 0, "FFmpeg clip decoding failed")
        finally:
            if decoder.poll() is None:
                decoder.terminate()


def shot_frames(root, s, shot, fps, first, end):
    if shot["kind"] == "clip":
        yield from clip(root, shot, fps, first, end - first)
        return
    if shot["kind"] == "solid":
        base = Image.new("RGB", (W, H), s[shot.get("color", "ink")])
    else:
        with Image.open(asset(root, shot["source"])) as im:
            base = ImageOps.exif_transpose(im).convert("RGBA")
            canvas = Image.new("RGB", base.size, s[shot.get("color", "ink")])
            canvas.paste(base, (0, 0), base)
            base = canvas
    if shot.get("fit", "cover") == "contain":
        base = ImageOps.pad(base, (W, H), color=s[shot.get("color", "ink")])
    x, y = shot.get("focus", [0.5, 0.5])
    a, b = shot.get("zoom", [1, 1])
    width, height = base.size
    for n in range(first, end):
        t = smooth((n - shot["start"]) / max(1, shot["end"] - shot["start"] - 1))
        z = 1 + (a + (b - a) * t - 1) * s["motion"]
        scale = min(width / W, height / H) / z
        dx = (width - W * scale) * x
        dy = (height - H * scale) * y
        # Fractional source coordinates avoid stair-stepping during slow camera moves.
        yield base.resize(
            (W, H),
            Image.Resampling.BICUBIC,
            box=(dx, dy, min(width, dx + W * scale), min(height, dy + H * scale)),
        )


def highlight(frame, mark, n, style):
    """Ease a frame around an output-space target without changing its centre."""
    x, y, w, h = mark["box"]
    edge = min(n - mark["start"] + 1, mark["end"] - n)
    ramp = min(style["entry_frames"], (mark["end"] - mark["start"]) // 2)
    t = ease(min(1, edge / ramp)) if ramp else 1
    pad = round(12 * (1 - t))
    bounds = (max(0, x - pad), max(0, y - pad), min(W, x + w + pad) - 1, min(H, y + h + pad) - 1)
    pen = ImageDraw.Draw(frame, "RGBA")
    alpha = f"{round(255 * t):02x}"
    pen.rectangle(bounds, outline=style["accent"] + alpha, width=min(4, w, h))
    if mark.get("pointer"):
        # A visual guide to a verified target. This is not a recorded OS cursor.
        progress = (n - mark["start"] + 1) / (mark["end"] - mark["start"])
        offset = 1 - ease(min(1, progress * 2.4))
        px = round(x + 0.80 * w + (124 if x + w < W - 160 else -124) * offset)
        py = round(y + 0.70 * h + (61 if y + h < H - 160 else -61) * offset)
        if progress > 0.72:
            radius = round(5 + 37 * ease((progress - 0.72) / 0.28))
            pen.ellipse(
                (px - radius, py - radius, px + radius, py + radius),
                outline=style["accent"] + alpha,
                width=3,
            )
        arrow = [
            (px + a, py + b)
            for a, b in ((0, 0), (1, 29), (9, 22), (15, 34), (21, 31), (15, 19), (26, 18))
        ]
        pen.polygon(arrow, fill="#ffffff" + alpha, outline="#102632" + alpha, width=2)


def frames(root, p, s, start, end):
    cues = p["cues"]
    from story import dialogue_cues

    dialogue = dict(dialogue_cues(p))
    cue_id = 0
    last = None

    @lru_cache(maxsize=3)
    def layer(i):
        return lettering(root, s, cues[i])

    def images(idx, first, stop):
        item = p["shots"][idx]
        if idx in dialogue:
            from story_art import stage

            draw = stage(root, s, item, dialogue[idx], p["fps"])
            for n in range(first, stop):
                yield draw(n)
        else:
            yield from shot_frames(root, s, item, p["fps"], first, stop)

    for idx, shot in enumerate(p["shots"]):
        first, stop = max(start, shot["start"]), min(end, shot["end"])
        if first >= stop:
            continue
        mode = shot.get("transition", "cut")
        marks = iter(shot.get("highlights", ()))
        mark = next(marks, None)
        duration = min(
            shot.get("transition_frames", s["transition_frames"]), shot["end"] - shot["start"]
        )
        if last is None and idx and mode != "cut" and first < shot["start"] + duration:
            # A trim beginning inside a transition must show the same background as a full build.
            (last,) = images(idx - 1, shot["start"] - 1, shot["start"])
        for n, im in enumerate(images(idx, first, stop), first):
            age = n - shot["start"]
            bg = im
            if mode == "mosaic" and age < duration:
                from grid import reveal

                im = reveal(last, im, age, duration, s)
            elif mode != "cut" and age < duration:
                im = transition(last, im, mode, (age + 1) / duration)
            if n == stop - 1:
                last = bg.copy()
            while mark and n >= mark["end"]:
                mark = next(marks, None)
            if mark and mark["start"] <= n:
                highlight(im, mark, n, s)
            while cue_id < len(cues) and cues[cue_id]["end"] <= n:
                cue_id += 1
            if cue_id < len(cues) and cues[cue_id]["start"] <= n:
                overlay(im, s, cues[cue_id], layer(cue_id), n)
            yield n, im
