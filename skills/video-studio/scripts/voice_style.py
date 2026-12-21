"""Style C for newly drafted Mandarin narration. No TTS or network dependencies."""

import os
import re

# Short on-screen lines double as narration for the fictional introduction plates.
# Each column follows its own subject, from a concrete question to the payoff.
_INTRO = {
    "industry": (
        "欸，兩箱一起寄，會一起走嗎？",
        "你看，包裹先按地區分好。",
        "順路的，就能搭同一班貨車。",
        "到了你家附近，換配送員接手！",
    ),
    "company": (
        "今天要寄十箱，得自己搬嗎？",
        "環線物流可以到店裡收件。",
        "收回去的包裹，分區送出去。",
        "數好箱子，給個地址，就能預約。",
    ),
    "website": (
        "包裹到了嗎？打開追蹤頁看看。",
        "拿出寄件單，把追蹤號碼填進去。",
        "填好了？點一下「Track」。",
        "看到「Delivered」？送到了！",
    ),
}

# A character has already asked the question in story mode. Answer it directly.
_STORY_START = {
    "industry": "這兩箱啊，要去不同的地方。",
    "company": "來，看看環線物流怎麼收貨。",
    "website": "打開追蹤頁，找這個欄位。",
}
_DIALOGUE = {
    "industry": (
        ["欸，這兩箱一起寄，", "怎麼分開走了？"],
        ["你看，兩張單子上寫哪裡？"],
        ["喔，難怪！", "原來是看地址，分開送啊！"],
    ),
    "company": (
        ["哇，今天有十箱要寄！", "我得搬幾趟啊？"],
        ["有沒有想過，請人來收呢？"],
        ["好，那我先把箱子數一遍。"],
    ),
    "website": (
        ["欸，包裹到了沒啊？"],
        ["寄件單還在嗎？", "來，查一下就知道了。"],
        ["啊，送到了！我去門口看看。"],
    ),
    "url": (
        ["欸，第一次來，先看哪裡啊？"],
        ["來，一起看這個畫面。"],
        ["這樣看，我就有頭緒了。"],
    ),
}


def conversational():
    mode = os.environ.get("VIDEO_STUDIO_STYLE", "c").lower()
    if mode not in ("c", "literal"):
        raise ValueError("Set VIDEO_STUDIO_STYLE to c or literal")
    return mode == "c"


def intro_lines(topic, story):
    lines = _INTRO[topic]
    return (_STORY_START[topic], *lines[1:]) if story else lines


def dialogue_lines(topic):
    return [part.copy() for part in _DIALOGUE[topic]]


def spoken_text(text):
    """Add modest speech-only breath cues. Never rewrite supplied words or labels."""
    if not conversational() or not re.search(r"[一-鿿]", text):
        return text
    # Only insert before/after complete Mandarin units. Ignore quoted labels,
    # URLs, measurements, decimals, and any punctuation the author already put there.
    text = re.sub(r"^(欸|你想想看|你有沒有想過|所以啊|所以呀|這樣一來)(?=[一-鿿])", r"\1，", text)
    if re.fullmatch(r"[一-鿿，。！？、]+", text):
        text = re.sub(r"([一-鿿]{5,}?)(?=才知道|才發現|才看得出來|就能看到|結果卻)", r"\1，", text)
    if text.endswith(("嗎", "呢")):
        return text + "？"
    return text


def site_lines(kind, title, name, label, note, next_kind, first_link, previous):
    """Candidates from cleaned observations only. The caller enforces width limits."""
    if kind == "start":
        if title and note.startswith(("找到", "看懂", "認識", "學會", "掌握", "探索", "挑選")):
            yield f"想{note}嗎？來看「{title}」。"
        if next_kind and name and not note and (not title or title == name):
            yield f"「{name}」從哪裡看起？"
    elif kind == "link" and label:
        if next_kind == "detail":
            yield f"想看細節？展開「{label}」。"
        elif next_kind == "page":
            if first_link:
                yield f"來，點一下「{label}」。"
            yield f"接下來，點「{label}」。"
    elif kind == "scroll" and name:
        yield f"往下看，這裡有「{name}」。"
    elif kind in ("detail", "page"):
        if note and note not in (previous, name):
            yield f"你看，{note}。"
        elif name and kind == "page":
            yield f"好，現在到「{name}」了。"
