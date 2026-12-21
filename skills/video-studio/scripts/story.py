"""Optional dialogue beats wrapping an independently verifiable introduction."""

import numpy as np
import voice_style
from timeline import asset, check, read, save

PRESENTATIONS = ("standard", "story")
ROLES = {
    "question": ("kai", "left", "ask"),
    "reply": ("lin", "right", "explain"),
    "ending": ("kai", "left", "smile"),
}
# Only the fictional templates know their subject. The URL fallback makes no
# claims about a page or a completed action, even when only one view was captured.
LINES = {
    "industry": (
        ["包裹明明要往北，", "怎麼先進了大倉庫？"],
        ["你看，同一車的包裹", "都要送去同一區嗎？"],
        ["懂了！先分區，", "才能讓包裹搭對車。"],
    ),
    "company": (
        ["訂單都包好了！", "要一箱箱搬去寄嗎？"],
        ["先看這家怎麼收件。"],
        ["那我先數好件數，", "再約到店取件！"],
    ),
    "website": (
        ["等了好久，", "我的包裹到了嗎？"],
        ["還留著寄件單嗎？", "我們用號碼查一下。"],
        ["原來這行表示送到了！"],
    ),
    "url": (
        ["第一次來這個網站，", "從哪裡看起呢？"],
        ["先找你要的資訊，", "我們一起看畫面。"],
        ["下次我就知道", "先看哪裡了！"],
    ),
}


def prompt_for_site(scenes, conversational=False):
    """Use a short verified navigation label when available, never raw page prose."""
    from site_script import _clean

    base = voice_style.dialogue_lines("url") if conversational else LINES["url"]
    lines = dict(zip(ROLES, base))
    for shot, result in zip(scenes, scenes[1:]):
        if not isinstance(shot, dict) or not isinstance(result, dict):
            continue
        if shot.get("kind") != "link" or result.get("kind") not in ("page", "detail"):
            continue
        label = _clean(shot.get("label"))
        if 2 <= len(label) <= 9 and label.isalnum():
            lines["reply"] = [f"看到「{label}」了嗎？", "我們先從這裡開始。"]
            if conversational:
                lines["reply"] = [f"來，先找「{label}」。"]
                lines["ending"] = [f"下次我就先找「{label}」！"]
            break
    return lines


def line_pair(value):
    """Optional pronunciation is independent of displayed words and exported SRT."""
    if isinstance(value, str):
        return value, value
    check(
        isinstance(value, dict) and set(value) == {"text", "spoken"},
        "Dialogue needs a string or a text/spoken pair",
    )
    return value["text"], value["spoken"]


def dialogue_file(root, topic, source=None, voiced=False):
    """Create or read an editable local script without treating captures as instructions."""
    dst = root / "dialogue.json"
    if dst.exists():
        data = read(asset(root, "dialogue.json"))
    elif source:
        data = read(source)
    elif topic == "url":
        data = prompt_for_site(
            read(asset(root, "capture.json")), voiced and voice_style.conversational()
        )
    elif voiced and voice_style.conversational():
        data = dict(zip(ROLES, voice_style.dialogue_lines(topic)))
    else:
        data = dict(zip(ROLES, LINES[topic]))
    check(isinstance(data, dict) and set(data) == set(ROLES), "Expected question, reply, ending")
    for key, lines in data.items():
        check(isinstance(lines, list) and 1 <= len(lines) <= 2, f"{key} needs 1 or 2 lines")
        for value in lines:
            text, spoken = line_pair(value)
            check(
                isinstance(spoken, str)
                and spoken.strip()
                and spoken.isprintable()
                and len(spoken) <= 60,
                f"{key} needs printable speech (1 to 60 characters)",
            )
            check(
                isinstance(text, str) and text.strip() and text.isprintable() and len(text) <= 18,
                f"{key} needs short dialogue (1 to 18 characters per line)",
            )
    if not dst.exists():
        save(dst, data)
    return data


def mouth_levels(samples, frames, step):
    """Map isolated speech, never the music bed, to one openness digit per frame."""
    audio = np.pad(samples, (0, frames * step - len(samples))).reshape(frames, step)
    rms = np.sqrt(np.mean(audio**2, axis=1))
    peak = max(0.01, np.percentile(rms, 93))
    return "".join(str(round(9 * min(1, v / peak))) for v in rms)


