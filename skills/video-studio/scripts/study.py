"""Measure a local reference. All cue times are seconds on the source timeline."""

import argparse
import json
import math
import shutil
import subprocess as sp
from collections import deque
from contextlib import contextmanager
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image, ImageDraw

# Work in bounded windows. Decode one low-resolution frame or a few audio seconds
# at a time. Never include a filename, tags, subtitles or raw audio in the JSON.
WINDOW_LIMIT = 900
RATE, HOP, WIDTH = 16000, 160, 640
STEP = HOP / RATE


def seconds(value):
    try:
        number = float(value)
        return number if math.isfinite(number) and number > 0 else None
    except (ValueError, TypeError):
        return None


def probe(source):
    result = sp.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-protocol_whitelist",
            "file,pipe",
            "-show_entries",
            (
                "format=duration:stream=index,codec_type,width,height,"
                "sample_aspect_ratio,avg_frame_rate,sample_rate,channels,duration:"
                "stream_disposition=attached_pic:stream_side_data=rotation"
            ),
            "-of",
            "json",
            str(source),
        ]
    )
    data = json.loads(result)
    streams = data.get("streams", [])
    video = next(
        (
            s
            for s in streams
            if s["codec_type"] == "video" and not s.get("disposition", {}).get("attached_pic")
        ),
        None,
    )
    audio = next((s for s in streams if s["codec_type"] == "audio"), None)
    if not (video or audio):
        raise ValueError("No playable video or audio stream")
    length = seconds(data.get("format", {}).get("duration"))
    if not length:
        length = max((seconds(s.get("duration")) or 0 for s in streams), default=0)
    if not length:
        raise ValueError("Unknown duration. Supply a seekable media file.")
    return length, video, audio


@contextmanager
def decode(args, stream, *options):
    cmd = [
        "ffmpeg",
        "-nostdin",
        "-v",
        "error",
        "-protocol_whitelist",
        "file,pipe",
        "-threads",
        "2",
        "-filter_threads",
        "1",
        "-ss",
        str(args.start),
        "-i",
        str(args.input),
        "-map",
        f"0:{stream['index']}",
        "-t",
        str(args.duration),
        *options,
        "pipe:1",
    ]
    with sp.Popen(cmd, stdout=sp.PIPE) as process:
        try:
            yield process.stdout
        finally:
            process.stdout.close()
            if process.wait():
                raise ValueError("FFmpeg could not decode this media window")


def peaks(values, minimum, gap):
    """Keep local maxima above noise and separate nearby detections."""
    v = np.asarray(values)
    if not len(v):
        return np.array([], dtype=int)
    locations = np.flatnonzero((v > minimum) & (v >= np.r_[0, v[:-1]]) & (v > np.r_[v[1:], 0]))
    blocked = np.zeros(len(v), dtype=bool)
    keep = []
    for i in locations[np.argsort(-v[locations])]:
        if not blocked[i]:
            keep.append(i)
            blocked[max(0, i - gap + 1) : i + gap] = True
    return np.asarray(sorted(keep), dtype=int)


def tempos(hits, weights, start):
    """Search for a recurring pulse in a weighted onset train, not a downbeat."""
    if len(hits) < 6 or (hits[-1] - hits[0]) * STEP < 3:
        return []
    train = np.zeros(hits[-1] + 1)
    train[hits] = weights
    size = 1 << max(16, int(len(train) * 4).bit_length())
    spectrum = np.fft.rfft(train, n=size) / weights.sum()
    bpm = np.fft.rfftfreq(size, STEP) * 60
    strength = abs(spectrum)
    strength[(bpm < 59.9) | (bpm > 240.1)] = 0
    # Suppress chance patterns in sparse and irregular material. This score
    # measures phase concentration, not probability or perceptual certainty.
    floor = max(0.09, 1.9 * np.linalg.norm(weights) / weights.sum())
    ranked = peaks(strength, floor, max(1, round(4 / bpm[1])))
    results = []
    for i in ranked[np.argsort(-strength[ranked])[:3]]:
        period = 60 / bpm[i]
        offset = (-np.angle(spectrum[i]) / (2 * np.pi)) % 1
        results.append(
            {
                "bpm": round(float(bpm[i]), 2),
                "alternative_counts_bpm": [
                    round(float(bpm[i] * factor), 2)
                    for factor in (0.5, 2)
                    if 59.9 <= bpm[i] * factor <= 240.1
                ],
                "first_pulse_s": round(float(start + offset * period), 4),
                "phase_concentration": round(float(strength[i]), 3),
            }
        )
    return results


