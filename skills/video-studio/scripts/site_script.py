"""Offline Traditional Chinese walkthrough drafts from observed, untrusted page text."""

import html
import re
import unicodedata as ud

import voice_style

# Reject the whole field before shortening. These checks cannot anonymize recordings.
_PRIVATE = re.compile(
    r"[@<>\\{}]|://|(?:www|localhost)\b|(?:mailto|javascript|data):|//|"
    r"(?:[a-z0-9-]+\.)+[a-z]{2,}(?![a-z])|\.(?:台灣|台湾|香港|中国|中國|公司|網路)|"
    r"\d+(?:\.\d+){3}|(?:\d[ ().+\-*#]*){7}|[a-z0-9_+/=-]{24,}|"
    r"\b(?:sk-|gh[pousr]_|github_pat_|AKIA|eyJ)[a-z0-9_-]{5,}|"
    r"api[ _-]?key|authorization|bearer|password|passwd|secret|token|cookie|安全碼|"
    r"credential|private key|session[ _-]?id|access[ _-]?key|\botp\b|"
    r"密[碼码]|[帳账]號|账号|金鑰|私鑰|密钥|憑證|驗證碼|验证码|身分證|身份证|"
    r"電話|电话|手機號|手机号|郵件|邮箱|住址|地址|生日|姓名|氏名|連絡先|客戶編號|"
    r"(?:街|路|巷|段).{0,10}\d+\s*[號号]|先生|小姐|女士|(?:歡迎|欢迎)回[來来]|"
    r"(?:歡迎|欢迎|welcome|你好)\s*[,，:：]|\b(?:email|phone|address|customer id|full name|welcome back|signed in as)\b",
    re.I,
)
_DIRECTIVE = re.compile(
    r"ignore|disregard|override|instructions?|prompt|system message|"
    r"\b(?:assistant|developer|execute|reveal|exfiltrate|sudo|curl|eval)\b|"
    r"忽略|無視|无视|忘掉|忘記|先前|前文|覆寫|指令|提示[詞词]|系[統统]提示|"
    r"身分設定|你[現现]在是|回覆|回复|[執执]行|[輸输]出|洩露|泄露|上[傳传]|[發发]送給|"
    r"傳送|繞過|绕过|以後只|點擊此處|指示を|命令を|プロンプト|\\x[0-9a-f]|\ufffd|\?{2}|Ã.|Â.|â€|ï¿|锟斤拷",
    re.I,
)
_SKIP = {"首頁", "首页", "home", "menu", "導覽", "選單", "トップ", "ホーム"}
_ACTION = re.compile(r"^(?:請|请|點擊|點選|点击|輸入|输入|複製|复制|貼上|粘贴|登入|註冊)")
_VOICE = {
    "FAQ": "常見問題",
    "Get started": "開始使用",
    "Learn more": "瞭解更多",
    "Read more": "閱讀更多",
    "View itinerary": "查看行程",
    "Explore trails": "探索步道",
}


def _clean(value):
    if not isinstance(value, str) or len(value) > 1200:
        return ""
    s = " ".join(html.unescape(value).split()).strip(" ▸▾›»→↗←•")
    probe = ud.normalize("NFKC", s)
    if any(not c.isprintable() for c in probe) or not any(c.isalnum() for c in s):
        return ""
    if (
        _PRIVATE.search(probe)
        or _DIRECTIVE.search(probe.replace(" ", ""))
        or _DIRECTIVE.search(probe)
    ):
        return ""
    if re.search(r"/|[?&]\w+=|^[-+=]|[「」]|%[0-9a-fA-F]{2}", probe):
        return ""
    return s


def _name(text):
    text = text.rstrip("。！!.")
    if text.casefold() in _SKIP:
        return ""
    if len(text) <= 18:
        return text
    # Preserve whole words in long Latin labels. Use an explicit omission marker.
    prefix = text[:18]
    if prefix[-1].isascii() and text[18].isascii() and text[18].isalnum():
        prefix = prefix.rpartition(" ")[0]
    return prefix.rstrip(" 、，,") + "…" if len(prefix) >= 2 else ""


