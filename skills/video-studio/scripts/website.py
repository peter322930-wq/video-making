#!/usr/bin/env python3
"""Public URL to a narrated, editable Mandarin walkthrough, or reuse local captures."""

import argparse
import shutil
import subprocess as sp
import wave
from pathlib import Path

import numpy as np
import studio
from PIL import Image, ImageDraw
from site_capture import capture
from site_script import draft
from timeline import ROOT, asset, check, fresh, load_project, read, save

FPS, RATE = 60, 48000
SAMPLES = RATE // FPS
KINDS = ("start", "link", "page", "detail", "scroll")


def voice_samples(speaker, text, wav):
    speaker.speak(text, wav)
    data = sp.check_output(
        [
            "ffmpeg",
            "-v",
            "error",
            "-nostdin",
            "-protocol_whitelist",
            "file,pipe",
            "-i",
            wav,
            "-ar",
            str(RATE),
            "-ac",
            "1",
            "-f",
            "f32le",
            "-",
        ]
    )
    voice = np.frombuffer(data, dtype="<f4")
    check(
        0 < len(voice) <= RATE * 60 and np.all(np.isfinite(voice)),
        "Invalid narration length or samples",
    )
    volume = float(np.sqrt(np.mean(voice**2)))
    check(volume > 0.001, "Silent narration")
    return voice * min(0.87 / np.max(np.abs(voice)), 0.145 / volume)


