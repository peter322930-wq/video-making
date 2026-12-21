#!/usr/bin/env python3
"""Editable 720p projects, sample renders, delivery verification and style experiments."""

import argparse
import csv
import json
import shutil
import subprocess as sp
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from compose import FF, frames, lettering
from PIL import Image, ImageDraw
from story import PRESENTATIONS, dialogue_cues
from timeline import ROOT, asset, check, fresh, load_project, manifest, read, save, sha


def init(
    root, blank, pulse=False, intro=None, presentation="standard", speaker=None, dialogue=None
):
    check(presentation in PRESENTATIONS, "Unknown presentation")
    if presentation == "story":
        check(intro and not (blank or pulse), "--presentation story requires --intro")
    else:
        check(dialogue is None, "Dialogue requires --presentation story")
    check(speaker is None or intro, "Voice requires --intro")
    fresh(root)
    if intro:
        from intro import build

        build(root, intro, presentation, speaker, dialogue)
        print(root / "project.json")
        return
    p = read(ROOT / "assets" / ("pulse.json" if pulse else "project.json"))
    if blank:
        (root / "media").mkdir()
        p.update(
            title="Untitled",
            audio=None,
            cover_frame=30,
            shots=[{"start": 0, "end": 120, "kind": "solid", "color": "ink"}],
            cues=[],
        )
    else:
        import demo

        demo.build(root)
    save(root / "project.json", p)
    save(root / "style.json", read(ROOT / "assets/style.json"))
    print(root / "project.json")


def timecode(n, fps):
    ms = round(n * 1000 / fps)
    return f"{ms // 3600000:02}:{ms // 60000 % 60:02}:{ms // 1000 % 60:02},{ms % 1000:03}"


