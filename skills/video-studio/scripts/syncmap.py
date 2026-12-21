"""Relate sampled visual changes to measured mixed-audio peaks without retiming."""

import cmath
import csv
import math
from bisect import bisect_left
from fractions import Fraction
from pathlib import Path
from statistics import median

SECTION_S = 8
RADIUS_MS = 50


def _hits(path, audio, start, end):
    if not audio:
        return [], []
    times, weights = [], []
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f, delimiter="\t")
        if not {"seconds", "strength"}.issubset(reader.fieldnames or []):
            raise ValueError("Expected seconds and strength in onsets.tsv")
        for row in reader:
            time, strength = float(row["seconds"]), float(row["strength"])
            if not (math.isfinite(time) and math.isfinite(strength) and strength >= 0):
                raise ValueError("Invalid onset value")
            if start - 0.00005 <= time < end and strength:
                if times and time <= times[-1]:
                    raise ValueError("Expected increasing onset times")
                times.append(time)
                weights.append(math.sqrt(strength))
    return times, weights


def _phase(times, weights, pulse):
    """Compare local circular mean with the candidate measured across the study."""
    if not pulse:
        return "unsupported", None, None
    if len(times) < 6 or times[-1] - times[0] < 3:
        return "sparse", None, None
    period = 60 / pulse["bpm"]
    offsets = ((t - pulse["first_pulse_s"]) / period for t in times)
    z = sum(w * cmath.exp(1j * math.tau * d) for w, d in zip(weights, offsets)) / sum(weights)
    # Same noise floor as study.tempos. A weak phase is not a clock.
    strength = round(abs(z), 3)
    if abs(z) <= max(0.09, 1.9 * math.hypot(*weights) / sum(weights)):
        return "weak", strength, None
    return "supported", strength, round(cmath.phase(z) / math.tau * period * 1000, 1)


def _summary(events):
    gaps = [abs(b["delta_ms"]) for b in events if b["delta_ms"] is not None]
    return {
        "boundary_count": len(events),
        "within_50ms": sum(g <= RADIUS_MS for g in gaps),
        "median_abs_delta_ms": round(median(gaps), 1) if gaps else None,
    }


def _coverage(times, start, end):
    """Uniform-time comparison: union length avoids counting overlapping hits twice."""
    covered, right = 0, start
    for t in times:
        new = min(end, t + RADIUS_MS / 1000)
        covered += max(0, new - max(right, t - RADIUS_MS / 1000))
        right = new
    return round(covered / (end - start), 4)


def _resolution(video, audio):
    if not video.get("sample_fps"):
        return None
    source_rate = video.get("avg_frame_rate")
    fps = video["sample_fps"]
    if source_rate and source_rate != "0/0":
        source = float(Fraction(source_rate))
        if source > 0:
            fps = min(fps, source)
    return round(1000 * max(1 / fps, (audio or {}).get("onset_step_s", 0)), 2)


def _runs(events, changes, resolution):
    """Flag five or more similarly spaced accents inside one candidate shot."""
    if not resolution:
        return []
    times = [e["time_s"] for e in events]
    runs = []
    first = 0
    while first + 4 < len(times):
        start = times[first]
        stop = bisect_left(changes, start)
        limit = changes[stop] if stop < len(changes) else math.inf
        # Fit the first four intervals. Compare to the grid to avoid chaining drift.
        step = (times[first + 4] - start) / 4
        tolerance = min(resolution * 0.001 + 0.0001, step * 0.18)
        end = first + 1
        while end < len(times) and times[end] < limit:
            error = times[end] - start - (end - first) * step
            if abs(error) > tolerance:
                break
            end += 1
        if end - first < 5:
            first += 1
            continue
        runs.append(
            {
                "start_s": start,
                "last_s": times[end - 1],
                "count": end - first,
                "mean_interval_s": round((times[end - 1] - start) / (end - first - 1), 4),
                "frames": [e["frame"] for e in events[first:end]],
            }
        )
        first = end
    return runs