def bed(length):
    """A soft, original plucked motif beneath the voice."""
    track = np.zeros(length, dtype=np.float32)
    for i, start in enumerate(range(0, length, RATE // 2)):
        note = (50, 57, 64, 69, 54, 62, 69, 76, 43, 55, 59, 66, 45, 57, 64, 71)[i % 16]
        part = track[start : start + RATE * 2]
        t = np.arange(len(part)) / RATE
        angle = 2 * np.pi * 440 * 2 ** ((note - 69) / 12) * t
        gain = 0.024 * np.minimum(1, t * 90) * np.exp(-3.2 * t)
        part += gain * (np.sin(angle) + 0.18 * np.sin(2 * angle))
    tail = min(RATE, length)
    track[-tail:] *= np.linspace(1, 0, tail)
    return track


def plate(src, dst, index, total, style):
    with Image.open(src) as capture_image:
        check(capture_image.size == (1280, 600), "Expected an unscaled 1280x600 capture")
        canvas = Image.new("RGB", (1280, 720), style["ink"])
        canvas.paste(capture_image, (0, 0))
    draw = ImageDraw.Draw(canvas)
    for i in range(total):
        x = i * 1280 // total
        end = (i + 1) * 1280 // total
        draw.rectangle((x, 600, end - 4, 604), style["accent"] if i == index else "#476371")
    canvas.save(dst)


def compose(root, speaker, music=True):
    scenes = read(root / "capture.json")
    script = read(root / "script.json")
    check(
        isinstance(scenes, list)
        and isinstance(script, list)
        and 1 <= len(scenes) == len(script) <= 11,
        "Expected one script line per scene",
    )
    project = dict(
        schema_version=1,
        title="網站導覽",
        audio="media/mix.wav",
        fps=FPS,
        cover_frame=45,
        shots=[],
        cues=[],
    )
    style = read(ROOT / "assets/style.json")
    style.update(
        ink="#102632", paper="#FFFDF4", accent="#FFB143", safe_y=24, entry_frames=12, caption_px=37
    )
    media = root / "media"
    media.mkdir()
    start = 0
    blocks = []
    for i, (scene, row) in enumerate(zip(scenes, script)):
        name = f"{i + 1:02}"
        check(
            isinstance(scene, dict) and scene["kind"] in KINDS and scene["file"] == name + ".png",
            f"Unexpected capture {name}",
        )
        check(
            isinstance(row, dict) and set(row) - {"spoken"} == {"text"},
            f"Expected text and optional spoken for {name}",
        )
        text = row["text"]
        said = row.get("spoken", text)
        for value, limit in ((text, 36), (said, 120)):
            check(
                isinstance(value, str)
                and value.strip()
                and len(value) <= limit
                and all(c.isprintable() or c == "　" for c in value),
                f"Check the script for scene {name}",
            )
        src = asset(root, "screens/" + scene["file"])
        plate(src, media / (name + ".png"), i, len(scenes), style)
        voice = voice_samples(speaker, said, media / (name + ".wav"))
        lead = 18 if not i else 10
        speech_frames = (len(voice) + SAMPLES - 1) // SAMPLES
        tail = 42 if i == len(scenes) - 1 else 17
        duration = max(120, lead + speech_frames + tail)
        end = start + duration
        segment = np.zeros(duration * SAMPLES, dtype=np.float32)
        segment[lead * SAMPLES : lead * SAMPLES + len(voice)] = voice
        blocks.append(segment)
        shot = dict(
            start=start,
            end=end,
            kind="still",
            source=f"media/{name}.png",
            fit="contain",
            event=scene["kind"],
        )
        if scene["kind"] == "link":
            shot["highlights"] = [dict(start=start + 6, end=end, box=scene["box"], pointer=True)]
        elif i:
            shot.update(transition="dissolve", transition_frames=9)
        project["shots"].append(shot)
        project["cues"].append(
            dict(start=start + max(0, lead - 6), end=end - 4, text=text, layout="caption")
        )
        start = end
    mix = np.concatenate(blocks)
    if music:
        mix += bed(len(mix))
    with wave.open(str(media / "mix.wav"), "wb") as out:
        out.setparams((1, 2, RATE, len(mix), "NONE", "not compressed"))
        out.writeframes(np.rint(np.clip(mix, -1, 1) * 32767).astype("<i2").tobytes())
    save(root / "project.json", project)
    save(root / "style.json", style)
    return load_project(root)


def collect(root, args):
    if args.from_capture:
        old = args.from_capture.resolve()
        scenes = read(asset(old, "capture.json"))
        lines = read(asset(old, "script.json"))
        check(isinstance(scenes, list) and 1 <= len(scenes) <= 11, "Invalid capture list")
        (root / "screens").mkdir()
        for n in range(1, len(scenes) + 1):
            filename = f"screens/{n:02}.png"
            shutil.copyfile(asset(old, filename), root / filename)
    else:
        scenes = capture(
            args.url, root / "screens", args.steps, args.local_demo, args.browser, args.javascript
        )
        lines = draft(scenes)
    save(root / "capture.json", scenes)
    save(root / "script.json", lines)
    print(
        f"{len(scenes)} scenes. Review {root / 'script.json'} and screens/ before sharing.",
        flush=True,
    )
    if len(scenes) == 1:
        print("Only the opening view was verified. This is a single-page overview.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("url", nargs="?")
    source.add_argument(
        "--from-capture", type=Path, help="Reuse a reviewed capture folder and script offline"
    )
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--steps", type=int, choices=range(1, 6), default=3)
    parser.add_argument("--capture-only", action="store_true")
    parser.add_argument("--browser", help="Path to Chromium")
    parser.add_argument(
        "--local-demo", action="store_true", help="Only for your own 127.0.0.1 test fixture"
    )
    parser.add_argument(
        "--javascript",
        action="store_true",
        help="Enable scripts on a trusted site. Navigate links without clicking.",
    )
    parser.add_argument("--model", type=Path, help="Local Mandarin Piper .onnx file")
    parser.add_argument("--no-music", action="store_true")
    args = parser.parse_args()
    try:
        root = args.out.resolve()
        fresh(root)
        collect(root, args)
        if args.capture_only:
            return
        from mandarin import Speaker

        p, s = compose(root, Speaker(args.model), not args.no_music)
        studio.inspect_project(root, p, s)
        studio.render(root, p, s, root / "final", 0, None)
    except (
        KeyError,
        TypeError,
        IndexError,
        ValueError,
        OSError,
        RuntimeError,
        sp.CalledProcessError,
    ) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
