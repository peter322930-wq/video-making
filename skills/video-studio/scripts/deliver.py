#!/usr/bin/env python3
"""Encode or audit an SDR 1280x720 H.264 delivery. Requires FFmpeg and ffprobe."""

import argparse
import hashlib
import json
import math
import re
import shutil
import struct
import subprocess as sp
import sys
import tempfile
import zipfile
from fractions import Fraction
from pathlib import Path

FF = [
    "ffmpeg",
    "-hide_banner",
    "-loglevel",
    "error",
    "-nostdin",
    "-xerror",
    "-n",
    "-protocol_whitelist",
    "file,pipe",
]
PROBE = ["ffprobe", "-v", "error", "-protocol_whitelist", "file,pipe"]
BLOCK = 1024 * 1024
VIDEO = "video-720p.mp4"


def run(args):
    result = sp.run(args, stdout=sp.PIPE, stderr=sp.PIPE, text=True)
    if result.returncode:
        raise ValueError(result.stderr.strip()[-2000:] or f"{args[0]} failed")
    return result.stdout


def sha(stream):
    h = hashlib.sha256()
    for block in iter(lambda: stream.read(BLOCK), b""):
        h.update(block)
    return h.hexdigest()


def probe(path):
    data = json.loads(run(PROBE + ["-show_streams", "-show_format", "-of", "json", path]))
    streams, fmt = data["streams"], data["format"]
    video = next(
        (
            s
            for s in streams
            if s["codec_type"] == "video" and not s.get("disposition", {}).get("attached_pic")
        ),
        None,
    )
    if not video:
        raise ValueError("No video stream")
    audio = next((s for s in streams if s["codec_type"] == "audio"), None)
    return video, audio, fmt, len(streams)


def fps_of(video):
    for key in ("avg_frame_rate", "r_frame_rate"):
        if video.get(key) not in (None, "0/0", "0/1", "N/A"):
            return Fraction(video[key])
    raise ValueError("Unspecified frame rate. Supply --fps for conversion.")


def timeline(path, video, fps):
    # Packets in decode order can have reordered presentation times (B-frames).
    rows = run(
        PROBE
        + [
            "-select_streams",
            str(video["index"]),
            "-show_entries",
            "packet=pts",
            "-of",
            "csv=p=0",
            path,
        ]
    )
    pts = sorted(int(row.split(",")[0]) for row in rows.splitlines() if row.strip())
    if not pts:
        raise ValueError("No video presentation timestamps")
    tick = float(Fraction(video["time_base"]))
    worst = max(abs((p - pts[0]) * tick - i / float(fps)) for i, p in enumerate(pts))
    ok = worst <= tick + 1e-7 and all(a < b for a, b in zip(pts, pts[1:]))
    return {
        "frames": len(pts),
        "first_pts_s": pts[0] * tick,
        "last_pts_s": pts[-1] * tick,
        "max_pts_error_s": round(worst, 9),
        "tick_s": tick,
        "cfr": ok,
    }


def faststart(path):
    """Inspect top-level atoms, including 64-bit sizes, without scanning video bytes."""
    total, found = path.stat().st_size, {}
    with path.open("rb") as f:
        while f.tell() < total:
            offset = f.tell()
            size, tag = struct.unpack(">I4s", f.read(8))
            if size == 1:
                size = struct.unpack(">Q", f.read(8))[0]
            end = offset + size if size else total
            if not f.tell() <= end <= total:
                raise ValueError("Invalid MP4 atom size")
            found.setdefault(tag, offset)
            f.seek(end)
    return all(t in found for t in (b"ftyp", b"moov", b"mdat")) and found[b"moov"] < found[b"mdat"]


def audio_hash(path):
    return (
        run(
            FF
            + ["-i", path, "-map", "0:a:0", "-c:a", "copy", "-f", "hash", "-hash", "sha256", "-"]
        )
        .strip()
        .split("=")[-1]
    )