def analyze(study: dict, onsets: Path, fps: int, accents=()) -> dict:
    """Return a JSON-ready report with absolute source seconds and project frames."""
    if type(fps) is not int or fps <= 0:
        raise ValueError("Expected a positive integer project frame rate")
    start = float(study["window"]["start_s"])
    duration = float(study["window"]["duration_s"])
    if not (math.isfinite(start) and start >= 0 and 0 < duration <= 900):
        raise ValueError("Expected a valid study window")
    end = start + duration
    video, audio = study.get("video") or {}, study.get("audio") or {}
    times, weights = _hits(onsets, audio, start, end)
    candidates = audio.get("tempo_candidates", [])
    pulse = None
    if candidates and len(times) >= 6 and times[-1] - times[0] >= 3:
        candidate = candidates[0]
        pulse = {
            k: candidate[k]
            for k in ("bpm", "first_pulse_s", "phase_concentration", "alternative_counts_bpm")
            if k in candidate
        }
        if not (0 < pulse["bpm"] <= 300 and math.isfinite(pulse["first_pulse_s"])):
            raise ValueError("Invalid pulse candidate")
    gradual = set(video.get("gradual_s", []))
    changes = sorted(set(video.get("boundaries_s", video.get("cuts_s", []))) | gradual)
    resolution = _resolution(video, audio)
    sections, events, inner = [], [], []
    details = {e["time_s"]: e for e in accents}
    markers = sorted(details)

    def frame(t, sampled=False):
        # Restore the source sampling grid before rounding e.g. 5/60 -> 3/30.
        # Never quantize a mixed-audio onset or a weighted dissolve to this grid.
        rate = video.get("sample_fps")
        if sampled and rate:
            original = start + round((t - start) * rate) / rate
            if abs(t - original) <= 0.00005001:
                t = original
        return math.floor(t * fps + 0.5 + 1e-8)

    def align_event(t, kind, drift):
        k = bisect_left(times, t)
        adjacent = times[max(0, k - 1) : k + 1]
        nearest = min(adjacent, key=lambda h: round(abs(h - t), 8), default=None)
        delta = None if nearest is None else round(1000 * (t - nearest), 1)
        match = "none"
        phase_delta = None
        if delta is not None:
            match = "near" if abs(delta) <= RADIUS_MS else "distant"
            if drift is not None and abs(delta) <= 60000 / pulse["bpm"]:
                residual = t - pulse["first_pulse_s"] - drift / 1000
                phase_delta = round(1000 * math.remainder(residual, 60 / pulse["bpm"]), 1)
        return {
            "kind": kind,
            "time_s": t,
            "frame": frame(t, sampled=kind != "gradual"),
            "onset_s": nearest,
            "onset_frame": frame(nearest) if nearest is not None else None,
            "delta_ms": delta,
            "match": match,
            "pulse_delta_ms": phase_delta,
        }

    for n in range(math.ceil(duration / SECTION_S)):
        left = start + n * SECTION_S
        right = min(left + SECTION_S, end)
        i, j = bisect_left(times, left), bisect_left(times, right)
        status, concentration, drift = _phase(times[i:j], weights[i:j], pulse)
        local = []
        for t in changes[bisect_left(changes, left) : bisect_left(changes, right)]:
            local.append(align_event(t, "gradual" if t in gradual else "cut", drift))
        region = markers[bisect_left(markers, left) : bisect_left(markers, right)]
        for t in region:
            inner.append({**details[t], **align_event(t, "accent", drift)})
        sections.append(
            {
                "start_s": round(left, 6),
                "end_s": round(right, 6),
                "hit_count": j - i,
                "accent_count": len(region),
                "phase_status": status,
                "phase_concentration": concentration,
                "drift_ms": drift if duration > SECTION_S else None,
                **_summary(local),
            }
        )
        events.extend(local)
    return {
        "schema_version": 1,
        "project_fps": fps,
        "window": {"start_s": start, "duration_s": duration},
        "timing_resolution_ms": resolution,
        "coarse_sampling": resolution > RADIUS_MS if resolution is not None else None,
        "pulse": pulse,
        "summary": {
            **_summary(events),
            "hit_count": len(times),
            "accent_count": len(inner),
            "uniform_within_50ms_fraction": _coverage(times, start, end) if times else None,
            "supported_sections": sum(s["phase_status"] == "supported" for s in sections),
        },
        "sections": sections,
        "boundaries": events,
        "accents": inner,
        "accent_runs": _runs(inner, changes, resolution),
        "caveat": "Positive delta means visual later. Nearest mixed peaks are not proof of sync. "
        "Review gradual changes, coarse samples and competing pulse counts by ear.",
    }