def write_timing(p, dst, start, end):
    with (dst / "shots.csv").open("x", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(("shot", "in_frame", "out_exclusive", "kind", "transition", "event"))
        for j, x in enumerate(p["shots"]):
            a, b = max(x["start"], start), min(x["end"], end)
            if a >= b:
                continue
            event = x.get("event", "")
            if event.lstrip().startswith(("=", "+", "-", "@")):
                event = "'" + event
            w.writerow((j + 1, a - start, b - start, x["kind"], x.get("transition", "cut"), event))
    if p["cues"]:
        with (dst / "captions.srt").open("x", encoding="utf8") as f:
            i = 0
            for cue in p["cues"]:
                a, b = max(cue["start"], start), min(cue["end"], end)
                if a >= b:
                    continue
                i += 1
                times = [timecode(n - start, p["fps"]) for n in (a, b)]
                f.write(f"{i}\n{times[0]} --> {times[1]}\n{cue['text']}\n\n")


def inspect_project(root, p, s):
    for i, cues in dialogue_cues(p):
        from story_art import stage

        stage(root, s, p["shots"][i], cues, p["fps"])
    for cue in p["cues"]:
        lettering(root, s, cue)
    total = p["shots"][-1]["end"]
    if p["audio"]:
        file = asset(root, p["audio"])
        data = json.loads(
            sp.check_output(
                [
                    "ffprobe",
                    "-v",
                    "error",
                    "-protocol_whitelist",
                    "file,pipe",
                    "-select_streams",
                    "a:0",
                    "-show_entries",
                    "stream=duration,index:format=duration",
                    "-of",
                    "json",
                    file,
                ]
            )
        )
        check(data.get("streams"), "No audio stream in the soundtrack file")
        length = float(data["streams"][0].get("duration", data["format"].get("duration", 0)))
        check(
            length >= total / p["fps"] - 0.04,
            "Soundtrack is shorter than the timeline. Edit the mix or timeline.",
        )
        if length > total / p["fps"] + 0.04:
            print("Notice: soundtrack tail is outside the selected timeline.", file=sys.stderr)
    print(
        f"{len(p['shots'])} shots, {len(p['cues'])} cues, {total} frames at {p['fps']} fps ({total / p['fps']:.3f} s)",
        flush=True,
    )


def board_indices(p, start, end):
    pairs = [
        (max(start, x["start"]), min(end, x["end"]))
        for x in p["shots"]
        if x["start"] < end and x["end"] > start
    ]
    if len(pairs) > 24:
        pairs = [pairs[round(i * (len(pairs) - 1) / 23)] for i in range(24)]
    return [a + int((b - a) * 0.65) for a, b in pairs]


def render(root, p, s, dst, start, end):
    import deliver

    fps = p["fps"]
    total = p["shots"][-1]["end"]
    if end is None:
        end = total
    check(0 <= start < end <= total, "Invalid half-open frame range")
    fresh(dst)
    cover = p["cover_frame"] if start <= p["cover_frame"] < end else (start + end) // 2
    samples = board_indices(p, start, end)
    cols = min(len(samples), 3 if len(samples) > 4 else 2)
    board = Image.new("RGB", (cols * 496, ((len(samples) + cols - 1) // cols) * 316), "#f2f0eb")
    draw = ImageDraw.Draw(board)
    with TemporaryDirectory(dir=dst) as tmp:
        path = Path(tmp)
        target = path / "film.mp4"
        cmd = FF + [
            "-n",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-s",
            "1280x720",
            "-framerate",
            str(fps),
            "-i",
            "pipe:0",
        ]
        if p["audio"]:
            cmd += [
                "-protocol_whitelist",
                "file,pipe",
                "-ss",
                f"{start / fps:.9f}",
                "-t",
                f"{(end - start) / fps:.9f}",
                "-i",
                asset(root, p["audio"]),
                "-map",
                "0:v:0",
                "-map",
                "1:a:0",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                "-ar",
                "48000",
                "-ac",
                "2",
            ]
        else:
            cmd += ["-map", "0:v:0", "-an"]
        cmd += [
            "-map_metadata",
            "-1",
            "-map_chapters",
            "-1",
            "-vf",
            "scale=out_color_matrix=bt709,format=yuv420p",
            "-colorspace",
            "bt709",
            "-color_trc",
            "bt709",
            "-color_primaries",
            "bt709",
            "-c:v",
            "libx264",
            "-profile:v",
            "high",
            "-preset",
            "veryfast",
            "-crf",
            str(s["crf"]),
            "-movflags",
            "+faststart",
            "-threads",
            "4",
            target,
        ]
        with sp.Popen(cmd, stdin=sp.PIPE) as enc:
            try:
                for n, frame in frames(root, p, s, start, end):
                    if n == cover:
                        frame.save(path / "cover.png")
                    if n in samples:
                        i = samples.index(n)
                        x, y = (i % cols) * 496 + 8, (i // cols) * 316 + 8
                        board.paste(frame.resize((480, 270), Image.Resampling.LANCZOS), (x, y))
                        draw.text(
                            (x, y + 276),
                            f"F {n:06}    /    {timecode(n, fps)}",
                            fill="#11192a",
                            font_size=16,
                        )
                    enc.stdin.write(frame.tobytes())
            finally:
                enc.stdin.close()
            check(enc.wait() == 0, "Failed to encode")
        board.save(path / "board.jpg", quality=94)
        write_timing(p, path, start, end)
        report = {
            "schema_version": 1,
            "verify_only": True,
            "source_audio": bool(p["audio"]),
            "window_frames": [start, end],
            "cover_frame": cover,
            "board_frames": samples,
            "project_sha256": sha(root / "project.json"),
            "assets_sha256": manifest(root, p, s),
            "style": s,
            "audio_action": "encode AAC-LC 192k, 48 kHz stereo" if p["audio"] else "none",
        }
        deliver.verify(target, fps, None, report, target)
        check(report["frames"] == end - start, "Unexpected output frame count")
        report["ok"] = True
        save(path / "report.json", report)
        for f in path.iterdir():
            f.rename(dst / f.name)
    print(dst / "film.mp4")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(required=True, dest="action")
    sub.add_parser("styles", help="List the available introduction styles")
    for key in ["init", "check", "render", "experiment", "decide"]:
        cmd = sub.add_parser(key)
        cmd.add_argument("project", type=Path)
        if key in ("render", "experiment", "decide"):
            cmd.add_argument("--out", type=Path, required=True)
        if key in ("render", "check"):
            cmd.add_argument("--style", type=Path)
        if key == "init":
            cmd.add_argument(
                "--presentation",
                choices=PRESENTATIONS,
                default="standard",
                help="Use story for an animated conversation around an intro",
            )
            cmd.add_argument("--dialogue", type=Path, help="Local story dialogue JSON")
            cmd.add_argument(
                "--narrate",
                action="store_true",
                help="Voice this intro with the configured speaker",
            )
            cmd.add_argument("--model", type=Path, help="Local Mandarin model for --narrate")
            template = cmd.add_mutually_exclusive_group()
            template.add_argument("--blank", action="store_true")
            template.add_argument(
                "--intro",
                choices=("industry", "company", "website"),
                help="Editable introductory film with original sample media (standard: 12 seconds)",
            )
            template.add_argument(
                "--pulse",
                action="store_true",
                help="PHASE with timed text and a mosaic transition",
            )
        if key == "render":
            cmd.add_argument("--start-frame", type=int, default=0)
            cmd.add_argument("--end-frame", type=int)
        if key == "experiment":
            cmd.add_argument("--study", type=Path, required=True)
            cmd.add_argument("--set", dest="change", metavar="KEY=JSON")
        if key == "decide":
            cmd.add_argument("--trial", type=Path, required=True)
    args = ap.parse_args()
    if args.action == "styles":
        print("standard  標準介紹（預設）  直接講解流程或操作")
        print("story     情境動畫解說      角色提問、對話氣泡、示範、回到角色")
        print("studio.py init DIR --intro industry --presentation story")
        print("website.py URL --out DIR --presentation story")
        return
    root = args.project.resolve()
    try:
        if args.action == "init":
            check(not args.model or args.narrate, "--model requires --narrate")
            speaker = None
            if args.narrate:
                check(args.intro, "--narrate requires --intro")
                from mandarin import get_speaker

                speaker = get_speaker(args.model)
            try:
                return init(
                    root,
                    args.blank,
                    args.pulse,
                    args.intro,
                    args.presentation,
                    speaker,
                    args.dialogue,
                )
            finally:
                if speaker is not None:
                    from mandarin import close_speaker

                    close_speaker(speaker)
        if args.action == "experiment":
            from trials import experiment

            experiment(root, args.study, args.out, args.change)
            print(args.out / "trial.json")
            return
        if args.action == "decide":
            from trials import decide

            decide(root, args.trial, args.out)
            print(args.out / "report.json")
            return
        check(all(shutil.which(i) for i in ["ffmpeg", "ffprobe"]), "Install FFmpeg with ffprobe.")
        p, s = load_project(root, args.style)
        inspect_project(root, p, s)
        if args.action == "render":
            render(root, p, s, args.out, args.start_frame, args.end_frame)
    except (ValueError, TypeError, KeyError, IndexError, OSError, sp.CalledProcessError) as error:
        ap.error(str(error))


if __name__ == "__main__":
    main()