def turn(root, key, lines, start, speaker):
    from narration import SAMPLES, voice_samples

    actor, side, pose = ROLES[key]
    parts, mouths, cues = [], [], []
    cursor = start
    for i, value in enumerate(lines):
        text, speech = line_pair(value)
        if speaker:
            samples = voice_samples(speaker, speech, root / "media" / f"{key}-{i + 1}.wav")
            length = (len(samples) + SAMPLES - 1) // SAMPLES
        else:
            length = max(68, 13 * len(text))
            samples = np.zeros(length * SAMPLES, dtype=np.float32)
        lead = 9 if i else 16
        tail = 5 if i < len(lines) - 1 else (39 if key == "ending" else 24)
        duration = lead + length + tail
        block = np.zeros(duration * SAMPLES, dtype=np.float32)
        block[lead * SAMPLES : lead * SAMPLES + len(samples)] = samples
        parts.append(block)
        if speaker:
            mouths.append(mouth_levels(block, duration, SAMPLES))
        cues.append(
            dict(start=cursor + lead, end=cursor + lead + length + 4, layout="subtitle", text=text)
        )
        cursor += duration
    spec = dict(actor=actor, side=side, pose=pose)
    if mouths:
        spec["mouth"] = "".join(mouths)
    shot = dict(start=start, end=cursor, kind="solid", event=key, dialogue=spec)
    return shot, cues, np.concatenate(parts)


def wrap(root, project, style, topic, speaker, blocks, dialogue=None):
    """Shift the actual footage as a unit, preserving every cue and pointer offset."""
    from narration import SAMPLES

    lines = dialogue_file(root, topic, dialogue, voiced=speaker is not None)
    shots, cues, audio = [], [], []

    def add(key, at):
        shot, captions, block = turn(root, key, lines[key], at, speaker)
        shots.append(shot)
        cues.extend(captions)
        audio.append(block)
        return shot["end"]

    question_end = add("question", 0)
    offset = add("reply", question_end)
    for shot in project["shots"]:
        for item in [shot, *shot.get("highlights", ())]:
            item["start"] += offset
            item["end"] += offset
        shots.append(shot)
    for cue in project["cues"]:
        cue["start"] += offset
        cue["end"] += offset
        if cue.get("layout") == "caption":
            cue["layout"] = "subtitle"
        cues.append(cue)
    audio.extend(blocks)
    end = add("ending", shots[-1]["end"])
    check(sum(map(len, audio)) == end * SAMPLES, "Story audio and video lengths differ")
    style.update(caption_px=42, safe_y=38)
    cover = cues[len(lines["question"]) - 1]
    project.update(shots=shots, cues=cues, cover_frame=min(cover["start"] + 17, cover["end"] - 1))
    return audio


def validate_shot(shot, name):
    d = shot["dialogue"]
    check(
        shot["kind"] == "solid"
        and not (set(shot) & {"source", "color", "highlights", "fit"})
        and isinstance(d, dict)
        and set(d) - {"mouth"} == {"actor", "side", "pose"}
        and d["actor"] in ("kai", "lin")
        and d["side"] in ("left", "right")
        and d["pose"] in ("ask", "explain", "smile", "surprise"),
        name + " invalid dialogue or incompatible background",
    )
    if "mouth" in d:
        levels = d["mouth"]
        check(
            isinstance(levels, str)
            and len(levels) == shot["end"] - shot["start"]
            and levels.isascii()
            and levels.isdigit(),
            name + " dialogue mouth must contain one digit per frame",
        )


def dialogue_cues(project):
    """Map actor shots to wholly contained captions. Never show an upcoming line early."""
    cursor = 0
    cues = project["cues"]
    for i, shot in enumerate(project["shots"]):
        if "dialogue" not in shot:
            continue
        while cursor < len(cues) and cues[cursor]["end"] <= shot["start"]:
            cursor += 1
        first = cursor
        while cursor < len(cues) and cues[cursor]["start"] < shot["end"]:
            cue = cues[cursor]
            check(
                cue["start"] >= shot["start"]
                and cue["end"] <= shot["end"]
                and cue.get("layout") == "subtitle"
                and "beats" not in cue
                and len(cue["text"]) <= 18,
                f"Shot {i + 1} requires short subtitle cues inside dialogue",
            )
            cursor += 1
        check(1 <= cursor - first <= 2, f"Shot {i + 1} dialogue needs one or two cues")
        yield i, cues[first:cursor]
