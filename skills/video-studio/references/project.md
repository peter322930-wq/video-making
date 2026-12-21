# 可重建的 720p 時間軸

從技能目錄執行。請為每次輸出選新目錄，路徑有空格就加引號。Windows 可使用 `py` 代替 `python`。腳本相依套件見上一層的 `requirements.txt`。

## 最短路徑

```sh
python scripts/studio.py init work/phase
python scripts/studio.py check work/phase
python scripts/studio.py render work/phase --out work/phase-v1
```

第一步在本機用程式畫四張唱片主視覺並合成八秒配樂。改做新片時用 `python scripts/studio.py init work/new --blank`，空白工程有兩秒純色底、無聲。把可用素材置於工程的 `media/`，用文字編輯器編輯 `project.json` 和 `style.json`。JSON 以 UTF-8 儲存。路徑必須相對工程目錄，勿用網址、上層路徑或外部連結。僅使用可信任的本機一般媒體檔案。

## 範例時間軸

準備至少四秒的混音 `mix.wav`、`key.png` 和一段至少五秒的 `take.mp4`。起點是第 0 幀，出點不含該幀。60 fps 時第 120 幀開始第二個鏡頭。

```json
{
  "schema_version": 1,
  "title": "回聲",
  "fps": 60,
  "audio": "media/mix.wav",
  "cover_frame": 54,
  "shots": [
    {
      "start": 0, "end": 120, "kind": "still", "source": "media/key.png",
      "focus": [0.72, 0.44], "zoom": [1.0, 1.08], "event": "第一個重音"
    },
    {
      "start": 120, "end": 240, "kind": "clip", "source": "media/take.mp4",
      "trim_s": 3, "fit": "contain", "transition": "dissolve", "event": "視線離開畫面"
    }
  ],
  "cues": [
    {"start": 0, "end": 103, "layout": "left", "text": "回聲", "label": "01   /   ECHO"},
    {"start": 128, "end": 220, "layout": "caption", "text": "聽見遠方的聲音"}
  ]
}
```

### 介紹片與畫面標示

`init work/new --intro industry` 產生產業範本。另可選 `company` 或 `website`，與 `--blank`、`--pulse` 互斥。每鏡可選用 [`highlights`](intros.md) 在指定的絕對幀區間加框，適用於截圖、影片和圖表。座標以最終輸出為準，框線在轉場後、字幕前繪製。可在個別框線加上 `"pointer": true`，以動畫指標引導視線，預設關閉。[網址成片](website.md)會自動為已核實的操作目標加上指標。重剪時須同步移動標示和字幕。

### 情境動畫解說

`init work/story --intro industry --presentation story` 產生可編輯的角色對話、圖解和收尾。詳見[情境動畫指南](story.md)。版本 1 的 `solid` 鏡頭可以加 `dialogue` 指定角色、左右站位、表情和逐幀開口。此類鏡頭需要一至兩句完全在鏡內的 `subtitle`，不能同時指定其他背景或重點框。舊工程不需要增加欄位。

### 可選的節奏示範

```sh
python scripts/studio.py init work/pulse --pulse
python scripts/studio.py render work/pulse --out work/pulse-v1
```

這個[範例工程](../assets/pulse.json)沿用 PHASE 的四張原畫、音軌和鏡頭長度。片頭用三組字拼出標題，片尾改用五次落點。第 240 到 329 幀依序揭開九格，中央留到最後一格，第 330 幀才讓標題出現。省略 `--pulse` 仍產生原版。`--blank` 與 `--pulse` 只能擇一。

### 畫面與聲音