def audio_study(args, stream, out):
    # Spectral flux measured at 10 ms hops. Carry both waveform overlap and
    # previous magnitudes across chunks so block edges don't become fake hits.
    taper = np.hanning(WIDTH).astype("f")
    carry = np.zeros(WIDTH // 2, dtype="f")
    previous = np.zeros((1, WIDTH // 2 + 1), dtype="f")
    bands = []
    with decode(
        args,
        stream,
        "-af",
        f"aresample={RATE}:async=1:first_pts=0",
        "-ac",
        "1",
        "-f",
        "f32le",
    ) as pipe:
        while chunk := pipe.read(HOP * 256 * 4):
            raw = np.concatenate([carry, np.frombuffer(chunk, "<f4")])
            if len(raw) < WIDTH:
                break
            frames = np.lib.stride_tricks.sliding_window_view(raw, WIDTH)[::HOP]
            carry = raw[len(frames) * HOP :].copy()
            mag = np.sqrt(abs(np.fft.rfft(frames * taper)) / WIDTH)
            delta = np.maximum(0, np.diff(mag, axis=0, prepend=previous))
            previous = mag[-1:].copy()
            bands.append(
                np.stack(
                    [delta[:, a:b].mean(axis=1) for a, b in [(1, 9), (9, 161), (161, 321)]],
                    axis=1,
                )
            )
    if not bands:
        return None
    flux = np.vstack(bands)
    activity = flux / np.maximum(np.std(flux, axis=0), 0.0005)
    energy = activity.mean(axis=1)
    smooth = np.convolve(energy, [0.2, 0.6, 0.2], mode="full")[1:-1]
    local = np.convolve(smooth, np.ones(31) / 31, mode="full")[15:-15]
    score = np.maximum(0, smooth - local)
    hits = peaks(score, max(0.10, np.std(score) * 0.6), 7)
    candidates = tempos(hits, np.sqrt(score[hits]), args.start)
    with (out / "onsets.tsv").open("w", encoding="utf-8") as f:
        f.write("seconds\tstrength\tlow\tmid\thigh\n")
        for i in hits:
            f.write(
                f"{args.start + i * STEP:.4f}\t{score[i]:.4f}\t"
                + "\t".join(f"{n:.4f}" for n in activity[i])
                + "\n"
            )
    strong = sorted(hits[np.argsort(-score[hits])[:24]])
    return {
        "sample_rate_hz": int(stream["sample_rate"]),
        "channels": stream["channels"],
        "onset_step_s": STEP,
        "hit_count": len(hits),
        "strongest_hits": [
            {
                "time_s": round(float(args.start + i * STEP), 4),
                "strength": round(float(score[i]), 3),
            }
            for i in strong
        ],
        "tempo_candidates": candidates,
        "caveat": "Mixed-signal peaks, not vocal labels. Pulse phase is not bar one. "
        "Half/double tempo and changes are possible. Empty means inconclusive.",
    }


def palette(counts, sums):
    colors = []
    for k in np.argsort(-counts):
        if counts[k] == 0 or len(colors) == 6:
            break
        color = np.rint(sums[k] / counts[k]).astype(int)
        if all(np.linalg.norm(color - old) > 42 for old in colors):
            colors.append(color)
    return ["#" + "".join(f"{n:02X}" for n in c) for c in colors]


def video_study(args, stream, out, accents=None):
    if accents is not None:
        from activity import CellMotion

        motion = CellMotion(args.duration)
    w, h = stream["width"], stream["height"]
    try:
        sar = float(Fraction(stream["sample_aspect_ratio"].replace(":", "/"))) or 1
    except (KeyError, ValueError, ZeroDivisionError):
        sar = 1
    aspect = w * sar / h
    if any(item.get("rotation", 0) % 180 for item in stream.get("side_data_list", [])):
        aspect = 1 / aspect
    width = max(1, round(min(256, 192 * aspect)))
    height = min(192, max(1, round(width / aspect)))
    n = min(12, max(1, round(args.duration * args.fps)))
    targets = {int((i + 0.5) * args.duration * args.fps / n) for i in range(n)}
    frames, changes, avg, contrast = [], [], [], []
    counts = np.zeros(4096)
    sums = np.zeros((4096, 3))
    lag = max(2, round(args.fps * 0.33))
    history = deque(maxlen=lag)
    long_change = []
    last, last_hist = None, None
    vf = (
        f"fps={args.fps}:start_time=0:round=near:eof_action=pass,scale={width}:{height}:flags=area"
    )
    with decode(args, stream, "-vf", vf, "-pix_fmt", "rgb24", "-f", "rawvideo") as pipe:
        while raw := pipe.read(width * height * 3):
            if len(raw) != width * height * 3:
                raise ValueError("Truncated video frame")
            image = Image.frombytes("RGB", (width, height), raw)
            if accents is not None:
                motion.add(image)
            index = len(changes)
            if index in targets:
                frames.append((index, image))
            pixels = np.asarray(image.resize((32, 18), Image.Resampling.BOX), dtype=np.int32)
            rgb = pixels.reshape(-1, 3)
            bins = (rgb >> 4) @ [256, 16, 1]
            counts += np.bincount(bins, minlength=4096)
            for channel in range(3):
                sums[:, channel] += np.bincount(bins, rgb[:, channel], minlength=4096)
            luma = (rgb @ [54, 183, 19]) >> 8
            avg.append(float(luma.mean()))
            contrast.append(float(luma.std()))
            hist = np.bincount(luma >> 4, minlength=16) / len(rgb)
            # A pan can have large pixel differences with little histogram
            # change. Combine both cues, keeping flashes as review candidates.
            diff = (
                0
                if last is None
                else (
                    0.65 * np.mean(abs(rgb - last)) / 255 + 0.35 * abs(hist - last_hist).sum() / 2
                )
            )
            changes.append(diff)
            # Separate short wipes/dissolves from instantaneous cut candidates.
            distant = 0.0
            if len(history) == lag:
                old, old_hist = history[0]
                distant = (
                    0.65 * np.mean(abs(rgb - old)) / 255 + 0.35 * abs(hist - old_hist).sum() / 2
                )
            long_change.append(distant)
            history.append((rgb, hist))
            last, last_hist = rgb, hist
    if not changes:
        return None
    if not frames:
        frames.append((index, image))
    span = min(args.duration, len(changes) / args.fps)
    indices = peaks(changes, args.threshold, max(1, round(args.fps * 0.12)))
    cuts = [round(float(i / args.fps), 4) for i in indices if i / args.fps < span]
    gradual = []
    if args.fps >= 6:
        for i in peaks(long_change, args.threshold, max(lag, round(0.5 * args.fps))):
            if not np.any((indices >= i - lag) & (indices <= i + 1)):
                # Locate the centre of the strongest change within the wider window.
                local = np.array(changes[i - lag + 1 : i + 1])
                if local.sum() <= 0:
                    continue
                center = (i - lag + 1 + np.average(np.arange(lag), weights=local)) / args.fps
                if all(abs(center - q) > 0.25 for q in cuts + gradual):
                    gradual.append(round(float(center), 4))
    boundaries = sorted(cuts + gradual)
    if accents is not None:
        accents.extend(motion.review(args.start, args.fps, boundaries, peaks, out))
    lengths = np.diff([0, *boundaries, span])
    sheet = Image.new("RGB", (4 * 272, math.ceil(len(frames) / 4) * (height + 38)), "#10141d")
    draw = ImageDraw.Draw(sheet)
    thumbs = []
    for j, (i, image) in enumerate(frames):
        x, y = (j % 4) * 272, (j // 4) * (height + 38)
        t = round(args.start + i / args.fps, 4)
        sheet.paste(image, (x + (272 - width) // 2, y + 8))
        draw.text((x + 8, y + height + 14), f"{j + 1:02d}     {t:09.3f} s", fill="#f4efe7")
        thumbs.append({"index": j + 1, "time_s": t, "luma": round(avg[i], 2)})
    sheet.save(out / "contact.jpg", quality=92)
    return {
        "width": w,
        "height": h,
        "avg_frame_rate": stream.get("avg_frame_rate"),
        "sample_fps": args.fps,
        "threshold": args.threshold,
        "cuts_s": [round(args.start + cut, 4) for cut in cuts],
        "gradual_s": [round(args.start + q, 4) for q in gradual],
        "boundaries_s": [round(args.start + q, 4) for q in boundaries],
        "shot_duration_s": {
            "count": len(lengths),
            "median": round(float(np.median(lengths)), 4),
            "mean": round(float(lengths.mean()), 4),
        },
        "palette_hex": palette(counts, sums),
        "mean_luma_255": round(float(np.mean(avg)), 2),
        "mean_spatial_contrast": round(float(np.mean(contrast)), 2),
        "thumbnails": thumbs,
        "caveat": "Proposed boundaries from sampled RGB and luma differences. "
        "Check flashes, dissolves and short shots at source frame rate.",
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("input", type=Path)
    p.add_argument("--out", type=Path, required=True, help="A new or empty local directory")
    p.add_argument("--start", type=float, default=0, help="Source seconds")
    p.add_argument("--duration", type=float, help=f"Window seconds, up to {WINDOW_LIMIT}")
    p.add_argument("--fps", type=int, default=12, help="Video sample rate, 1–60")
    p.add_argument(
        "--threshold",
        type=float,
        default=0.26,
        help="Cut sensitivity, lower finds more",
    )
    p.add_argument(
        "--rhythm",
        action="store_true",
        help="Compare cuts and local accents with mixed audio peaks",
    )
    p.add_argument(
        "--project-fps",
        type=int,
        choices=(24, 25, 30, 50, 60),
        help="Frame numbers for --rhythm (default 60)",
    )
    args = p.parse_args()
    if args.project_fps and not args.rhythm:
        p.error("--project-fps requires --rhythm")
    if not args.input.is_file():
        p.error("Input must be a local file")
    if args.out.exists() and (not args.out.is_dir() or any(args.out.iterdir())):
        p.error("Use a new or empty output directory for each study")
    if not (1 <= args.fps <= 60 and 0 < args.threshold < 1):
        p.error("Use --fps 1–60 and --threshold between 0 and 1")
    if not all(shutil.which(t) for t in ["ffmpeg", "ffprobe"]):
        p.error("Install FFmpeg with ffprobe on PATH")
    args.input = args.input.resolve()
    try:
        length, video, audio = probe(args.input)
        if not 0 <= args.start < length:
            p.error("--start must lie inside the source")
        if args.duration is None:
            args.duration = length - args.start
        if not 0 < args.duration <= WINDOW_LIMIT:
            p.error(f"Choose a window with --duration between 0 and {WINDOW_LIMIT} seconds")
        args.duration = min(args.duration, length - args.start)
        args.out.mkdir(exist_ok=True, parents=True)
        with TemporaryDirectory(dir=args.out) as tmp:
            out = Path(tmp)
            accents = [] if args.rhythm else None
            report = {
                "schema_version": 1,
                "media": {"duration_s": length},
                "window": {"start_s": args.start, "duration_s": args.duration},
                "video": video_study(args, video, out, accents) if video else None,
                "audio": audio_study(args, audio, out) if audio else None,
            }
            if not report["video"] and not report["audio"]:
                raise ValueError("No playable media in this window")
            (out / "study.json").write_text(
                json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8"
            )
            if args.rhythm:
                from syncmap import analyze

                rhythm = analyze(report, out / "onsets.tsv", args.project_fps or 60, accents)
                (out / "rhythm.json").write_text(
                    json.dumps(rhythm, indent=2, allow_nan=False) + "\n", encoding="utf-8"
                )
            for file in out.iterdir():
                file.rename(args.out / file.name)
            print(args.out / "study.json")
    except (sp.CalledProcessError, ValueError, OSError) as exc:
        p.error(str(exc))


if __name__ == "__main__":
    main()