def encode(src, dst, work, video, audio, fps, duration, cap, change_fps, report):
    if not change_fps:
        report["source_timeline"] = timeline(src, video, fps)
        if not report["source_timeline"]["cfr"]:
            raise ValueError("Variable or irregular source timestamps. Choose --fps explicitly.")
    # 'dar' includes anamorphic pixels. FFmpeg applies autorotation before the filter.
    vf = (
        "scale=w='max(2,min(1280,2*round(360*dar)))':"
        "h='max(2,min(720,2*round(640/dar)))':flags=lanczos,"
        "setsar=1,pad=1280:720:(ow-iw)/2:(oh-ih)/2:black,format=yuv420p"
    )
    if change_fps:
        vf = f"fps={fps}," + vf
    base = FF + [
        "-i",
        src,
        "-map",
        f"0:{video['index']}",
        "-vf",
        vf,
        "-fps_mode",
        "passthrough",
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-pix_fmt",
        "yuv420p",
    ]
    action, sound, estimated_audio = "none", ["-an"], 0
    if audio:
        sound = ["-map", "0:a:0"]
        if audio["codec_name"] == "aac" and audio.get("profile") == "LC":
            action = "copy"
            sound += ["-c:a", "copy"]
            if cap:
                rows = run(
                    PROBE
                    + [
                        "-select_streams",
                        "a:0",
                        "-show_entries",
                        "packet=size",
                        "-of",
                        "csv=p=0",
                        src,
                    ]
                )
                estimated_audio = sum(int(s.split(",")[0]) for s in rows.splitlines() if s.strip())
        else:
            action = "encode AAC-LC 192k, 48 kHz, up to 2 channels"
            sound += [
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                "-ar",
                "48000",
                "-ac",
                str(min(2, audio["channels"])),
            ]
            estimated_audio = 24000 * duration
    report.update(audio_action=action, rate_control="two-pass" if cap else "CRF 20")
    print(
        f"1280x720, aspect fit + black padding, H.264 {report['rate_control']}, "
        f"{fps} fps, audio: {action}, chapters omitted",
        flush=True,
    )
    end = sound + ["-map_chapters", "-1", "-movflags", "+faststart", dst]
    if not cap:
        run(base + ["-crf", "20"] + end)
        return
    if duration <= 0:
        raise ValueError("Two-pass mode needs a known duration")
    # Reserve room for MP4 metadata, packet tables and video-rate variation.
    space = (
        cap * 0.985 - estimated_audio - 8192 - 20 * duration * (float(fps) + (48 if audio else 0))
    )
    bitrate = min(50_000_000, int(8 * space / duration))
    if bitrate < 10000:
        raise ValueError("Size target leaves insufficient space for video. Increase --target-mb.")
    report["video_budget_bps"] = bitrate
    passes = base + ["-b:v", str(bitrate), "-passlogfile", work / "pass"]
    run(passes + ["-pass", "1", "-an", "-f", "null", "-"])
    run(passes + ["-pass", "2"] + end)


def verify(path, fps, cap, report, source):
    v, a, fmt, count = probe(path)
    timing = timeline(path, v, fps)
    n = timing["frames"]
    vd = float(v["duration"])
    checks = report["checks"] = {}
    checks["mp4"] = (
        "mp4" in fmt["format_name"] and fmt.get("tags", {}).get("major_brand", "").strip() != "qt"
    )
    checks["faststart"] = faststart(path)
    rotation = next((s["rotation"] for s in v.get("side_data_list", []) if "rotation" in s), 0)
    checks["geometry"] = (
        (v["width"], v["height"]) == (1280, 720)
        and not rotation
        and v.get("sample_aspect_ratio", "1:1") in ("1:1", "N/A")
    )
    checks["h264_420p"] = v["codec_name"] == "h264" and v["pix_fmt"] == "yuv420p"
    checks["frame_rate"] = fps_of(v) == fps
    checks["timestamps"] = (
        timing["cfr"]
        and int(v.get("nb_frames", n)) == n
        and abs(vd - n / float(fps)) < timing["tick_s"] + 1e-6
    )
    if "source_timeline" in report:
        checks["frame_count_preserved"] = report["source_timeline"]["frames"] == n
    if not report["verify_only"] and report.get("source_video_s"):
        checks["duration_preserved"] = abs(vd - report["source_video_s"]) <= 1 / float(fps) + 0.002
    checks["streams"] = count == 1 + int(bool(a)) and bool(a) == bool(report["source_audio"])
    report.update(
        bytes=path.stat().st_size,
        width=v["width"],
        height=v["height"],
        video_codec=v["codec_name"],
        pix_fmt=v["pix_fmt"],
        duration_s=vd,
        fps=str(fps_of(v)),
        audio_codec=a["codec_name"] if a else None,
        **timing,
    )
    if a:
        ad = float(a["duration"])
        start = float(a.get("start_time", 0)) - float(v.get("start_time", 0))
        end = start + ad - vd
        tolerance = max(0.08, 2 / float(fps))
        checks["aac"] = a["codec_name"] == "aac"
        checks["av_sync"] = max(abs(start), abs(end), abs(ad - vd)) <= tolerance
        report.update(
            audio_duration_s=ad,
            av_start_offset_s=start,
            av_end_drift_s=end,
            av_tolerance_s=tolerance,
        )
        if report.get("audio_action") == "copy":
            checks["audio_payload_preserved"] = audio_hash(source) == audio_hash(path)
    if cap:
        checks["size_within_target"] = report["bytes"] <= cap
    with path.open("rb") as f:
        report["sha256"] = sha(f)
    checks["full_decode"] = False
    run(FF + ["-i", path, "-map", "0:v:0", "-map", "0:a:0?", "-f", "null", "-"])
    checks["full_decode"] = True
    failed = [name for name, passed in checks.items() if not passed]
    if failed:
        raise ValueError("Failed checks: " + ", ".join(failed))


