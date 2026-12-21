"""Validate the portable JSON timeline and block unsafe or ambiguous input."""

import hashlib
import json
import re
from pathlib import Path

from PIL import ImageFont

ROOT = Path(__file__).resolve().parents[1]
W, H = 1280, 720
COLORS = ("paper", "ink", "accent", "spark")
LAYOUTS = ("left", "right", "center", "caption", "vertical", "banner", "subtitle")
TRANSITIONS = ("cut", "iris", "wipe", "blinds", "dissolve", "mosaic")
KINDS = ("still", "clip", "solid")


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def save(path, value):
    with path.open("x", encoding="utf8") as out:
        json.dump(value, out, ensure_ascii=False, indent=2, allow_nan=False)
        out.write("\n")


def sha(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def fresh(path):
    if path.exists() and (not path.is_dir() or any(path.iterdir())):
        raise ValueError(f"Choose a new or empty directory: {path}")
    path.mkdir(parents=True, exist_ok=True)


def asset(root, name):
    if not isinstance(name, str) or not name or Path(name).is_absolute():
        raise ValueError("Use project-relative paths")
    f = (root / name).resolve()
    if not f.is_relative_to(root.resolve()) or not f.is_file():
        raise ValueError(f"Missing asset or outside project: {name}")
    return f


def check(ok, message):
    if not ok:
        raise ValueError(message)


def number(x, lo, hi, integer=False):
    return type(x) in ((int,) if integer else (int, float)) and lo <= x <= hi


def style_ok(root, s):
    base = read(ROOT / "assets/style.json")
    check(
        set(s) == set(base) and s["schema_version"] == 1, "Missing or unknown style key or version"
    )
    for key in COLORS:
        check(re.fullmatch(r"#[\da-fA-F]{6}", s[key]), f"Expected #RRGGBB: {key}")
    if s["font"] is not None:
        ImageFont.truetype(str(asset(root, s["font"])), 24)
    for k, lo, hi in [
        ("title_px", 32, 260),
        ("caption_px", 24, 90),
        ("safe_x", 32, 220),
        ("safe_y", 24, 150),
        ("entry_frames", 0, 120),
        ("transition_frames", 0, 120),
        ("crf", 1, 40),
        ("motion", 0, 2),
    ]:
        check(number(s[k], lo, hi, k != "motion"), f"{k} outside {lo}..{hi}")


def validate_beats(cue, name):
    beats = cue["beats"]
    check(isinstance(beats, list) and beats, name + " beats require a nonempty list")
    earliest = cue["start"]
    for i, group in enumerate(beats):
        where = f"{name} beat {i + 1}"
        check(isinstance(group, dict) and set(group) == {"at", "text"}, where + " keys")
        check(isinstance(group["text"], str) and group["text"].strip(), where + " empty text")
        latest = cue["end"] - 1 if i else cue["start"]
        check(
            number(group["at"], earliest, latest, True),
            f"{where} expected frame {earliest}..{latest}",
        )
        earliest = group["at"] + 1
    check(
        "".join(g["text"] for g in beats) == cue["text"], name + " beats must match text exactly"
    )


def validate_highlights(shot, name):
    items = shot["highlights"]
    check(isinstance(items, list), name + " highlights must be a list")
    earliest = shot["start"]
    for i, mark in enumerate(items, 1):
        where = f"{name} highlight {i}"
        check(
            isinstance(mark, dict)
            and set(mark) - {"pointer"} == {"start", "end", "box"}
            and isinstance(mark.get("pointer", False), bool),
            where + " keys",
        )
        check(
            number(mark["start"], earliest, shot["end"] - 1, True)
            and number(mark["end"], mark["start"] + 1, shot["end"], True),
            where + " overlap, unsorted or outside shot",
        )
        box = mark["box"]
        check(
            isinstance(box, list) and len(box) == 4 and all(type(v) is int for v in box),
            where + " expected [x, y, width, height] in output pixels",
        )
        x, y, w, h = box
        check(0 <= x < x + w <= W and 0 <= y < y + h <= H, where + " invalid box")
        earliest = mark["end"]


def load_project(root, style=None):
    p = read(root / "project.json")
    s = read(style if style else root / "style.json")
    style_ok(root, s)
    check(
        p["schema_version"] == 1 and p["fps"] in (24, 25, 30, 50, 60) and type(p["fps"]) is int,
        "Unsupported version or FPS",
    )
    check(
        set(p)
        <= set(
            ("schema_version", "title", "fps", "audio", "cover_frame", "shots", "cues", "notes")
        ),
        "Unknown project key",
    )
    check(p["shots"] and type(p["shots"]) is list, "Add at least one shot")
    end = 0
    for i, x in enumerate(p["shots"]):
        name = f"Shot {i + 1}"
        check(
            set(x)
            <= set(
                "start end kind source focus zoom transition transition_frames event fit trim_s color highlights dialogue".split()
            ),
            name + " has unknown keys",
        )
        check(
            type(x["start"]) is int
            and x["start"] == end
            and number(x["end"], end + 1, 100_000_000, True),
            name + " has a gap, overlap or invalid frame",
        )
        end = x["end"]
        if "highlights" in x:
            validate_highlights(x, name)
        check(
            x["kind"] in KINDS and x.get("transition", "cut") in TRANSITIONS,
            name + " unknown kind or transition",
        )
        if "dialogue" in x:
            from story import validate_shot

            validate_shot(x, name)
        if i == 0:
            check(x.get("transition", "cut") == "cut", "First shot must start with a cut")
        if "transition_frames" in x:
            check(
                x.get("transition", "cut") != "cut"
                and number(x["transition_frames"], 1, x["end"] - x["start"], True),
                name + " transition_frames requires a transition and must fit the shot",
            )
        if x["kind"] != "solid":
            asset(root, x["source"])
        check(
            x.get("color", "ink") in COLORS and x.get("fit", "cover") in ("cover", "contain"),
            name + " invalid color/fit",
        )
        for k, lo, hi in [("focus", 0, 1), ("zoom", 1, 4)]:
            if k in x:
                check(
                    x["kind"] == "still"
                    and x.get("fit", "cover") == "cover"
                    and len(x[k]) == 2
                    and all(number(n, lo, hi) for n in x[k]),
                    name + " invalid " + k + " (cover stills only)",
                )
        if "trim_s" in x:
            check(x["kind"] == "clip" and number(x["trim_s"], 0, 1e6), name + " invalid trim_s")
    check(number(p["cover_frame"], 0, end - 1, True), "Cover frame outside timeline")
    if p["audio"]:
        asset(root, p["audio"])
    prev = 0
    for i, x in enumerate(p["cues"]):
        name = f"Cue {i + 1}"
        check(
            set(x) <= set("start end text label layout color mark max_width beats".split()),
            name + " has unknown keys",
        )
        check(
            number(x["start"], prev, end - 1, True)
            and number(x["end"], x["start"] + 1, end, True),
            name + " overlap, unsorted or out of range",
        )
        check(number(x.get("max_width", W), 96, W, True), name + " max_width must be 96..1280")
        prev = x["end"]
        check(
            x.get("layout", "caption") in LAYOUTS
            and x.get("color", "paper") in COLORS
            and x.get("mark", "accent") in COLORS,
            name + " layout or color",
        )
        for k in ["text", "label"]:
            v = x.get(k, "")
            check(
                isinstance(v, str)
                and (v.strip() or k == "label")
                and len(v) <= 200
                and all(q.isprintable() or q == "　" for q in v),
                name + " invalid " + k,
            )
        if "beats" in x:
            validate_beats(x, name)
        if x.get("label"):
            check(
                x.get("layout") in ("left", "right", "center"),
                name + " label requires hero layout",
            )
    if any("dialogue" in shot for shot in p["shots"]):
        from story import dialogue_cues

        dict(dialogue_cues(p))
    return p, s


def manifest(root, p, s):
    paths = {x["source"] for x in p["shots"] if x["kind"] != "solid"}
    paths.update(t for t in [p["audio"], s["font"]] if t)
    return {path: sha(asset(root, path)) for path in sorted(paths)}