- `fps` 支援 24、25、30、50、60。所有新工程預設 60。每個時間點分別換算絕對幀。若要保留現有 23.976、29.97 或 59.94 fps 影片，直接用 [deliver.py](deliver.md)。
- `audio` 為 `null` 時無聲。也可填單一帶聲音的檔案。從其第一條音軌的開頭取到時間軸末端，輸出 48 kHz AAC 雙聲道。聲音太短會報錯，混音太長會提示截尾。片段本身的聲音不自動拼接。先用音訊編輯器或 FFmpeg 做完對白、配樂及音效混音。完整單鏡可將同一來源檔同時填入 `audio` 與 `source`。
- `shots` 必須按時序首尾相接，最後的 `end` 決定總幀數。可用 `event` 記剪接依據。短暫留黑可插入 `kind: solid` 的純色鏡，`color` 預設 `ink`。
- `still` 使用 Pillow 可解碼的靜態圖片。先將 SVG 等按最大特寫需求渲染成透明 PNG，保留向量原檔。預設等比例鋪滿並裁切。只在 `cover` 靜態圖上用 `zoom` 設定起、訖 1 到 4 倍的平滑鏡頭，用 `focus` 設定兩軸可裁範圍的 0 到 1 相對位置。0 靠左或上，1 靠右或下。特寫只做剛性攝影。
- `clip` 使用 FFmpeg 解碼。可選 `trim_s` 指定來源起秒，來源需有足夠長度。依工程幀率複製或抽取畫格。影片為中央裁切。`fit: contain` 適用影片或靜態圖，可保留全幅。影片補黑色，靜態圖可指定 `color` 底色。
- 第一鏡只用 `cut`。後續可用 `cut`、`wipe`、`iris`、`blinds`、`dissolve`、[九宮格 `mosaic`](grid.md)。需要個別控制長度時，在非硬切的鏡頭加上 `transition_frames`，填 1 到該鏡總幀數的整數。沒有這個欄位時沿用樣式的預設值，最長用到鏡尾。在新鏡頭開頭揭露新畫面，出鏡用上一鏡末幅靜止底圖。文字獨立於轉場。真人連續動作請優先用硬切，需兩段重疊運動時先在專業剪輯器完成。
- 準備已轉為 SDR 的一般素材。HDR、對數曲線、多軌混音、複雜遮罩、三維和骨骼表演可由其他工具完成。將完成段落當作 `clip` 或直接進入驗收。

### 文字與樣式

- `cues` 為按時間排序的單軌短句，可跨鏡、留空，不能重疊。每句必填 `start`、`end`、`text`。可選 `max_width` 以像素縮小排版範圍。超寬會縮字至下限，仍不合就停止。請把長句按語義分段。既有 SRT / LRC 可用[匯入工具](captions.md)。
- 需要在同一行逐詞顯示時，參考[分組顯字](beat-text.md)。`beats` 使用全片絕對幀，預留完整文字的空間，不會在每次起音時重新置中。
- `layout` 可取 `left`、`right`、`center` 大字加可選 `label` 小標，或 `subtitle` 底部描邊字幕、`caption` 底部色塊字幕、`banner` 中央色帶、`vertical` 右方逐字直排。直排適合短的中日文關鍵字，複雜標點與合字需另排。描邊字幕直接顯示整句，普通鏡頭亦可用 `beats` 分組顯示。色塊字幕和色帶使用對比底。留意背景與標記的對比。
- `color` 文字、`mark` 標記均引用 `ink`、`paper`、`accent`、`spark` 其中一色。樣式檔用六位十六進位色碼。大字與字幕字級分別為 `title_px` 和 `caption_px`，安全區為 `safe_x`、`safe_y`。`entry_frames` 從短句起點算起，最多使用該句一半時間。`transition_frames` 控制轉場幀數。`motion` 控制推拉幅度，0 為固定全圖。`crf` 預設 20，可選 1 到 40。H.264 High 不支援以 CRF 0 編碼無損影片。
- `font` 可指定工程內字型的相對路徑。為 `null` 時嘗試系統字型。Linux 的中日文建議安裝 Noto CJK。預設字型和字形依平台而異，交接時記錄字型與版本。逐字抽看，特別留意日文、繁中字形和缺字。未獲重分發授權的字型不隨附。
- `--style` 接受完整樣式 JSON，覆蓋單次渲染。字型路徑仍相對工程。查看 [assets/style.json](../assets/style.json) 與 [工程範本](../assets/project.json)。

## 驗收與交付

```sh
python scripts/studio.py check work/new
python scripts/studio.py render work/new --start-frame 90 --end-frame 180 --out work/cut
python scripts/studio.py render work/new --out work/final
```

`check` 檢查時間、檔案、樣式、混音長度及文字框。實際解碼、片段長度和 MP4 驗收在 `render` 時進行。失敗先看第一個錯誤提示。試剪與整片都使用原工程的絕對時間計算動畫。片段若未涵蓋指定封面幀，改選片段中點。

| 輸出 | 內容 |
| --- | --- |
| `film.mp4` | 原生 1280 × 720 合成，含已燒錄的文字 |
| `cover.png`、`board.jpg` | 渲染時截取的封面與最多 24 個鏡頭的代表幀。分鏡標注原工程幀號 |
| `captions.srt`、`shots.csv` | 有文字時另存純文字字幕，避免播放時疊兩次。鏡頭表和字幕從本次輸出起點計時 |
| `report.json` | 檔案雜湊、樣式、來源校驗值、抽查幀、時間與解碼檢查。含專案內路徑，分享前先檢查 |

交接時附工程、字型需求、套件版本和必要素材，另存試片與正式版。若使用 `--style`，把實際採用的樣式另存於工程副本，不動原版。