def volumes(path, work, size, digest):
    # Split a conventional ZIP bytewise. 7-Zip opens the .001 volume directly.
    name = re.sub(r"[^A-Za-z0-9_-]+", "-", path.stem).strip("-") or "video"
    archive = work / (name + ".zip")
    with zipfile.ZipFile(archive, "x", compression=zipfile.ZIP_STORED) as z:
        z.write(path, name + ".mp4")
    with zipfile.ZipFile(archive) as z, z.open(name + ".mp4") as f:
        if sha(f) != digest:
            raise ValueError("Archived MP4 mismatch")
    parts, joined = [], hashlib.sha256()
    with archive.open("rb") as f:
        expected = sha(f)
        f.seek(0)
        while f.tell() < archive.stat().st_size:
            part = work / f"{archive.name}.{len(parts) + 1:03d}"
            with part.open("xb") as out:
                remaining = size
                while remaining and (buf := f.read(min(BLOCK, remaining))):
                    remaining -= out.write(buf)
            h = hashlib.sha256()
            with part.open("rb") as piece:
                for buf in iter(lambda: piece.read(BLOCK), b""):
                    joined.update(buf)
                    h.update(buf)
            parts.append(
                {"name": part.name, "bytes": part.stat().st_size, "sha256": h.hexdigest()}
            )
    if joined.hexdigest() != expected:
        raise ValueError("Rejoined ZIP mismatch")
    return {"zip_sha256": expected, "verified": True, "parts": parts}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--fps", help="Explicit CFR conversion or verification, e.g. 30000/1001")
    parser.add_argument("--target-mb", type=float, help="Two-pass byte limit in decimal MB")
    parser.add_argument("--verify-only", action="store_true")
    parser.add_argument("--split-mb", type=float, help="ZIP volume size in decimal MB")
    args = parser.parse_args()
    src, out = args.input.resolve(), args.out.resolve()
    if not src.is_file():
        parser.error("Input must be an existing file")
    for mb in (args.target_mb, args.split_mb):
        if mb is not None and (not math.isfinite(mb) or mb < 0.001):
            parser.error("Size must be at least 0.001 MB")
    target = int(args.target_mb * 1_000_000) if args.target_mb else None
    out.mkdir(parents=True, exist_ok=True)
    dst, log = out / VIDEO, out / "report.json"
    if (
        log.exists()
        or (not args.verify_only and dst.exists())
        or (args.split_mb and any(out.glob("*.zip.[0-9]*")))
    ):
        parser.error("Output already present. Choose a fresh --out directory.")
    report = {
        "ok": False,
        "input": str(src),
        "file": str(src if args.verify_only else dst),
        "verify_only": args.verify_only,
        "target_bytes": target,
    }
    try:
        v, a, fmt, count = probe(src)
        fps = Fraction(args.fps) if args.fps else fps_of(v)
        if fps <= 0:
            raise ValueError("FPS must be positive")
        duration = float(v.get("duration", fmt.get("duration", 0)))
        report.update(
            expected_fps=str(fps),
            source_video_s=duration,
            source_streams=count,
            source_audio=a["codec_name"] if a else None,
        )
        with tempfile.TemporaryDirectory(dir=out) as temp:
            work = Path(temp)
            path = src if args.verify_only else work / VIDEO
            publish = []
            if not args.verify_only:
                if count > 1 + int(bool(a)):
                    raise ValueError(
                        "Select one video and at most one audio track before delivery"
                    )
                if v.get("color_transfer") in ("smpte2084", "arib-std-b67"):
                    raise ValueError("Tone-map HDR to SDR before delivery")
                encode(src, path, work, v, a, fps, duration, target, bool(args.fps), report)
                publish.append(path)
            verify(path, fps, target, report, src)
            if args.split_mb:
                result = volumes(path, work, int(args.split_mb * 1_000_000), report["sha256"])
                report.update(result)
                publish.extend(work / p["name"] for p in result["parts"])
            for item in publish:
                with item.open("rb") as f, (out / item.name).open("xb") as dest:
                    shutil.copyfileobj(f, dest, BLOCK)
        report["ok"] = True
    except (
        ValueError,
        KeyError,
        OSError,
        ZeroDivisionError,
        struct.error,
        zipfile.BadZipFile,
    ) as exc:
        report["error"] = str(exc)
        print(f"Delivery failed: {exc}", file=sys.stderr)
    with log.open("x", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print(log)
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
