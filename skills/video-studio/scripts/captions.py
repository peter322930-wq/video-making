#!/usr/bin/env python3
"""Stage a replacement cue list in a separate project.json. Standard library only."""

import argparse
import json
import re
from pathlib import Path

# Mirror timeline.py without importing its image and font dependencies.
LAYOUTS = ("left", "right", "center", "caption", "vertical", "banner")
TIME = r"([0-9]{2,}):([0-5][0-9]):([0-5][0-9]),([0-9]{3})"
SPAN = re.compile(TIME + r"[ \t]+-->[ \t]+" + TIME)
STAMP = re.compile(r"\[([0-9]+):([0-5][0-9])(?:\.([0-9]{1,3}))?\](.*)")


def unique_fields(items):
    result = {}
    for k, v in items:
        if k in result:
            raise ValueError(f"Duplicate JSON field: {k}")
        result[k] = v
    return result


def read_project(path):
    p = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique_fields)
    if not isinstance(p, dict) or p.get("schema_version") != 1:
        raise ValueError("Expected project schema version 1")
    fps = p.get("fps")
    if type(fps) is not int or fps not in (24, 25, 30, 50, 60):
        raise ValueError("Unsupported project fps")
    if not isinstance(p.get("shots"), list) or not p["shots"]:
        raise ValueError("Missing project shots")
    end = 0
    for n, shot in enumerate(p["shots"], 1):
        if (
            not isinstance(shot, dict)
            or type(shot.get("start")) is not int
            or shot["start"] != end
            or type(shot.get("end")) is not int
            or not end < shot["end"] <= 100_000_000
        ):
            raise ValueError(f"Invalid project frame range at shot {n}")
        end = shot["end"]
    # Match the millisecond precision of studio.py's SRT exporter.
    return p, fps, (end * 1000 + fps // 2) // fps


def plain(text, where):
    text = text.strip()
    if not text or len(text) > 200 or any(not (c.isprintable() or c == "　") for c in text):
        raise ValueError(f"{where}: expected 1–200 printable characters")
    if "-->" in text or re.search(r"<[^>]*>|\{\\|\[[0-9]+:", text):
        raise ValueError(f"{where}: remove markup, extra timestamps or missing block separators")
    return text


def milliseconds(h, m, s, ms):
    return ((int(h) * 60 + int(m)) * 60 + int(s)) * 1000 + int(ms)


def srt(data):
    previous = 0
    for n, block in enumerate(re.split(r"\n(?:[ \t]*\n)+", data.strip()), 1):
        lines = block.split("\n")
        where = f"SRT block {n}"
        if len(lines) < 3 or not re.fullmatch("[0-9]+", lines[0].strip()):
            raise ValueError(f"{where}: expected numeric ID, time range and text")
        index = int(lines[0])
        if index <= previous:
            raise ValueError(f"{where}: IDs must be positive and strictly increasing")
        previous = index
        span = SPAN.fullmatch(lines[1].strip())
        if not span:
            raise ValueError(f"{where}: expected HH:MM:SS,mmm --> HH:MM:SS,mmm")
        t = span.groups()
        text = plain(" ".join(line.strip() for line in lines[2:]), where)
        yield where, milliseconds(*t[:4]), milliseconds(*t[4:]), text


def lrc(data):
    entries = []
    for n, line in enumerate(data.split("\n"), 1):
        if not line.strip():
            continue
        where = f"LRC line {n}"
        match = STAMP.fullmatch(line.strip())
        if not match:
            raise ValueError(f"{where}: expected one [mm:ss.xx] timestamp and text")
        m, s, fraction, text = match.groups()
        start = milliseconds(0, m, s, (fraction or "").ljust(3, "0"))
        entries.append((where, start, plain(text, where)))
    for i, (where, start, text) in enumerate(entries):
        end = entries[i + 1][1] if i + 1 < len(entries) else None
        yield where, start, end, text


def convert(file, fps, limit, layout, offset):
    parser = {".srt": srt, ".lrc": lrc}.get(file.suffix.lower())
    if parser is None:
        raise ValueError("Expected a UTF-8 .srt or .lrc file")
    cues = []
    prev = 0
    for where, start, end, text in parser(file.read_text(encoding="utf-8-sig")):
        a = start + offset
        b = limit if end is None else end + offset
        if not 0 <= a < b <= limit:
            raise ValueError(f"{where}: invalid or out-of-bounds time after offset ({a}..{b} ms)")
        if a < prev:
            raise ValueError(f"{where}: overlap or out-of-order time")
        first, last = ((t * fps + 500) // 1000 for t in (a, b))
        if first >= last:
            raise ValueError(f"{where}: shorter than one frame after rounding")
        cues.append(dict(start=first, end=last, text=text, layout=layout))
        prev = b
    if not cues:
        raise ValueError("No subtitle cues")
    return cues


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("project", type=Path)
    cli.add_argument("file", type=Path)
    cli.add_argument("--out", required=True, type=Path, help="New review directory")
    cli.add_argument("--layout", choices=LAYOUTS, default="caption")
    cli.add_argument("--offset-ms", type=int, default=0, help="Positive delays the cues")
    args = cli.parse_args()
    try:
        p, fps, limit = read_project(args.project / "project.json")
        p["cues"] = convert(args.file, fps, limit, args.layout, args.offset_ms)
        data = (json.dumps(p, indent=2, ensure_ascii=False, allow_nan=False) + "\n").encode(
            "utf-8"
        )
        args.out.mkdir(parents=True, exist_ok=False)
        target = args.out / "project.json"
        with target.open("xb") as f:
            f.write(data)
        print(f"{len(p['cues'])} cues at {fps} fps. Review {target} before applying.")
    except (ValueError, OSError) as err:
        cli.error(str(err))


if __name__ == "__main__":
    main()
