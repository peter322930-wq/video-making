"""Prepare one-factor style experiments and check a reviewer's recorded evidence."""

import hashlib
import json
from pathlib import Path

from timeline import (
    COLORS,
    check,
    fresh,
    load_project,
    manifest,
    number,
    read,
    save,
    sha,
    style_ok,
)

CRITERIA = ("clarity", "sync", "focus", "pacing")
CHECKS = ("frames_ok", "audio_ok", "privacy_ok", "flashing_ok")


def proposal(study, fps, style, change):
    if change is not None:
        key, separator, raw = change.partition("=")
        check(
            separator and key in style and key != "schema_version",
            "Expected one style key=JSON",
        )
        value = json.loads(raw)
        if key in COLORS:
            check(isinstance(value, str), 'Use a JSON string such as accent="#D93E55"')
        return (
            key,
            value,
            "Explicit override. Record the reference observation and prediction before testing.",
        )

    # These are trial parameters only. Neither shot length nor a beat measures
    # actual title animation. Treat half/double tempo as a competing explanation.
    video = study.get("video") or {}
    median = video.get("shot_duration_s", {}).get("median")
    tests = []
    if (video.get("boundaries_s") or video.get("cuts_s")) and number(median, 0.001, 900):
        tests.append(
            (
                0.12 * median,
                f"12% of candidate median shot duration ({median} s). Flashes may bias it.",
            )
        )
    for candidate in (study.get("audio") or {}).get("tempo_candidates", [])[:1]:
        bpm = candidate.get("bpm")
        if number(bpm, 59, 241):
            tests.append(
                (
                    30 / bpm,
                    f"Half of a candidate pulse ({bpm} BPM). Check half/double tempo.",
                )
            )
    for seconds, basis in tests:
        frames = min(120, max(1, round(seconds * fps)))
        if frames != style["entry_frames"]:
            return (
                "entry_frames",
                frames,
                basis + " Proposed heuristic only. Verify at playback speed.",
            )
    raise ValueError(
        "Insufficient or unchanged evidence. Choose a different section or pass --set key=JSON."
    )


def signature(root, trial, p, a, b):
    media = manifest(root, p, a)
    if a["font"] != b["font"]:
        media.update(manifest(root, p, b))
    encoded = json.dumps(media, sort_keys=True).encode("utf-8")
    return {
        "project_sha256": sha(root / "project.json"),
        "style_sha256": sha(root / "style.json"),
        "A_sha256": sha(trial / "A.json"),
        "B_sha256": sha(trial / "B.json"),
        "media_manifest_sha256": hashlib.sha256(encoded).hexdigest(),
    }


def window(start, end):
    return {
        "start": start,
        "end": end,
        "checks": dict.fromkeys(CHECKS),
        "scores": {k: {"A": None, "B": None, "frame": None, "note": ""} for k in CRITERIA},
    }


def experiment(root: Path, study: Path, out: Path, change: str | None = None):
    project, a = load_project(root)
    total = project["shots"][-1]["end"]
    check(total >= 2, "Need two non-overlapping windows")
    source = read(study)
    check(source.get("schema_version") == 1, "Expected a version 1 study.json")
    key, value, reason = proposal(source, project["fps"], a, change)
    b = {**a, key: value}
    style_ok(root, b)
    check(
        a != b and not (key in COLORS and a[key].lower() == value.lower()),
        "Choose a different value",
    )
    fresh(out)
    save(out / "A.json", a)
    save(out / "B.json", b)
    save(
        out / "lock.json",
        {
            "inputs": signature(root, out, project, a, b),
            "study_sha256": sha(study),
            "key": key,
            "reason": reason,
        },
    )
    span = min(total // 2, 8 * project["fps"])
    card = {
        "schema_version": 1,
        "reviewer": "",
        "hypothesis": "",
        "target": "clarity",
        "decision": "",
        "windows": [window(0, span), window(total - span, total)],
    }
    save(out / "trial.json", card)
    return {"key": key, "before": a[key], "after": value, "reason": reason}


def decided_text(value):
    return isinstance(value, str) and bool(value.strip())


def decide(root: Path, trial: Path, out: Path):
    project, current = load_project(root)
    lock = read(trial / "lock.json")
    a, b = (read(trial / name) for name in ("A.json", "B.json"))
    style_ok(root, a)
    style_ok(root, b)
    key = lock["key"]
    check(
        current == a and [k for k in a if a[k] != b[k]] == [key],
        "Expected one change from project style",
    )
    check(
        lock["inputs"] == signature(root, trial, project, a, b),
        "Project, style or media changed. Restart trial.",
    )
    card = read(trial / "trial.json")
    check(card["schema_version"] == 1, "Unsupported trial version")
    check(
        all(decided_text(card[k]) for k in ("reviewer", "hypothesis")),
        "Enter reviewer and hypothesis",
    )
    target = card["target"]
    check(target in CRITERIA, f"Choose a target from {CRITERIA}")
    check(
        card["decision"] in ("accept", "keep"),
        "Reviewer must explicitly select accept or keep",
    )
    windows = card["windows"]
    check(isinstance(windows, list) and len(windows) == 2, "Require two test windows")
    reasons = []
    previous = 0
    for index, w in enumerate(windows, 1):
        start, end = w["start"], w["end"]
        total = project["shots"][-1]["end"]
        check(
            number(start, previous, total - 1, True) and number(end, start + 1, total, True),
            "Choose ordered, non-overlapping windows inside the timeline",
        )
        previous = end
        for name in CHECKS:
            passed = w["checks"].get(name)
            check(type(passed) is bool, f"Window {index}: fill {name} with true or false")
            if not passed:
                reasons.append(f"{index}: {name} failed")
        for name in CRITERIA:
            item = w["scores"].get(name, {})
            check(
                all(number(item.get(v), 0, 2, True) for v in ("A", "B"))
                and number(item.get("frame"), start, end - 1, True)
                and decided_text(item.get("note")),
                f"Window {index}: {name} needs two scores, a frame in range, and a reason",
            )
            if item["B"] == 0:
                reasons.append(f"{index}: {name} failed")
            elif item["B"] < item["A"]:
                reasons.append(f"{index}: {name} regressed")
            elif name == target and item["B"] == item["A"]:
                reasons.append(f"{index}: no {name} improvement")
    if card["decision"] == "keep":
        reasons.append("Reviewer chose A")
    result = {
        "schema_version": 1,
        "decision": "keep" if reasons else "accept",
        "reasons": reasons,
        "key": key,
        "before": a[key],
        "after": b[key],
        "trial_lock_sha256": sha(trial / "lock.json"),
        "review_sha256": sha(trial / "trial.json"),
        "reviewer": card["reviewer"],
        "hypothesis": card["hypothesis"],
        "target": target,
        "windows": windows,
    }
    fresh(out)
    save(out / "report.json", result)
    if not reasons:
        save(out / "accepted.json", b)
    return result
