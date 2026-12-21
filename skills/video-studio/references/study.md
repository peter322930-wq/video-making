# 分析參考片與音訊

從技能根目錄執行。需要 FFmpeg、ffprobe、NumPy 與 Pillow。使用本機檔案，每次指定新目錄或空目錄。長片以最長 900 秒分段，段落交界可重疊一秒，合併時按來源時間去重。

```sh
python scripts/study.py reference.mp4 --out work/ref
python scripts/study.py reference.mp4 --start 37 --duration 8 --fps 60 --threshold 0.20 --out work/detail
python scripts/study.py music.wav --out work/song
```

轉場檢測預設每秒取 12 格，`--fps` 可設 1 至 60。先看全片，再對關鍵幾秒加密取樣。取樣率高於來源幀率時會重複幀，無法提升時間精度。`--threshold` 預設 0.26，介於 0 與 1，調低可找出更多候選點，也容易誤判。

## 讀報告

- `study.json` 的 `media.duration_s` 是總長度，`window` 記錄分析範圍。所有事件均用原檔起點算起的秒數，即使已指定 `--start`。缺少影像或音訊時，對應欄位為 `null`。
- 有畫面時先讀 `contact.jpg`，用編號對照 `video.thumbnails`。最多 12 張等距縮圖。記錄景別、視線、文字位置、留白與轉場前後的重心。`palette_hex` 含背景和黑邊，色票只供比較。
- `video.cuts_s` 依縮圖的像素差及亮度分布變化提出切點。`shot_duration_s` 統計候選片段，含首尾截短的片段。每秒取樣至少六格時，另用約三分之一秒的視窗查找漸變，把疑似轉場中心列在 `gradual_s`。合併結果 `boundaries_s` 才用來計算鏡頭長度。閃白、快速移動和字卡可被誤判，淡化也可能漏掉。逐幀核對後才採用。
- 有音軌時讀 `onsets.tsv`。以每 10 毫秒一筆的頻譜變化找峰，輸出候選時間、相對強度、低中高三頻段分數。`audio.strongest_hits` 僅列最強 24 個。混音內的樂器、人聲和音效都能觸發，請搭配聽感或人聲分軌校時。
- `audio.tempo_candidates` 從混音起音搜尋約 60 至 240 BPM。`first_pulse_s` 是分析視窗內推測的第一個脈衝，未判定小節強拍。`phase_concentration` 越接近 1，代表起音與該週期越集中，仍可能有半速或倍速歧義。`alternative_counts_bpm` 提供可複聽的倍速或半速計拍選項，沒有獨立測量它們。候選陣列為空表示證據不足。變速片段分開分析，聽過起、中、尾再套拍點。

## 一個鏡頭中還有哪些變化

用 `--rhythm` 另存 [rhythm.json](syncmap.md)，把切鏡、局部變化及混音起音分開看。預設研究仍只輸出原有檔案。先在全片找 `accent_runs`，再按來源幀率截取 8 至 16 秒，對照 `accents.jpg` 的前後兩格。若沒有符合條件的事件就不會生成這張圖。單純降低切鏡門檻可能把密集字卡誤算成許多短鏡。

## 從觀察到修改

保留本機分析結果。縮圖含原始畫面，不要隨技能提交。記下具體時間、親眼看見或聽見的現象、可移植的做法以及適用條件。例如若副歌前有半秒無字停頓，選新片中對應的換氣點，做兩版 8 秒小樣，僅改停頓長度。在手機尺寸比較重音是否清楚、前句能否讀完。把通過驗證的參數和不適用情境留給下一位代理。
