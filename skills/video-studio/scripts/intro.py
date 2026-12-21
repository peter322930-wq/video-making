"""Build three independent sample projects using the same fictional parcel service."""

import wave

import numpy as np
import voice_style
from PIL import ImageDraw
from timeline import ROOT, read, save

# Each project can subsequently be edited without this generator.
STORIES = {
    "industry": [
        ("物流入門", "包裹怎麼到你家？"),
        ("分揀中心", "先按目的地分揀包裹"),
        ("幹線運輸", "貨車往返各地轉運站"),
        ("最後一哩", "配送員把包裹送到門口"),
    ],
    "company": [
        ("環線物流", "網店出貨，誰來送？"),
        ("收件", "環線物流到店收件"),
        ("分揀", "集中分揀，分區配送"),
        ("預約取件", "提供件數與地址，預約取件"),
    ],
    "website": [
        ("追蹤頁面", "包裹送到了嗎？打開追蹤頁面"),
        ("輸入欄", "輸入寄件單上的追蹤號碼"),
        ("查詢按鈕", "點選「Track」查詢進度"),
        ("結果", "「Delivered」表示包裹已送達"),
    ],
}


def music(path):
    """Four quiet, three-second phrases with a short plucked response."""
    rate = 48000
    mix = np.zeros(rate * 12)
    for bar, chord in enumerate(
        ((50, 57, 64, 66), (47, 54, 62, 69), (43, 50, 59, 66), (50, 57, 62, 66))
    ):
        for beat, voice in enumerate((0, 2, 1, 3, 1, 2, 3, 2)):
            if bar == 3 and beat > 3:
                break
            start = round((bar * 3 + beat * 0.375) * rate)
            notes = mix[start : start + 2 * rate]
            t = np.arange(len(notes)) / rate
            phase = 2 * np.pi * 440 * 2 ** ((chord[voice] - 69) / 12) * t
            env = np.minimum(1, t * 160) * np.exp(-3.8 * t) * np.minimum(1, (2 - t) * 20)
            notes += env * (np.sin(phase) + 0.17 * np.sin(phase * 2))
    with wave.open(str(path), "wb") as out:
        out.setparams((2, 2, rate, len(mix), "NONE", "not compressed"))
        out.writeframes(np.repeat(np.rint(mix * 10500).astype("<i2"), 2).tobytes())


def build(root, mode, presentation="standard", speaker=None, dialogue=None):
    from story import PRESENTATIONS, wrap
    from timeline import check

    check(presentation in PRESENTATIONS, "Unknown presentation")
    story = presentation == "story"
    check(story or dialogue is None, "Dialogue requires story mode")
    import parcel
    import tracking

    web = mode == "website"
    brand = mode == "company"
    source = tracking if web else parcel
    style = read(ROOT / "assets/style.json")
    style.update(
        ink="#102C39",
        paper="#F7F4EB",
        accent="#F15C34",
        spark="#00786C",
        title_px=72,
        caption_px=38,
        entry_frames=15,
    )
    project = dict(
        schema_version=1,
        fps=60,
        title=STORIES[mode][0][0],
        audio="media/loop.wav",
        cover_frame=96,
        shots=[],
        cues=[],
        notes="虛構物流示意。正式製作前換入已核實的資料、畫面、字幕與音軌。",
    )
    media = root / "media"
    media.mkdir()
    blocks = []
    b = 0
    conversational = speaker is not None and voice_style.conversational()
    lines = voice_style.intro_lines(mode, story) if conversational else None
    for i, (label, body) in enumerate(STORIES[mode]):
        if lines is not None:
            body = lines[i]
        a, b = b, b + 180
        if story or speaker is not None:
            from narration import SAMPLES, voice_samples

            voice = voice_samples(speaker, body, media / f"core-{i + 1}.wav") if speaker else []
            b = a + max(180, 18 + (len(voice) + SAMPLES - 1) // SAMPLES + 22)
            segment = np.zeros((b - a) * SAMPLES, dtype=np.float32)
            segment[18 * SAMPLES : 18 * SAMPLES + len(voice)] = voice
            blocks.append(segment)
        filename = f"{i + 1:02}.png"
        image = source.paint([2, 0, 1, 3][i] if brand else i)
        if brand:
            pen = ImageDraw.Draw(image)
            pen.rectangle((0, 0, 611, 719), style["ink"])
            for j in range(4):
                x = style["safe_x"] + 71 * j
                pen.rectangle((x, 586, x + 61, 591), style["accent"] if j <= i else "#41606A")
        image.save(media / filename)
        shot = dict(start=a, end=b, kind="still", source=f"media/{filename}", event=label)
        cue = dict(start=a + 8, end=b, text=body)
        if web:
            shot.update(fit="contain")
            if tracking.BOXES[i]:
                shot["highlights"] = [dict(start=a + 15, end=b - 10, box=tracking.BOXES[i])]
            cue.update(layout="caption")
        else:
            if not brand:
                shot.update(zoom=[1, 1.035], focus=[0.72, 0.5])
            if i:
                shot.update(transition="wipe", transition_frames=15)
                cue["start"] = a + 15
            tag = "LOOP PARCEL   /   DEMO" if brand else "PARCEL JOURNEY"
            cue.update(
                layout="left",
                label=f"{i + 1:02}    {label}    /    {tag}",
                color="paper" if brand else "ink",
                max_width=494 if brand else 524,
            )
        project["shots"].append(shot)
        project["cues"].append(cue)
    if story or speaker is not None:
        from narration import write_mix

        if story:
            blocks = wrap(root, project, style, mode, speaker, blocks, dialogue)
        project["audio"] = "media/mix.wav"
        write_mix(media, blocks)
    else:
        music(media / "loop.wav")
    save(root / "project.json", project)
    save(root / "style.json", style)
