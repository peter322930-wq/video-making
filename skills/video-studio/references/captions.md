# 匯入字幕與歌詞

從技能目錄執行。匯入器只需要 Python 標準函式庫。先確認工程的幀率與最後一鏡的出幀，再為每次試匯選一個尚未建立的目錄。

```sh
python scripts/captions.py work/new subtitles.srt --out work/review
python scripts/captions.py work/new song.lrc --out work/review-lyrics --layout center --offset-ms 80
```

每次只產生一份新檔 `NEW_DIR/project.json`。其中的 `cues` 會整份換成匯入結果，原有標題、標籤與自訂提示樣式若保存在舊的 `cues` 內，需自行挑選保留。音軌和鏡頭的素材相對路徑保持原樣。審閱目錄沒有媒體和樣式，無法單獨渲染。

## 接受的格式

兩種格式都使用 UTF-8，可含 BOM、LF 或 CRLF。請先移除 HTML、特效標記和內嵌時間碼。匯入器把文字視為資料，不執行其中的命令。每條字幕合併後限 1 至 200 個可列印字元，寫入單行 `text`。

**SRT** 每段使用遞增的正整數編號、毫秒時間範圍和文字。段落之間空一行。多行文字去掉每行首尾空白，再以一個半形空格串接。原本的空檔會保留。

```text
1
00:00:00,200 --> 00:00:01,400
第一步
選取圖層

2
00:00:01,500 --> 00:00:01,950
按下確認
```

**LRC** 每個非空行限一個起點和一句歌詞，秒數後可省略小數或寫 1 至 3 位。每句延續到下一句起點，最後一句延續至工程結尾。要保留停頓或提早收字時，請改用 SRT。先移除歌手、曲名、偏移量等標頭，將多時間碼的歌詞拆成獨立行並按時間排列。

```text
[00:00.20]風吹過
[00:01.50]燈亮了
```

## 校時與套用

- `--layout` 預設為 `caption`，也可選 `left`、`right`、`center`、`vertical`、`banner`。此選項作用於整份匯入結果。
- `--offset-ms` 使用整數毫秒，正值延後，負值提前。先套用偏移，再檢查時間範圍。起訖各自四捨五入至最近一幀，恰好半幀時取後一幀。包含起幀，排除出幀。編號重複、起點重複、倒序、重疊、越界或換算後不足一幀都會停止匯入。不同時間可重複相同歌詞。
- 比對兩份 JSON，確認只有預期的字幕改動。先完整複製原工程到另一個新目錄，保留原工程作為備份。以下範例在副本套用第一份結果，再檢查素材、字型和排版。

```sh
python -c "import shutil; shutil.copytree('work/new', 'work/with-captions')"
python -c "import shutil; shutil.copyfile('work/review/project.json', 'work/with-captions/project.json')"
python scripts/studio.py check work/with-captions
python scripts/studio.py render work/with-captions --out work/caption-proof
```

試播首句、最長一句與尾句。若發現問題，回到原工程調整來源字幕或偏移量，另建審閱目錄再試。
