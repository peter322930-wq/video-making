# video-making

影片製作：用程式和 AI 做影片的工具、技能和範例

**Video Studio** 是一套用繁體中文寫的 Agent Skill。將音樂、插畫、錄影、網站截圖或字幕組成可編輯的 720p 工程，也可以只研究一支參考片。後續由不同 Agent 接手時，靠時間軸、樣式檔、評審筆記與版本紀錄延續工作。

![PHASE 原創示範片的四個鏡頭](docs/phase.jpg)

*PHASE* 為八秒示範。四幅唱片插畫與雙聲道配樂均由附帶的 Python 程式產生，安裝後不需生圖服務、影片 API 或私人素材即可重建。

[閱讀技能](skills/video-studio/SKILL.md) · [下載版本](https://github.com/peter322930-wq/video-making/releases) · [工程格式](skills/video-studio/references/project.md) · [如何迭代](skills/video-studio/references/trials.md)

## 預設中文旁白

安裝後可直接對 Agent 說「用 $video-studio 做一支物流介紹片，加上中文旁白」。新配音預設用**大肥魚**的聲音和 **C 版口語講法**。從生活問題切入，用短句、反問和具體例子把原因講清楚。標準介紹、情境動畫、網址導覽和自訂影片共用這套設定。指定逐字稿時可以保留原文。

技能內附五段授權的合成聲音和逐字稿。**第一次配音**自動建立獨立推論環境，從 Hugging Face 下載並校驗約 4.54 GB 的 Qwen3-TTS 模型。之後可離線重用同一快取。無須另傳 ZIP 或提供 API 金鑰。原曲、純轉檔和無旁白工程不下載模型。

[配音與離線使用](skills/video-studio/references/voice.md) · [C 版寫稿與停頓](skills/video-studio/references/conversation.md) · [聲音來源](skills/video-studio/assets/voice/README.md)

## 介紹片可以選風格

| 想看的效果 | 對 Agent 說 | 建立時的選項 |
| --- | --- | --- |
| 標準介紹 | 直接講解，保留完整操作 | `--presentation standard`，也可省略 |
| 情境動畫解說 | 用兩個角色先演出問題，接圖解或操作，最後讓主角說出答案 | `--presentation story` |

> 使用 $video-studio，先讓我選風格。以回收產業為例，兩個開場各寫一句。

> 使用 $video-studio，用情境動畫解說介紹這個網站。先讓朋友討論怎麼挑路線，再用實際頁面帶我操作，最後回到他們選了哪一條。配中文旁白和繁中字幕。

也可以直接說「用維思維風格」。這會選用情境版，畫面和對白均使用原創素材。兩種方式都支援產業、企業、網站介紹及網址導覽。沒有指定時保留原本流程。詳見[風格選擇與對話範例](skills/video-studio/references/story.md)。

## 交給 Agent

**只給網址，做中文網站導覽**

> 使用 $video-studio，將這個網址做成有中文旁白的介紹影片。請自行分析網站、選擇一條新手能跟著做的路徑，擷取操作畫面並製作字幕和配音。

[網址成片指南](skills/video-studio/references/website.md) 包含本機安裝、操作界線和重配音方式。這條流程採用公開頁面的實際操作截圖、動畫指標、繁中字幕和本機普通話合成。無需語音 API 金鑰。

**製作新片**

> 使用 $video-studio，把我給的音樂和插畫做成 720p60 的日文歌詞 PV。先驗證最難的副歌，再做完整成片。第二次副歌改變視角與文字節奏。交付 MP4、封面、字幕、可編輯工程和檢查報告。

**產業、企業或網站介紹**

> 使用 $video-studio，給第一次接觸物流的高中生做一支 45 秒產業解說。跟著一件包裹從分揀走到收件，說明為什麼需要轉運站。只使用附件中可核實的資料。

> 使用 $video-studio，把這份公司簡報剪成給新客戶看的 30 秒介紹。先講客戶遇到的問題，用一個有資料支持的服務案例收尾，最後說明怎麼預約。

> 使用 $video-studio，用附件中的網站錄影示範新手如何查件。保留輸入、點擊和結果，圈出操作位置，遮掉個資。交付繁中字幕、720p60 成片和工程。

**從影片改進技能**

> 使用 $video-studio，只研究這支參考片 00:20 到 00:36 怎麼讓字幕跟上快切。附時間碼區分觀察和推測，用我現在的素材做 A/B。這次只改文字進場，保留原版。通過後另存為「快歌」風格，把適用條件和反例交給下一位 Agent。

**客製化其他類型**

> 使用 $video-studio，整理這段螢幕錄影，剪成新手教學。保留操作與結果，減少運鏡，文字避開按鈕。先另存教學風格，沿用原片幀率。

也可只要求研究、字幕校時、轉檔、壓縮、分卷或驗收。影片與程式要在具備本機檔案及相依工具的環境中執行。純對話環境可讀指引、做分鏡和評審，不能憑文字確認渲染結果。

## 安裝

選擇一種方式。安裝前可直接審查 [skills/video-studio](skills/video-studio) 中的指引及腳本。ZIP 解壓後要讓 `SKILL.md` 位於技能目錄第一層，旁邊有 `scripts`、`references`、`assets`。

| 環境 | 放置方式 |
| --- | --- |
| Codex | 將 `skills/video-studio` 複製到 `~/.agents/skills/video-studio`，或專案內的 `.agents/skills/video-studio` |
| Claude Code | 複製到 `~/.claude/skills/video-studio` 或專案內的 `.claude/skills/video-studio` |
| 其他 Agent | 使用支援 Agent Skills 的匯入功能，或請它先讀 [SKILL.md](skills/video-studio/SKILL.md)，再按需求讀相關指引 |

支援 Skills CLI 時可從 GitHub 選裝這一項。

```sh
npx skills add peter322930-wq/video-making --skill video-studio
```

如要供同一使用者的多個專案使用，可在命令末尾加 `-g`。不同主機或隔離工作區各安裝一次。技能安裝只複製檔案。想預先下載可在技能根目錄執行 `python scripts/mandarin.py --prepare`，或直接試音。

```sh
python scripts/mandarin.py --speak "欸，你說奇不奇怪？兩箱一起寄，怎麼分開走了？" --out work/line.wav
```

配音需 CPython 3.10–3.12、venv、ensurepip 和 FFmpeg。建議 16 GB RAM 及 10 GB 磁碟空間，初次使用要能連到 PyPI、PyTorch 和 Hugging Face。已測試 Linux CPU。模型與套件存在使用者快取，預設為 `~/.cache/video-studio/dafeiyu`。

## 本機跑一次

需要 Python 3.10 以上、含 libx264 的 FFmpeg 6 以上和 ffprobe。繁中或日文字請安裝合適字型，Linux 建議 Noto CJK。下列指令使用 macOS 或 Linux 的 shell。Windows 可用 `.venv\Scripts\Activate.ps1` 啟用虛擬環境。使用套件安裝者可直接在技能資料夾執行後半段。

```sh
git clone https://github.com/peter322930-wq/video-making.git
cd video-making
python3 -m venv .venv
source .venv/bin/activate
cd skills/video-studio
python -m pip install -r requirements.txt
python scripts/studio.py init work/phase
python scripts/studio.py render work/phase --out work/v1
```

打開 `work/v1/film.mp4`。同一目錄有封面、分鏡表、縮圖、字幕及檢查報告。預設 1280 × 720、60 fps、H.264 CRF 20、AAC、MP4 faststart。每次指定新的輸出目錄，保留母檔與舊版本。自己的素材請放到版本庫外的工作資料夾，另以 `init 路徑 --blank` 開新工程。

## 從網址直接產生影片

在技能根目錄執行。需有中文字型、FFmpeg 和 ffprobe。以下相依套件僅用於網址模式。已安裝系統 Chromium 時可以略過瀏覽器下載。

```sh
python -m pip install -r requirements-site.txt
python -m playwright install chromium
python scripts/website.py "https://www.w3.org/zh-hans/" --out work/tour
```

成片在 `work/tour/final/film.mp4`。預設使用[大肥魚與 C 版口語旁白](skills/video-studio/references/voice.md)。單指令版用規則擬稿。正式製作時，Agent 會依[網址成片指南](skills/video-studio/references/website.md)先核對畫面，再潤飾講稿、配音及驗收。預設只走公開路徑，無法保證所有動態網站都能操作。網站畫面和講稿只留在本機工作目錄。

## 試做介紹片

在技能目錄執行。下列指令用虛構的物流追蹤網站建立 12 秒樣片。可將 `website` 換成 `industry` 或 `company`，用新目錄另建產業解說或企業介紹。原創圖稿、介面示意與配樂都在本機生成，繁中字幕需要中文字型。

```sh
python scripts/studio.py init work/site --intro website
python scripts/studio.py render work/site --out work/site-v1
```

[介紹片指引](skills/video-studio/references/intros.md) 說明怎麼查核資料、換入自己的品牌素材、用錄影示範實際操作，以及如何在 `project.json` 設定 `highlights` 讓重點區域依序出現框線。網站範本不會自動擷取網址。

### 同一題材換成情境動畫解說

```sh
python scripts/studio.py styles
python scripts/studio.py init work/story --intro industry --presentation story
python scripts/studio.py render work/story --out work/story-v1
```

上述命令會產生原創角色、逐句氣泡、圖解和配樂。建工程時加 `--narrate` 即可按實際中文配音生成口型。模板使用虛構示意，正式製作請換入自己的內容。已安裝網站套件也可以執行以下命令，網站模式會自動配音。

```sh
python scripts/website.py "https://www.w3.org/zh-hans/" --presentation story --out work/story-tour
```

腳本可用 `--dialogue` 指定自訂台詞與發音。[情境解說指引](skills/video-studio/references/story.md)另有同一份網站擷取切換兩版、手動安排反打和重剪口型的做法。原有 `--style` 仍用來指定樣式檔。

## 試看按拍顯字與轉場

```sh
python scripts/studio.py init work/pulse --pulse
python scripts/studio.py render work/pulse --out work/pulse-v1
```

對照同一段配樂的兩個版本。新版片頭把標題分三次送進畫面，片尾改成五次。第 4 秒起，視線跟著九格從左上繞向中央。開啟 [pulse.json](skills/video-studio/assets/pulse.json)，改一組 `at` 或一鏡的 `transition_frames` 就能試不同的節奏。這些效果都要在工程中指定。

[分組顯字](skills/video-studio/references/beat-text.md) · [九宮格轉場](skills/video-studio/references/grid.md) · [比較聲畫落點](skills/video-studio/references/syncmap.md)

## 依任務選工具

| 需求 | 詳細指引 | 能力與限制 |
| --- | --- | --- |
| 美術、聲音與分鏡 | [導演指引](skills/video-studio/references/direction.md) | 角色一致性、段落變化、畫面安全區和難段試剪 |
| 新參考影片或原曲 | [研究](skills/video-studio/references/study.md) | 在本機抽幀、取色、推測剪接點與節拍，輸出數值及帶時間碼的圖表。需複聽及回看 |
| 歌詞與字幕 | [匯入](skills/video-studio/references/captions.md) | 單軌純文字 SRT 或單一時間戳 LRC，生成新時間軸供審閱 |
| 剪輯與動態文字 | [工程規格](skills/video-studio/references/project.md) | 混用圖片、影片、純色、推拉、轉場及文字。使用單一預混音軌 |
| 壓縮與驗收 | [交付](skills/video-studio/references/deliver.md) | 原幀率、可選容量目標、原 AAC 核對、時間戳、完整解碼與 ZIP 分卷 |
| 風格迭代 | [A/B 評審](skills/video-studio/references/trials.md) | 一次改一項，鎖定基準素材與樣式。不同時段比較後另存設定 |
| 未來擴充 | [維護方式](skills/video-studio/references/extend.md) | 新增轉場、風格、偵測方法、跨 Agent 交接與回退 |

## 餵一支新影片

在技能資料夾執行。下例以已建立的示範工程試改，將 `reference.mp4` 換成可使用的本機影片。

```sh
python scripts/study.py reference.mp4 --rhythm --project-fps 60 --out work/research
python scripts/studio.py experiment work/phase --study work/research/study.json --set entry_frames=8 --out work/trial
python scripts/studio.py render work/phase --style work/trial/B.json --out work/v2
```

遇到長鏡頭內逐拍換字或揭圖時，先看 `work/research/rhythm.json` 的 `accent_runs`。再挑一段用 `--start 36 --duration 8 --fps 30 --rhythm` 及新的輸出目錄細看。依實際片長調整起點，依來源幀率調整取樣。局部變化會另外列出，混音起音仍需複聽。

對照 v1 和 v2。按[評分準則](skills/video-studio/references/iteration.md)填寫 `work/trial/trial.json`。只要資料不足就留待複核。已有比較證據時執行下面指令。

```sh
python scripts/studio.py decide work/phase --trial work/trial --out work/decision
```

只有明確採用、兩段目標都改善且其他指標無退步、檢查全通過時，才會寫入 `accepted.json`。往後將檔案連同適用條件交給 Agent，用 `--style` 指定即可。省略參數便回到原版。指定偏好也可直接另存樣式，與經過實驗的改善分開記錄。

內建渲染器適合 2D 動態設計和基本剪輯。複雜逐格角色表演、三維或多軌混音可用專業工具製作，再接回同一套驗收流程。工具不會訓練模型、自行更動共享設定或上傳你的影片。分享前檢查素材權利、個資、縮圖、字幕和檔案路徑。

## 維護

從倉庫根目錄執行 `python -m unittest discover -s tests -v`。修改後用原創示範驗證完整工作流，確認新設定不會破壞既有工程。詳見 [AGENTS.md](AGENTS.md)。