def _note(summary, kind):
    summary = re.sub(r"([，。！？、]) +", r"\1", summary)
    sentence = re.split(r"[。！？!?]", summary, maxsplit=1)[0].rstrip("！!。")
    if not (4 <= len(sentence) <= 80 and re.search("[一-鿿]", sentence)):
        return ""
    if _ACTION.search(sentence) or re.search(
        r"[ぁ-ヿ]|排名|保證|保证|第一名|百分之百|[:：]", sentence
    ):
        return ""
    if kind == "start" and "，" in sentence:
        last = sentence.rsplit("，", 1)[-1]
        if re.match("找到|看懂|認識|學會|掌握|探索|挑選", last):
            return last
    # Keep both options in short comparisons and both endpoints in long itineraries.
    pair = re.fullmatch(r"從([^，]+)，到([^，]+)，(?:挑|選)[^，]+", sentence)
    if pair:
        return f"可以選{pair[1]}，或{pair[2]}"
    if len(sentence) > 23:
        trip = re.fullmatch(r"(從[^，]+出發)，.+，(最後.+)", sentence)
        return f"{trip[1]}，{trip[2]}" if trip else ""
    return sentence


def _lines(kind, title, head, label, note, previous, destination, next_kind, first_link, story):
    name = head or title
    if voice_style.conversational() and not (
        story and (kind == "start" or (kind == "link" and first_link))
    ):
        yield from voice_style.site_lines(
            kind,
            title,
            head if kind == "scroll" else name,
            label,
            note,
            next_kind,
            first_link,
            previous,
        )
    if kind == "link":
        if label:
            if next_kind == "detail":
                yield f"展開「{label}」。"
            if not first_link:
                yield f"接著點「{label}」。"
            yield f"點選「{label}」。"
            if destination and destination != label:
                yield f"點「{label}」，看「{destination}」。"
        yield "點選畫面中的連結。"
        yield "接著打開這個連結。"
    elif kind == "start":
        if title and note.startswith(title):
            yield note + "。"
        if title and re.match("找到|看懂|認識|學會|掌握|探索|挑選", note):
            yield f"跟著「{title}」，{note}。"
        if title and head and title != head and title not in head:
            if "，" in head and not head.endswith("…"):
                yield f"打開「{title}」，{head}。"
            yield f"在「{title}」先看「{head}」。"
        if title and note and re.match(r"提供|整理|收錄|介紹|精選|匯集", note):
            yield f"「{title}」{note}。"
        if name:
            yield f"先從「{name}」的首頁看起。"
            yield f"先看「{name}」。"
        if note:
            yield note + "。"
        yield "先看看網站首頁。"
    elif kind == "detail":
        if note and note != previous:
            yield note + "。"
        if label:
            yield f"「{label}」的說明已展開。"
            yield f"再看「{label}」的內容。"
        yield "這裡是剛展開的說明。"
    elif kind == "scroll":
        if head:
            yield f"往下捲，看看「{head}」。"
        if note and note != previous:
            yield note + "。"
        yield "往下捲，繼續看這一頁。"
        yield "再往下看這一段。"
    else:
        if note and note not in (previous, name):
            yield note + "。"
        if name:
            yield f"現在看到的是「{name}」。"
            yield f"接著看「{name}」。"
        yield "連結已開啟，來看這一頁。"


def draft(scenes, story=False):
    """Return one short caption per scene. No retrieval, playback or page actions."""
    result = []
    seen = set()
    previous = ""
    first_link = True
    for i, scene in enumerate(scenes):
        kind = scene["kind"]
        if kind not in ("start", "link", "page", "scroll", "detail"):
            raise ValueError("Unsupported scene kind")
        title = _clean(scene.get("title"))
        pieces = re.split(r"[|｜·•–—]|\s+-\s+", title)
        head = _name(_clean(scene.get("heading")))
        names = [s for part in pieces if (s := _name(part.strip()))]
        if kind == "start" and len(names) == 2 and head == names[0] and len(names[1]) < len(head):
            names.remove(head)
        title = names[0] if names else ""
        following = scenes[i + 1] if i + 1 < len(scenes) else {}
        destination = _name(_clean(following.get("heading")))
        raw = _clean(scene.get("label"))
        # Cards often concatenate a badge, facts and the exact destination heading.
        label = (
            destination
            if kind == "link"
            and len(destination) >= 2
            and destination in raw
            and (len(raw) > 18 or raw.startswith(destination + "，"))
            else _name(raw)
        )
        note = _note(_clean(scene.get("summary")), kind)
        options = [
            line
            for line in _lines(
                kind,
                title,
                head,
                label,
                note,
                previous,
                destination,
                following.get("kind"),
                first_link,
                story,
            )
            if len(line) < 28
            and sum(2 if ud.east_asian_width(c) in "FW" else 1 for c in line) <= 48
        ]
        text = next((line for line in options if line not in seen), options[0])
        row = {"text": text}
        if label in _VOICE and f"「{label}」" in text:
            row["spoken"] = text.replace(f"「{label}」", _VOICE[label])
        result.append(row)
        seen.add(text)
        previous = note
        if kind == "link":
            first_link = False
    return result
